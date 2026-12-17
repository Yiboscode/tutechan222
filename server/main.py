"""Application factory; no default privileged credentials and no automatic mock seed."""
from contextlib import asynccontextmanager
import hashlib
import logging
import os
import sqlite3
import pymysql
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from . import admin, auth, catalog, commerce, dashboard, db, management, media, paper_tickets, payments, promotion, validation as v
from . import water_tickets, wechat_auth
from .errors import fail, require

log = logging.getLogger("mall")
router = APIRouter()


@router.get("/health")
def health():
    with db.reading() as conn:
        conn.execute("SELECT 1").fetchone()
    return catalog.result({"status": "ok"})


@router.get("/bootstrap")
def bootstrap(request: Request):
    from .integrations import capabilities
    user = None
    if auth.session_token(request)[0]:
        try:
            user = auth.current_user(request)
        except HTTPException as exc:
            if exc.status_code not in (401, 403):
                raise
    with db.reading() as conn:
        config = db.settings(conn)
        public = {key: config[key] for key in ("rules_confirmed", "merchant_bps", "platform_bps", "referral_bps", "store_bps", "counterfeit_multiplier", "water_gift_every", "buyout_price_cents", "video_min_seconds", "video_max_seconds")}
        abilities = {**capabilities(config), "qrcode": promotion.qr_source()}
        return catalog.result({"user": user, "cities": db.rows(conn, "SELECT * FROM cities WHERE active=1 ORDER BY name"), "communities": db.rows(conn, "SELECT * FROM communities WHERE active=1 ORDER BY name"), "config": public, "capabilities": abilities})


@router.post("/auth/register")
def register(body: dict, request: Request):
    v.allowed(body, {"username", "password", "name", "phone", "referral_code", "sales_code"})
    ip = request.client.host if request.client else "unknown"
    username = v.text(body, "username", minimum=3, maximum=64)
    name = v.text(body, "name", maximum=100)
    phone = v.phone(body)
    referral_code = v.text(body, "referral_code", minimum=0, maximum=128) if body.get("referral_code") is not None else ""
    sales_code = v.text(body, "sales_code", minimum=0, maximum=128) if body.get("sales_code") is not None else ""
    with db.transaction() as conn:
        cutoff = db.now() - 3600
        conn.execute("DELETE FROM login_attempts WHERE created_at<? AND username LIKE 'register:%'", (cutoff,))
        reg_count = conn.execute("SELECT count(*) FROM login_attempts WHERE ip=? AND username LIKE 'register:%' AND created_at>=?", (ip, cutoff)).fetchone()[0]
        require(reg_count < 30, "RATE_LIMIT", "注册尝试过多，请稍后再试", 429)
        conn.execute("INSERT INTO login_attempts(ip,username,created_at) VALUES(?,?,?)", (ip, "register:", db.now()))
    password = body.get("password")
    password_hash_value = auth.password_hash(password)
    with db.transaction() as conn:
        referrer = auth.resolve_referrer(conn, referral_code) if referral_code else None
        user = auth.create_user(conn, username=username, password=password, name=name, phone=phone, role="user", referrer_id=referrer, password_hash_value=password_hash_value)
        db.audit(conn, user, "auth.register", "user", user["id"])
        # A customer code scanned before registering binds the new customer to that salesperson.
        binding = promotion.bind_customer(conn, user["id"], sales_code.strip(), strict=False) if sales_code else None
        return catalog.result({"user": user, "sales_binding": binding})


def _check_login_rate(conn, ip, login_key):
    cutoff = db.now() - 900
    ip_count = conn.execute("SELECT count(*) FROM login_attempts WHERE ip=? AND username NOT LIKE 'register:%' AND created_at>=?", (ip, cutoff)).fetchone()[0]
    user_count = conn.execute("SELECT count(*) FROM login_attempts WHERE username=? AND created_at>=?", (login_key, cutoff)).fetchone()[0]
    require(ip_count < 20 and user_count < 10, "RATE_LIMIT", "登录尝试过多，请15分钟后重试", 429)


@router.post("/auth/login")
def login(body: dict, request: Request):
    username = v.text(body, "username", minimum=3, maximum=64)
    password = body.get("password")
    require(isinstance(password, str) and 1 <= len(password) <= 128, "CREDENTIALS", "账号或密码错误", 401)
    # Actual peer IP only. Reverse-proxy headers never control authentication throttles.
    ip = request.client.host if request.client else "unknown"
    # PBKDF2 verification is CPU-heavy; compute it before taking the write lock.
    login_key = "login:" + db.fold_username(username)
    with db.reading() as conn:
        _check_login_rate(conn, ip, login_key)
        row = conn.execute("SELECT * FROM users WHERE " + db.username_where(conn) + " AND active=1",
                           (db.username_value(conn, username),)).fetchone()
    expected_hash = row["password_hash"] if row else None
    good = auth.password_matches(password, expected_hash or auth.DUMMY_HASH) and expected_hash is not None
    with db.transaction() as conn:
        _check_login_rate(conn, ip, login_key)
        conn.execute("DELETE FROM login_attempts WHERE created_at<? AND username NOT LIKE 'register:%'", (db.now() - 900,))
        row = conn.execute("SELECT * FROM users WHERE " + db.username_where(conn) + " AND active=1",
                           (db.username_value(conn, username),)).fetchone()
        good = good and row is not None and row["password_hash"] == expected_hash
        if good:
            if row["role"] == "merchant":
                merchant = conn.execute("SELECT status FROM merchants WHERE id=?", (row["merchant_id"],)).fetchone()
                require(merchant and merchant[0] == "approved", "MERCHANT_INACTIVE", "供应商尚未获批或已停用", 403)
            if row["role"] == "store":
                store = conn.execute("SELECT active FROM stores WHERE id=?", (row["store_id"],)).fetchone()
                require(store and store[0], "STORE_INACTIVE", "门店已停用", 403)
            token, csrf = auth.issue_session(conn, row["id"])
            user = auth.public_user(row, conn)
            conn.execute("DELETE FROM login_attempts WHERE ip=? AND username=?", (ip, login_key))
            db.audit(conn, user, "auth.login", "user", user["id"])
        else:
            conn.execute("INSERT INTO login_attempts(ip,username,created_at) VALUES(?,?,?)", (ip, login_key, db.now()))
    if not good:
        fail("CREDENTIALS", "账号或密码错误", 401)
    response_body = {"user": user, "csrf_token": csrf}
    if body.get("client") == "bearer":
        response_body["token"] = token
    response = JSONResponse(catalog.result(response_body))
    with db.reading() as conn:
        session_seconds = int(db.settings(conn)["session_seconds"])
    response.set_cookie(auth.COOKIE, token, httponly=True, secure=auth.secure_cookie(), samesite="lax", path="/mall-api", max_age=session_seconds)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/auth/me")
def me(request: Request, user=Depends(auth.current_user)):
    return catalog.result({"user": user, "csrf_token": request.state.csrf_token})


@router.post("/auth/logout")
def logout(request: Request, user=Depends(auth.current_user)):
    token, _ = auth.session_token(request)
    with db.transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
        db.audit(conn, user, "auth.logout", "user", user["id"])
    response = JSONResponse(catalog.result({"logged_out": True}))
    response.delete_cookie(auth.COOKIE, path="/mall-api", httponly=True, secure=auth.secure_cookie(), samesite="lax")
    return response


@router.post("/auth/password")
def change_password(body: dict, user=Depends(auth.current_user)):
    # PBKDF2 hashing happens before the write transaction (D01).
    with db.reading() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        current_hash = row["password_hash"]
        # Accounts created by WeChat login have no password yet: the first one is set without an old password.
        if auth.has_password(current_hash):
            require(auth.password_matches(body.get("old_password"), current_hash), "PASSWORD", "原密码错误", 403)
        new_hash = auth.password_hash(body.get("new_password"))
    with db.transaction() as conn:
        now_hash = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()["password_hash"]
        require(now_hash == current_hash, "PASSWORD_CHANGED", "密码已被修改，请重新登录后重试", 409)
        conn.execute("UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?", (new_hash, user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        db.audit(conn, user, "auth.password_changed", "user", user["id"])
        return catalog.result({"sessions_revoked": True})


@asynccontextmanager
async def lifespan(app):
    db.init_db()
    yield


def create_app():
    app = FastAPI(title="土特产商城一期 API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(media.MediaUploadLimit)

    @app.middleware("http")
    async def security_headers(request, call_next):
        # Signed provider webhooks authenticate their raw body; CSRF applies to session dependencies only.
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin:
                allowed = set(x.strip() for x in os.environ.get("MALL_ALLOWED_ORIGINS", "").split(",") if x.strip())
                if auth.development():
                    allowed.update({"http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:8801", "http://localhost:8801"})
                if origin not in allowed:
                    return JSONResponse({"error": {"code": "ORIGIN", "message": "请求来源未获允许"}}, status_code=403)
        response = await call_next(request)
        renew_token = getattr(request.state, "renew_session_token", None)
        if renew_token and not request.headers.get("Authorization"):
            response.set_cookie(auth.COOKIE, renew_token, httponly=True, secure=auth.secure_cookie(),
                                samesite="lax", path="/mall-api",
                                max_age=int(getattr(request.state, "renew_session_seconds", 7200)))
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.url.path.startswith("/mall-api") and "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
        return JSONResponse({"error": detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"error": {"code": "VALIDATION", "message": "请求字段类型或格式无效"}}, status_code=422)

    @app.exception_handler(pymysql.IntegrityError)
    @app.exception_handler(sqlite3.IntegrityError)
    async def database_conflict(request, exc):
        return JSONResponse({"error": {"code": "CONFLICT", "message": "账号、小区绑定或记录已存在，或关联对象无效"}}, status_code=409)

    @app.exception_handler(pymysql.OperationalError)
    @app.exception_handler(pymysql.InterfaceError)
    async def mysql_unavailable(request, exc):
        log.warning("MySQL request failed for %s (driver code %s)", request.url.path, exc.args[0] if exc.args else "-")
        return JSONResponse({"error": {"code": "DATABASE_UNAVAILABLE", "message": "数据库暂时无法处理请求，请稍后重试"}}, status_code=503)

    @app.exception_handler(Exception)
    async def unexpected_error(request, exc):
        log.exception("Unhandled mall request error: %s", request.url.path)
        return JSONResponse({"error": {"code": "INTERNAL", "message": "服务暂时无法完成请求，请联系管理员"}}, status_code=500)

    from .integrations import router as integration_router
    from .profitsharing import router as profitsharing_router
    # dashboard.router and paper_tickets.router must precede admin.router: GET /admin/{module} is a catch-all
    # (GET /admin/paper-tickets would otherwise be answered as an unknown table).
    for child in (router, media.router, catalog.router, management.router, promotion.router, dashboard.router, paper_tickets.router,
                  water_tickets.router, wechat_auth.router, payments.router, admin.router, integration_router, profitsharing_router):
        app.include_router(child, prefix="/mall-api")
    return app


app = create_app()
