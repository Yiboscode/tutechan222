"""Opaque server sessions, PBKDF2 hashes, CSRF and explicit subject boundaries."""
import hashlib
import hmac
import os
import secrets
import sqlite3

import pymysql
from fastapi import Request
from . import db
from .errors import fail, require

COOKIE = "mall_session"
PASSWORD_ITERATIONS = 600000
DUMMY_HASH = f"pbkdf2_sha256${PASSWORD_ITERATIONS}${'00' * 16}${'00' * 32}"


def development():
    return os.environ.get("MALL_ENV", "production") == "development"


def secure_cookie():
    return not development() or os.environ.get("MALL_SECURE_COOKIE") == "1"


def password_hash(password):
    require(isinstance(password, str) and 10 <= len(password) <= 128, "PASSWORD_POLICY", "密码须为10至128个字符")
    salt = secrets.token_bytes(16)
    try:
        encoded = password.encode()
    except UnicodeError:
        fail("PASSWORD_POLICY", "密码含无效字符")
    derived = hashlib.pbkdf2_hmac("sha256", encoded, salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${derived.hex()}"


def password_matches(password, value):
    try:
        algorithm, iterations, salt, expected = value.split("$")
        if not isinstance(password, str) or len(password) > 128 or algorithm != "pbkdf2_sha256":
            return False
        rounds, salt_bytes, digest = int(iterations), bytes.fromhex(salt), bytes.fromhex(expected)
        if not 1 <= rounds <= 2_000_000 or len(salt_bytes) != 16 or len(digest) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt_bytes, rounds)
        return hmac.compare_digest(actual, digest)
    except (AttributeError, ValueError, TypeError):
        return False


WECHAT_ONLY_PREFIX = "wechat$"


def wechat_only_password():
    """Placeholder hash for accounts created by WeChat login: no password matches it."""
    return WECHAT_ONLY_PREFIX + secrets.token_hex(16)


def has_password(value):
    return isinstance(value, str) and not value.startswith(WECHAT_ONLY_PREFIX)


def public_user(row, conn):
    user = dict(row)
    if "password_hash" in user:
        user["has_password"] = has_password(user["password_hash"])
    user.pop("password_hash", None)
    user.pop("csrf_token", None)
    user.pop("expires_at", None)
    user["active"] = bool(user["active"])
    user["must_change_password"] = bool(user.get("must_change_password")) if "must_change_password" in user.keys() else False
    tier = user.get("tier")
    perms = db.settings(conn)["permissions"].get(str(tier), []) if tier is not None else []
    user["permissions"] = ["*"] if user["role"] == "admin" else list(perms)
    return user


def create_user(conn, *, username, password, name, phone="", role="user", city_id=None, merchant_id=None, store_id=None, referrer_id=None, password_hash_value=None):
    require(3 <= len(username.strip()) <= 64, "USERNAME", "账号须为3至64个字符")
    user_id = db.uid("u_")
    require(conn.execute("SELECT 1 FROM users WHERE " + db.username_where(conn), (db.username_value(conn, username.strip()),)).fetchone() is None, "USERNAME_EXISTS", "账号已存在", 409)
    # D01: callers should pre-compute password_hash_value outside the write
    # transaction; the legacy path remains for CLI/test callers.
    if password_hash_value is None:
        password_hash_value = password_hash(password)
    conn.execute("INSERT INTO users(id,username,password_hash,name,phone,role,city_id,merchant_id,store_id,referrer_id,referral_code,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (user_id, username.strip(), password_hash_value, name, phone, role, city_id, merchant_id, store_id, referrer_id, secrets.token_urlsafe(9), db.now()))
    return public_user(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone(), conn)


def resolve_referrer(conn, code, user_id=None):
    row = conn.execute("SELECT * FROM users WHERE referral_code=? AND active=1 AND tier IS NOT NULL", (code,)).fetchone()
    require(row, "REFERRAL", "推荐码不存在或推荐人尚未加入营销体系")
    require(row["id"] != user_id, "REFERRAL_CYCLE", "不能推荐自己")
    cursor = row
    seen = set()
    while cursor and cursor["referrer_id"]:
        require(cursor["id"] not in seen and cursor["referrer_id"] != user_id, "REFERRAL_CYCLE", "推荐关系不能形成循环")
        seen.add(cursor["id"])
        cursor = conn.execute("SELECT * FROM users WHERE id=?", (cursor["referrer_id"],)).fetchone()
    return row["id"]


def issue_session(conn, user_id):
    token = secrets.token_urlsafe(40)
    csrf = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires_at<=?", (db.now(),))
    conn.execute("INSERT INTO sessions VALUES(?,?,?,?,?)", (hashlib.sha256(token.encode()).hexdigest(), user_id, csrf, db.now() + int(db.settings(conn)["session_seconds"]), db.now()))
    return token, csrf


def session_token(request):
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization[7:].strip(), True
    return request.cookies.get(COOKIE), False


def current_user(request: Request):
    token, bearer = session_token(request)
    require(token, "UNAUTHENTICATED", "请先登录", 401)
    with db.reading() as conn:
        session = conn.execute("SELECT s.csrf_token,s.expires_at,s.created_at,s.user_id,u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1", (hashlib.sha256(token.encode()).hexdigest(), db.now())).fetchone()
        require(session, "UNAUTHENTICATED", "登录已过期或已撤销", 401)
        if session["role"] == "merchant":
            merchant = conn.execute("SELECT status FROM merchants WHERE id=?", (session["merchant_id"],)).fetchone()
            require(merchant and merchant["status"] == "approved", "MERCHANT_INACTIVE", "供应商尚未通过审核或已停用", 403)
        if session["role"] == "store":
            store = conn.execute("SELECT active FROM stores WHERE id=?", (session["store_id"],)).fetchone()
            require(store and store["active"], "STORE_INACTIVE", "门店已停用", 403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and not bearer:
            provided = request.headers.get("X-CSRF-Token", "")
            require(hmac.compare_digest(provided.encode(), session["csrf_token"].encode()), "CSRF", "请求验证失败，请刷新页面重试", 403)
        user = public_user(session, conn)
        request.state.csrf_token = session["csrf_token"]
        # D31: sliding renewal for sessions in their last hour keeps active users
        # signed in without extending stolen-token lifetime beyond policy.
        session_seconds = int(db.settings(conn)["session_seconds"])
        remaining = session["expires_at"] - db.now()
        renew = 0 < remaining <= 3600
    if renew:
        # D45: renewal is best-effort. Under heavy write contention
        # BEGIN IMMEDIATE can exceed the busy timeout; a failed renewal must
        # never turn a valid request into a 500.
        try:
            with db.transaction() as conn:
                conn.execute("UPDATE sessions SET expires_at=? WHERE token_hash=? AND expires_at>?",
                             (db.now() + session_seconds, hashlib.sha256(token.encode()).hexdigest(), db.now()))
            request.state.renew_session_token = token
            request.state.renew_session_seconds = session_seconds
        except (sqlite3.OperationalError, pymysql.OperationalError, pymysql.InterfaceError):
            pass
    if user.get("must_change_password"):
        allowed = ("/auth/password", "/auth/me", "/auth/logout", "/bootstrap", "/health")
        path = request.url.path
        require(path in {"/mall-api" + suffix for suffix in allowed}, "MUST_CHANGE_PASSWORD",
                "临时密码须先修改密码后才能继续使用", 403)
    return user


def require_role(user, *roles):
    require(user["role"] in roles, "FORBIDDEN", "当前角色无权执行此操作", 403)
    return user


def scope_city(user, city_id):
    require(user["role"] == "admin" or user.get("city_id") == city_id, "CITY_SCOPE", "无权访问其他城市数据", 403)


def owner(user):
    if user["role"] == "merchant":
        return "merchant", user["merchant_id"]
    if user["role"] == "store":
        return "store", user["store_id"]
    return "referral", user["id"]


def permission(user, name):
    require(user["role"] == "admin" or name in user["permissions"], "PERMISSION", "当前等级尚无此权限", 403)
