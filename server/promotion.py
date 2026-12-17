"""Promotion QR codes, customer attribution and store ticket verification codes.

Three marketing codes, all opening the mini program:

* company  (scene ``c=home``)   - the company's own code, binds nobody, earns nobody a commission;
* referral (scene ``r=<code>``) - opens registration with the salesperson's referral code filled in,
  the new account becomes the salesperson's direct team member (``users.referrer_id``);
* customer (scene ``s=<code>``) - opens the mall and binds the customer to the salesperson
  (``users.sales_user_id``); that customer's orders count towards the salesperson's sales and
  carry the referral share.

Stores additionally show a verification code (scene ``w=<code>``) that customers scan to use
prepaid water tickets.

Images come from the WeChat ``getwxacodeunlimit`` API when the mini program AppID/AppSecret are
configured. Otherwise a plain QR code pointing at ``MALL_PUBLIC_BASE_URL/mall-api/qr/...`` is drawn;
that works once "扫普通链接二维码打开小程序" is configured for this URL prefix in the WeChat console.
"""
import base64
import hashlib
import html
import io
import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit

import httpx
from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from PIL import Image, UnidentifiedImageError

from . import auth, catalog, db, validation as v
from .errors import fail, require

router = APIRouter()
result, paged = catalog.result, catalog.paged
HTTP_CLIENT = httpx.Client
WECHAT_API = "https://api.weixin.qq.com"
CHINA = timezone(timedelta(hours=8))
ACTIVE_STATUSES = ("paid", "shipped", "delivering", "delivered", "completed")
ACTIVE_SQL = "('paid','shipped','delivering','delivered','completed')"

KINDS = {
    "company": {"prefix": "c", "page": "pages/home/index", "title": "公司推广码",
                "note": "公司统一推广码。客户扫码进入商城，不绑定个人，不产生个人提成。"},
    "referral": {"prefix": "r", "page": "pages/login/index", "title": "推荐码（发展团队）",
                 "note": "新用户扫码后进入注册页并自动填入您的推荐码，注册成功即成为您的直属成员。"},
    "customer": {"prefix": "s", "page": "pages/mall/index", "title": "客户码（计业绩）",
                 "note": "客户扫码进入澧沄商城并绑定为您的客户，之后的消费计入您的业绩，按规则产生推广提成。"},
    # Retired store code (w=); still parsed so old printouts show a clear message.
    "ticket": {"prefix": "w", "page": "pages/water/index", "title": "门店核销码（已停用）",
               "note": "水票改为门店或送水员扫描客户出示的核销码。"},
    # A customer's short-lived ticket code, scanned by the store or a rider.
    "holder": {"prefix": "h", "page": "pages/water/index", "title": "水票核销码",
               "note": "请向门店或送水员出示，由对方扫码核销。核销码几分钟后失效，可随时刷新。"},
    # One code per printed paper ticket; scanned by delivery staff, the store or an administrator.
    "paper": {"prefix": "t", "page": "pages/water/index", "title": "纸质水票",
              "note": "送水时由送水员或门店用小程序扫码核销，一张票只能核销一次。"},
}
PREFIXES = {value["prefix"]: key for key, value in KINDS.items()}
CODE_PATTERN = re.compile(r"[A-Za-z0-9_-]{4,40}")
QR_MIMES = {"image/png": "PNG", "image/jpeg": "JPEG"}
MAX_QR_BYTES = 1024 * 1024


# ---------------------------------------------------------------- configuration

def wechat_credentials():
    appid = os.environ.get("WECHATPAY_APP_ID", "").strip()
    secret = os.environ.get("WECHAT_MINIAPP_SECRET", "").strip()
    return (appid, secret) if appid and secret else None


def public_base():
    base = os.environ.get("MALL_PUBLIC_BASE_URL", "").strip().rstrip("/")
    try:
        url = urlsplit(base)
        port = url.port
    except ValueError:
        return ""
    allowed = ("https", "http") if auth.development() else ("https",)
    if (url.scheme in allowed and url.hostname and "\\" not in base and not any(c.isspace() for c in base)
            and not url.path and not url.query and not url.fragment and url.username is None
            and (port is None or port > 0)):
        return base
    return ""


def qrcode_library():
    try:
        import qrcode  # noqa: F401
        return True
    except ImportError:
        return False


def qr_source():
    """Which generator is available: 'wxacode', 'link' or None (MALL_QRCODE_MODE=auto|wxacode|link|off)."""
    mode = os.environ.get("MALL_QRCODE_MODE", "auto").strip().lower()
    if mode == "off":
        return None
    if mode in ("auto", "wxacode") and wechat_credentials():
        return "wxacode"
    if mode in ("auto", "link") and public_base() and qrcode_library():
        return "link"
    return None


def wxacode_env():
    value = os.environ.get("WECHAT_WXACODE_ENV", "release").strip().lower()
    return value if value in ("release", "trial", "develop") else "release"


# ---------------------------------------------------------------- generators

def access_token(force=False):
    credentials = wechat_credentials()
    require(credentials, "WECHAT_NOT_CONFIGURED", "小程序身份服务尚未配置", 503)
    appid, secret = credentials
    if not force:
        with db.reading() as conn:
            row = conn.execute("SELECT token,expires_at FROM wechat_tokens WHERE app_id=?", (appid,)).fetchone()
        if row and row["expires_at"] > db.now() + 300:
            return row["token"]
    try:
        with HTTP_CLIENT(timeout=10, follow_redirects=False) as client:
            response = client.post(WECHAT_API + "/cgi-bin/stable_token", json={"grant_type": "client_credential", "appid": appid, "secret": secret, "force_refresh": bool(force)})
            response.raise_for_status()
            value = response.json()
    except (httpx.HTTPError, ValueError):
        fail("WECHAT_NETWORK", "暂时无法连接微信服务生成小程序码", 502)
    token = value.get("access_token") if isinstance(value, dict) else None
    expires = value.get("expires_in", 7200) if isinstance(value, dict) else None
    require(isinstance(token, str) and 0 < len(token) <= 4096 and not value.get("errcode")
            and type(expires) is int and 0 < expires <= 86400,
            "WECHAT_TOKEN", "微信接口凭证获取失败，请检查小程序 AppSecret 配置", 502)
    with db.transaction() as conn:
        db.upsert(conn, "wechat_tokens", ("app_id", "token", "expires_at"), (appid, token, db.now() + expires),
                  ("app_id",), ("token", "expires_at"))
    return token


def valid_qr_image(mime, data):
    if mime not in QR_MIMES or not 0 < len(data) <= MAX_QR_BYTES:
        return False
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != QR_MIMES[mime] or not (0 < image.width <= 1024 and 0 < image.height <= 1024):
                return False
            image.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError):
        return False
    return True


def fetch_wxacode(scene, page):
    env = wxacode_env()
    body = {"scene": scene, "page": page, "check_path": env == "release", "env_version": env, "width": 430}
    for attempt in range(2):
        token = access_token(force=attempt > 0)
        try:
            with HTTP_CLIENT(timeout=15, follow_redirects=False) as client:
                with client.stream("POST", WECHAT_API + "/wxa/getwxacodeunlimit", params={"access_token": token}, json=body,
                                   headers={"Accept-Encoding": "identity"}) as response:
                    require(response.headers.get("content-encoding", "identity").lower() == "identity",
                            "WXACODE_FAILED", "微信小程序码响应编码无效", 502)
                    mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    status = response.status_code
                    data = bytearray()
                    for chunk in response.iter_raw(chunk_size=65536):
                        require(len(data) + len(chunk) <= MAX_QR_BYTES, "WXACODE_FAILED", "微信小程序码响应超过大小限制", 502)
                        data.extend(chunk)
        except httpx.HTTPError:
            fail("WECHAT_NETWORK", "暂时无法连接微信服务生成小程序码", 502)
        if status == 200 and mime.startswith("image/"):
            require(valid_qr_image(mime, data), "WXACODE_FAILED", "微信小程序码响应图片无效", 502)
            return mime, bytes(data)
        try:
            error = json.loads(data)
        except (ValueError, UnicodeError):
            error = {}
        code = error.get("errcode") if isinstance(error, dict) and type(error.get("errcode")) is int else None
        if code in (40001, 42001) and attempt == 0:
            continue
        hint = "页面尚未发布，测试阶段请设置 WECHAT_WXACODE_ENV=trial" if code == 41030 else "错误码 %s" % code
        fail("WXACODE_FAILED", "微信小程序码生成失败（%s）" % hint, 502)
    fail("WXACODE_FAILED", "微信小程序码生成失败", 502)


def link_url(prefix, code):
    return public_base() + "/mall-api/qr/" + prefix + "/" + quote(code, safe="")


def draw_link_code(url):
    import qrcode
    image = qrcode.make(url, box_size=10, border=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "image/png", buffer.getvalue()


def code_image(kind, code, *, cache=True):
    """Return (mime, bytes, source) for a promotion/verification code, cached per scene unless cache=False."""
    source = qr_source()
    require(source, "QRCODE_NOT_CONFIGURED", "二维码服务尚未配置：请在服务端配置小程序 AppID/AppSecret，或配置 MALL_PUBLIC_BASE_URL 并安装 qrcode 组件", 503)
    spec = KINDS[kind]
    scene = spec["prefix"] + "=" + code
    profile = (wechat_credentials()[0], wxacode_env()) if source == "wxacode" else (public_base(),)
    key = hashlib.sha256("|".join((source, *profile, spec["page"], scene)).encode()).hexdigest()
    with db.reading() as conn:
        row = conn.execute("SELECT mime,data FROM qrcode_cache WHERE cache_key=?", (key,)).fetchone()
    if row and row["mime"] in QR_MIMES and 0 < len(row["data"]) <= MAX_QR_BYTES:
        return row["mime"], bytes(row["data"]), source
    mime, data = fetch_wxacode(scene, spec["page"]) if source == "wxacode" else draw_link_code(link_url(spec["prefix"], code))
    if not cache:
        return mime, data, source
    with db.transaction() as conn:
        db.upsert(conn, "qrcode_cache", ("cache_key", "mime", "data", "source", "created_at"),
                  (key, mime, data, source, db.now()), ("cache_key",), ("mime", "data", "source", "created_at"))
    return mime, data, source


def code_payload(kind, value, **extra):
    mime, data, source = code_image(kind, value)
    spec = KINDS[kind]
    return {"type": kind, "title": spec["title"], "note": spec["note"], "scene": spec["prefix"] + "=" + value,
            "page": spec["page"], "source": source, "image": "data:%s;base64,%s" % (mime, base64.b64encode(data).decode()),
            "link": link_url(spec["prefix"], value) if source == "link" else None, **extra}


# ---------------------------------------------------------------- customer attribution

def mask_name(name):
    name = str(name or "")
    return name[:1] + "*" * max(1, len(name) - 1) if name else ""


def mask_phone(phone):
    phone = str(phone or "")
    return phone[:3] + "****" + phone[-4:] if len(phone) >= 7 else "***"


def seller_by_code(conn, code):
    if not isinstance(code, str) or not CODE_PATTERN.fullmatch(code):
        return None
    return conn.execute("SELECT id,name,tier FROM users WHERE referral_code=? AND active=1 AND tier IS NOT NULL", (code,)).fetchone()


def bind_customer(conn, user_id, code, *, strict=True):
    """Bind a consumer to the salesperson behind a customer code. The first binding stays.

    With strict=False invalid codes are ignored (used during registration, where a stale
    scanned code must not block account creation) and None is returned.
    """
    row = conn.execute(db.for_update("SELECT id,role,sales_user_id FROM users WHERE id=?", conn), (user_id,)).fetchone()
    seller = seller_by_code(conn, code)
    problem = None
    if not row:
        problem = ("NOT_FOUND", "用户不存在", 404)
    elif row["role"] != "user":
        problem = ("SALES_BIND_ROLE", "仅消费者账号可以绑定专属业务员", 403)
    elif not seller:
        problem = ("SALES_CODE", "客户码无效或业务员尚未加入营销体系", 404)
    elif seller["id"] == user_id:
        problem = ("SALES_SELF", "不能绑定自己的客户码", 409)
    if problem:
        if strict:
            fail(*problem)
        return None
    if row["sales_user_id"]:
        current = conn.execute("SELECT id,name FROM users WHERE id=?", (row["sales_user_id"],)).fetchone()
        same = row["sales_user_id"] == seller["id"]
        return {"status": "already" if same else "kept", "changed": False,
                "sales_user": {"id": current["id"], "name": current["name"]} if current else None}
    conn.execute("UPDATE users SET sales_user_id=?,sales_bound_at=? WHERE id=?", (seller["id"], db.now(), user_id))
    db.audit(conn, user_id, "marketing.customer_bind", "user", user_id, {"sales_user_id": seller["id"]})
    return {"status": "bound", "changed": True, "sales_user": {"id": seller["id"], "name": seller["name"]}}


def month_start(now=None):
    current = datetime.fromtimestamp(now or db.now(), CHINA)
    return int(datetime(current.year, current.month, 1, tzinfo=CHINA).timestamp())


def performance(conn, user_id):
    def one(sql, args=()):
        return conn.execute(sql, args).fetchone()
    base = "FROM orders WHERE referral_user_id=? AND paid_at IS NOT NULL AND status IN " + ACTIVE_SQL
    total = one("SELECT count(*),COALESCE(SUM(paid_cents),0),count(DISTINCT user_id) " + base, (user_id,))
    completed = one("SELECT count(*),COALESCE(SUM(paid_cents),0) " + base + " AND status='completed'", (user_id,))
    month = one("SELECT count(*),COALESCE(SUM(paid_cents),0) " + base + " AND paid_at>=?", (user_id, month_start()))
    commission = one("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='referral' AND owner_id=? AND kind IN ('settlement','refund')", (user_id,))[0]
    month_key = "LEFT(TIMESTAMPADD(SECOND,paid_at+28800,'1970-01-01'),7)" if db.is_mysql(conn) else "strftime('%Y-%m',paid_at,'unixepoch','+8 hours')"
    trend = db.rows(conn, f"SELECT {month_key} AS month,count(*) AS order_count,COALESCE(SUM(paid_cents),0) AS sales_cents " + base + " AND paid_at>=? GROUP BY month ORDER BY month", (user_id, db.now() - 190 * 86400))
    return {
        "customer_count": one("SELECT count(*) FROM users WHERE sales_user_id=?", (user_id,))[0],
        "team_count": one("SELECT count(*) FROM users WHERE referrer_id=?", (user_id,))[0],
        "order_count": total[0], "sales_cents": total[1], "buyer_count": total[2],
        "completed_order_count": completed[0], "completed_sales_cents": completed[1],
        "month_order_count": month[0], "month_sales_cents": month[1],
        "commission_cents": commission, "trend": trend[-6:],
    }


# ---------------------------------------------------------------- routes: marketing

@router.get("/marketing/qrcode")
def marketing_qrcode(type: str = Query("customer", pattern="^(company|referral|customer)$"), user=Depends(auth.current_user)):
    if type == "company":
        return result(code_payload("company", "home"))
    require(user.get("tier") is not None, "MARKETING_REQUIRED", "加入营销体系后才有个人推荐码与客户码", 403)
    auth.permission(user, "marketing.self")
    return result(code_payload(type, user["referral_code"], owner_name=user["name"]))


@router.post("/marketing/bind")
def marketing_bind(body: dict, user=Depends(auth.current_user)):
    v.allowed(body, {"code"})
    code = v.text(body, "code", minimum=4, maximum=40)
    with db.transaction() as conn:
        return result(bind_customer(conn, user["id"], code))


@router.get("/marketing/sales-binding")
def marketing_sales_binding(user=Depends(auth.current_user)):
    with db.reading() as conn:
        row = conn.execute("SELECT u.sales_bound_at,s.id,s.name FROM users u LEFT JOIN users s ON s.id=u.sales_user_id WHERE u.id=?", (user["id"],)).fetchone()
        return result({"bound": bool(row and row["id"]), "sales_user": {"id": row["id"], "name": row["name"]} if row and row["id"] else None, "bound_at": row["sales_bound_at"] if row else None})


@router.get("/marketing/performance")
def marketing_performance(user=Depends(auth.current_user)):
    auth.permission(user, "marketing.self")
    with db.reading() as conn:
        return result(performance(conn, user["id"]))


@router.get("/marketing/customers")
def marketing_customers(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), user=Depends(auth.current_user)):
    page = getattr(page, "default", page)
    page_size = getattr(page_size, "default", page_size)
    auth.permission(user, "marketing.self")
    with db.reading() as conn:
        total = conn.execute("SELECT count(*) FROM users WHERE sales_user_id=?", (user["id"],)).fetchone()[0]
        rows = db.rows(conn, "SELECT u.id,u.name,u.phone,u.sales_bound_at,"
                             "(SELECT count(*) FROM orders o WHERE o.user_id=u.id AND o.referral_user_id=? AND o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + ") AS order_count,"
                             "(SELECT COALESCE(SUM(o.paid_cents),0) FROM orders o WHERE o.user_id=u.id AND o.referral_user_id=? AND o.paid_at IS NOT NULL AND o.status IN " + ACTIVE_SQL + ") AS sales_cents "
                             "FROM users u WHERE u.sales_user_id=? ORDER BY u.sales_bound_at DESC,u.id LIMIT ? OFFSET ?",
                       (user["id"], user["id"], user["id"], page_size, (page - 1) * page_size))
        items = [{"id": r["id"], "name_masked": mask_name(r["name"]), "phone_masked": mask_phone(r["phone"]), "bound_at": r["sales_bound_at"],
                  "order_count": r["order_count"], "sales_cents": r["sales_cents"]} for r in rows]
        return paged(items, total, page, page_size)


# ---------------------------------------------------------------- routes: store verification code

def ensure_ticket_code(conn, store_id):
    row = conn.execute(db.for_update("SELECT ticket_code FROM stores WHERE id=?", conn), (store_id,)).fetchone()
    require(row, "STORE", "门店不存在", 404)
    if row["ticket_code"]:
        return row["ticket_code"]
    for _ in range(5):
        code = secrets.token_urlsafe(9)
        if not conn.execute("SELECT 1 FROM stores WHERE ticket_code=?", (code,)).fetchone():
            conn.execute("UPDATE stores SET ticket_code=? WHERE id=?", (code, store_id))
            return code
    fail("TICKET_CODE", "核销码生成失败，请重试", 500)


@router.get("/store/ticket-qrcode")
def store_ticket_qrcode(user=Depends(auth.current_user)):
    """Retired 2026-11-27: the store scans the customer's code instead of showing its own."""
    auth.require_role(user, "store")
    fail("TICKET_FLOW_CHANGED", "水票改为门店扫描客户出示的核销码，门店不再展示核销码", 410)


@router.get("/store/ticket-redemptions")
def store_ticket_redemptions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), user=Depends(auth.current_user)):
    page = getattr(page, "default", page)
    page_size = getattr(page_size, "default", page_size)
    auth.require_role(user, "store")
    store_id = user["store_id"]
    today = int(datetime.now(CHINA).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    with db.reading() as conn:
        quantities = ("SELECT COALESCE(SUM(j.quantity),0) FROM JSON_TABLE(o.items, '$[*]' COLUMNS(quantity BIGINT PATH '$.quantity')) j"
                      if db.is_mysql(conn) else "SELECT COALESCE(SUM(json_extract(j.value,'$.quantity')),0) FROM json_each(o.items) j")
        total = conn.execute("SELECT count(DISTINCT batch_id) FROM ticket_redemptions WHERE store_id=?", (store_id,)).fetchone()[0]
        rows = db.rows(conn, "SELECT t.batch_id,SUM(t.quantity) AS quantity,MAX(t.created_at) AS created_at,u.name,u.phone,a.name AS staff_name,r.actor_role FROM ticket_redemptions t JOIN users u ON u.id=t.user_id LEFT JOIN ticket_redemption_staff r ON r.batch_id=t.batch_id LEFT JOIN users a ON a.id=r.actor_id WHERE t.store_id=? GROUP BY t.batch_id,u.name,u.phone,a.name,r.actor_role ORDER BY created_at DESC,t.batch_id LIMIT ? OFFSET ?",
                       (store_id, page_size, (page - 1) * page_size))
        stats = {
            "today_quantity": conn.execute("SELECT COALESCE(SUM(quantity),0) FROM ticket_redemptions WHERE store_id=? AND created_at>=?", (store_id, today)).fetchone()[0],
            "total_quantity": conn.execute("SELECT COALESCE(SUM(quantity),0) FROM ticket_redemptions WHERE store_id=?", (store_id,)).fetchone()[0],
            "outstanding": conn.execute(f"SELECT COALESCE(SUM(({quantities})-(SELECT COALESCE(SUM(t.quantity),0) FROM ticket_redemptions t WHERE t.order_id=o.id)),0) FROM orders o WHERE o.store_id=? AND o.kind='ticket' AND o.status='paid'", (store_id,)).fetchone()[0],
        }
        roles = {"store": "门店", "rider": "送水员"}
        items = [{"batch_id": r["batch_id"], "quantity": r["quantity"], "created_at": r["created_at"], "customer_name": mask_name(r["name"]), "phone_masked": mask_phone(r["phone"]),
                  "staff_name": r["staff_name"] or "", "staff_role": roles.get(r["actor_role"], "客户自助（旧流程）")} for r in rows]
        output = paged(items, total, page, page_size)
        output["data"]["stats"] = stats
        return output


# ---------------------------------------------------------------- plain-link landing page

LANDING = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>澧沄臻品商城</title><style>body{{margin:0;font:16px/1.7 -apple-system,'PingFang SC','Microsoft YaHei',sans-serif;background:#f4f5f7;color:#1d2129}}
main{{max-width:420px;margin:18vh auto;padding:32px 28px;background:#fff;border-radius:16px;text-align:center}}h1{{font-size:20px;margin:0 0 12px}}p{{color:#4e5969;margin:6px 0}}</style></head>
<body><main><h1>澧沄臻品商城</h1><p>{title}</p><p>请使用<strong>微信</strong>扫描此二维码，打开小程序继续。</p></main></body></html>"""


@router.get("/qr/{prefix}/{code}")
def qr_landing(prefix: str, code: str):
    kind = PREFIXES.get(prefix)
    title = KINDS[kind]["title"] if kind and CODE_PATTERN.fullmatch(code or "") else "二维码无效"
    return HTMLResponse(LANDING.format(title=html.escape(title)), headers={"Cache-Control": "public, max-age=300", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'", "Referrer-Policy": "no-referrer"})
