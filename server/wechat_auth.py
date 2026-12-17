"""WeChat one-tap login and WeChat registration (mini program only).

* POST /auth/wechat/login     {code}  wx.login code -> openid. A bound, active account is signed in
                                      at once. An unknown openid gets a 10-minute registration ticket.
* POST /auth/wechat/register  {ticket, name, phone | phone_code, referral_code?, sales_code?}
                                      Creates the account, binds the openid and signs in. phone_code
                                      comes from <button open-type="getPhoneNumber"> and is exchanged
                                      for the WeChat-verified number.

Accounts created this way get an unusable password (auth.wechat_only_password). The user can set a
password later in 我的 → 账户与安全 to sign in to the App or the web workbench.
Existing accounts keep password login and the optional link at /auth/wechat/link.
"""
import hashlib
import secrets

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import auth, catalog, db, promotion, validation as v
from .errors import fail, require
from .integrations import HTTP_CLIENT, _schema, code2session

router = APIRouter()
TICKET_TTL = 600
ATTEMPTS_PER_IP = 30


def _client_ip(request):
    return request.client.host if getattr(request, "client", None) else "unknown"


def _throttle(conn, ip, kind):
    key = "wechat:" + kind
    cutoff = db.now() - 900
    conn.execute("DELETE FROM login_attempts WHERE created_at<? AND username=?", (cutoff, key))
    count = conn.execute("SELECT count(*) FROM login_attempts WHERE ip=? AND username=? AND created_at>=?", (ip, key, cutoff)).fetchone()[0]
    require(count < ATTEMPTS_PER_IP, "RATE_LIMIT", "微信登录尝试过多，请15分钟后重试", 429)
    conn.execute("INSERT INTO login_attempts(ip,username,created_at) VALUES(?,?,?)", (ip, key, db.now()))


def _signed_in(conn, row):
    """Same response shape as /auth/login with client=bearer."""
    if row["role"] == "merchant":
        merchant = conn.execute("SELECT status FROM merchants WHERE id=?", (row["merchant_id"],)).fetchone()
        require(merchant and merchant[0] == "approved", "MERCHANT_INACTIVE", "供应商尚未获批或已停用", 403)
    if row["role"] == "store":
        store = conn.execute("SELECT active FROM stores WHERE id=?", (row["store_id"],)).fetchone()
        require(store and store[0], "STORE_INACTIVE", "门店已停用", 403)
    token, csrf = auth.issue_session(conn, row["id"])
    user = auth.public_user(row, conn)
    db.audit(conn, user, "auth.login", "user", user["id"], {"method": "wechat"})
    return {"status": "logged_in", "user": user, "csrf_token": csrf, "token": token}


def _response(body, token=None):
    response = JSONResponse(catalog.result(body))
    if token:
        with db.reading() as conn:
            seconds = int(db.settings(conn)["session_seconds"])
        response.set_cookie(auth.COOKIE, token, httponly=True, secure=auth.secure_cookie(), samesite="lax", path="/mall-api", max_age=seconds)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/auth/wechat/login")
def wechat_login(body: dict, request: Request):
    v.allowed(body, {"code"})
    code = v.text(body, "code", maximum=512)
    with db.transaction() as conn:
        _throttle(conn, _client_ip(request), "login")
    appid, openid = code2session(code)
    with db.transaction() as conn:
        _schema(conn)
        row = conn.execute("SELECT u.* FROM integration_bindings b JOIN users u ON u.id=b.user_id WHERE b.app_id=? AND b.openid=?",
                           (appid, openid)).fetchone()
        if row:
            require(row["active"], "ACCOUNT_DISABLED", "该微信绑定的账号已停用，请联系客服", 403)
            out = _signed_in(conn, row)
            return _response(out, out["token"])
        conn.execute("DELETE FROM wechat_login_tickets WHERE expires_at<=?", (db.now(),))
        ticket = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO wechat_login_tickets VALUES(?,?,?,?,?)",
                     (hashlib.sha256(ticket.encode()).hexdigest(), appid, openid, db.now() + TICKET_TTL, db.now()))
    return _response({"status": "need_register", "ticket": ticket, "expires_in": TICKET_TTL})


def phone_from_code(phone_code):
    """Exchange a getPhoneNumber code for the WeChat-verified phone number (charged by WeChat per call)."""
    require(isinstance(phone_code, str) and 1 <= len(phone_code) <= 512, "PHONE_CODE", "手机号授权凭证无效")
    try:
        with HTTP_CLIENT(timeout=10, follow_redirects=False) as client:
            response = client.post(promotion.WECHAT_API + "/wxa/business/getuserphonenumber",
                                   params={"access_token": promotion.access_token()}, json={"code": phone_code})
            response.raise_for_status()
            value = response.json()
    except (httpx.HTTPError, ValueError):
        fail("WECHAT_NETWORK", "暂时无法获取微信手机号，请手动填写", 502)
    info = value.get("phone_info") if isinstance(value, dict) and not value.get("errcode") else None
    number = info.get("purePhoneNumber") if isinstance(info, dict) else None
    require(isinstance(number, str) and 5 <= len(number) <= 20, "PHONE_CODE", "未能获取微信手机号，请手动填写")
    return number


@router.post("/auth/wechat/register")
def wechat_register(body: dict, request: Request):
    v.allowed(body, {"ticket", "name", "phone", "phone_code", "referral_code", "sales_code"})
    ticket = v.text(body, "ticket", minimum=20, maximum=128)
    name = v.text(body, "name", maximum=100)
    phone = phone_from_code(body["phone_code"]) if body.get("phone_code") else v.phone(body)
    referral_code = v.text(body, "referral_code", minimum=0, maximum=128) if body.get("referral_code") else ""
    sales_code = v.text(body, "sales_code", minimum=0, maximum=128) if body.get("sales_code") else ""
    with db.transaction() as conn:
        _throttle(conn, _client_ip(request), "register")
    with db.transaction() as conn:
        _schema(conn)
        digest = hashlib.sha256(ticket.encode()).hexdigest()
        row = conn.execute(db.for_update("SELECT * FROM wechat_login_tickets WHERE token_hash=?", conn), (digest,)).fetchone()
        require(row and row["expires_at"] > db.now(), "WECHAT_TICKET", "微信授权已过期，请重新点击「微信一键登录」", 409)
        conn.execute("DELETE FROM wechat_login_tickets WHERE token_hash=?", (digest,))
        require(not conn.execute("SELECT 1 FROM integration_bindings WHERE app_id=? AND openid=?", (row["app_id"], row["openid"])).fetchone(),
                "WECHAT_BOUND", "此微信已注册或已关联账号，请直接使用微信登录", 409)
        referrer = auth.resolve_referrer(conn, referral_code) if referral_code else None
        username = "wx_" + secrets.token_hex(5)
        while conn.execute("SELECT 1 FROM users WHERE " + db.username_where(conn), (db.username_value(conn, username),)).fetchone():
            username = "wx_" + secrets.token_hex(5)
        user = auth.create_user(conn, username=username, password=None, name=name, phone=phone, role="user",
                                referrer_id=referrer, password_hash_value=auth.wechat_only_password())
        db.upsert(conn, "integration_bindings", ("user_id", "app_id", "openid", "created_at"),
                  (user["id"], row["app_id"], row["openid"], db.now()), ("user_id", "app_id"), ("openid", "created_at"))
        db.audit(conn, user, "auth.register", "user", user["id"], {"method": "wechat", "phone_verified": bool(body.get("phone_code"))})
        binding = promotion.bind_customer(conn, user["id"], sales_code.strip(), strict=False) if sales_code else None
        fresh = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        out = _signed_in(conn, fresh)
        out["sales_binding"] = binding
    return _response(out, out["token"])
