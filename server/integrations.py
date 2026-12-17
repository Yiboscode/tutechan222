"""Credential-gated WeChat Pay v3 and Kuaidi100 adapters.

Protocol references: official wechatpay-apiv3/wechatpay-go and
kuaidi100-api/python-demo. Explicit development logistics mock is labelled;
payment provider results always require real signatures.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import io
import json
import logging
import os
from pathlib import Path
import secrets
import time
from urllib.parse import quote, urlencode, urlsplit

import httpx
from cryptography import x509
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from . import auth, commerce, db
from .errors import fail, require

router = APIRouter()
log = logging.getLogger("mall.integrations")
WECHAT_API = "https://api.mch.weixin.qq.com"
KUAIDI_API = "https://poll.kuaidi100.com/poll/query.do"
HTTP_CLIENT = httpx.Client


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def configured():
    # Real WeChat Pay stays off until the deployment explicitly opts in.
    if os.environ.get("MALL_ENABLE_WECHAT_PAY") != "1":
        return False
    required = ("WECHATPAY_MCH_ID", "WECHATPAY_APP_ID", "WECHATPAY_MERCHANT_SERIAL",
                "WECHATPAY_PRIVATE_KEY_FILE", "WECHATPAY_API_V3_KEY", "MALL_PUBLIC_BASE_URL")
    if not all(os.environ.get(key) for key in required):
        return False
    base = urlsplit(os.environ["MALL_PUBLIC_BASE_URL"])
    if base.scheme != "https" or not base.hostname or base.username or base.password or base.query or base.fragment or base.path not in ("", "/"):
        return False
    if len(os.environ["WECHATPAY_API_V3_KEY"].encode()) != 32 or not Path(os.environ["WECHATPAY_PRIVATE_KEY_FILE"]).is_file():
        return False
    public = os.environ.get("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE")
    certificates = os.environ.get("WECHATPAY_PLATFORM_CERT_FILE", "").split(os.pathsep)
    return bool((public and Path(public).is_file() and os.environ.get("WECHATPAY_PLATFORM_KEY_ID")) or
                any(Path(path).is_file() for path in certificates if path))


def logistics_mode():
    provider = os.environ.get("MALL_LOGISTICS_PROVIDER", "kuaidi100")
    if provider == "mock":
        return "mock" if auth.development() else "disabled"
    return "kuaidi100" if provider == "kuaidi100" and os.environ.get("KUAIDI100_KEY") and os.environ.get("KUAIDI100_CUSTOMER") else "unconfigured"


def capabilities(settings_dict=None):
    from .media import video_tools
    from .profitsharing import mode as profitsharing_mode
    settings_dict = settings_dict or {}
    ready = configured() and bool(settings_dict.get("rules_confirmed"))
    from . import paymodes
    methods = paymodes.methods(ready)
    return {"payments": ready, "payment_provider": "wechatpay" if ready else None,
            "payment_methods": methods, "online_payment": bool(methods),
            "alipay": paymodes.alipay_mode(), "bankcard": paymodes.bankcard_mode(),
            "wechat_login": bool(os.environ.get("WECHATPAY_APP_ID") and os.environ.get("WECHAT_MINIAPP_SECRET")),
            "payment_configured": configured(), "rules_confirmed": bool(settings_dict.get("rules_confirmed")),
            "logistics": logistics_mode() in ("mock", "kuaidi100"),
            "logistics_mode": logistics_mode(),
            "maps": True, "sandbox": auth.development(),
            "video_upload": all(video_tools()),
            "payouts": False,
            "profitsharing_mode": profitsharing_mode() if auth.development() or profitsharing_mode() != "mock" else "disabled",
            "payment_note": "支付已配置" if ready else "请先配置商户证书并确认分账与赔付规则",
            "payout_note": "提现审批后保留待出款状态；需核对真实收款主体及支付服务商出款能力"}


def _schema(conn):
    if db.is_mysql(conn):
        return
    conn.execute("""CREATE TABLE IF NOT EXISTS integration_attempts(
      kind TEXT NOT NULL,entity_id TEXT NOT NULL,external_no TEXT NOT NULL UNIQUE,
      provider_reference TEXT,response TEXT NOT NULL DEFAULT '{}',updated_at INTEGER NOT NULL,
      PRIMARY KEY(kind,entity_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS integration_events(
      event_id TEXT PRIMARY KEY,kind TEXT NOT NULL,body_hash TEXT NOT NULL,
      entity_id TEXT,status TEXT NOT NULL,created_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS integration_bindings(
      user_id TEXT NOT NULL REFERENCES users(id),app_id TEXT NOT NULL,openid TEXT NOT NULL,
      created_at INTEGER NOT NULL,PRIMARY KEY(user_id,app_id),UNIQUE(app_id,openid))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS tracking_cache(
      order_id TEXT PRIMARY KEY,carrier_code TEXT NOT NULL,tracking_no TEXT NOT NULL,
      response TEXT NOT NULL,fetched_at INTEGER NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS integration_jobs(
      outbox_id TEXT PRIMARY KEY,lease_until INTEGER NOT NULL DEFAULT 0,
      attempts INTEGER NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '',updated_at INTEGER NOT NULL)""")


def external_number(kind, entity_id):
    return ("P" if kind == "payment" else "R") + hashlib.sha256(entity_id.encode()).hexdigest()[:31]


def ensure_attempt(kind, entity_id):
    with db.transaction() as conn:
        _schema(conn)
        db.insert_if_absent(conn, "integration_attempts", ("kind", "entity_id", "external_no", "updated_at"),
                            (kind, entity_id, external_number(kind, entity_id), db.now()), ("kind", "entity_id"))
        return dict(conn.execute("SELECT * FROM integration_attempts WHERE kind=? AND entity_id=?", (kind, entity_id)).fetchone())


class WechatPay:
    def __init__(self):
        require(configured(), "PAYMENT_NOT_CONFIGURED", "微信支付商户资料或平台验签密钥尚未配置", 503)
        self.mch_id = os.environ["WECHATPAY_MCH_ID"]
        self.app_id = os.environ["WECHATPAY_APP_ID"]
        self.serial = os.environ["WECHATPAY_MERCHANT_SERIAL"]
        self.api_key = os.environ["WECHATPAY_API_V3_KEY"].encode()
        require(len(self.api_key) == 32, "PAYMENT_CONFIGURATION", "微信支付APIv3密钥长度不正确", 503)
        base = os.environ["MALL_PUBLIC_BASE_URL"].rstrip("/")
        require(base.startswith("https://") and "@" not in base, "PAYMENT_CONFIGURATION", "真实支付回调须使用受控HTTPS域名", 503)
        self.public_base = base
        try:
            self.private_key = serialization.load_pem_private_key(Path(os.environ["WECHATPAY_PRIVATE_KEY_FILE"]).read_bytes(), password=None)
        except (OSError, ValueError, TypeError):
            fail("PAYMENT_CONFIGURATION", "商户签名私钥无法加载，请检查服务端配置", 503)

    def sign(self, message):
        return base64.b64encode(self.private_key.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()

    def verification_key(self, serial):
        public_key = os.environ.get("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE")
        if public_key and hmac.compare_digest(serial, os.environ.get("WECHATPAY_PLATFORM_KEY_ID", "")):
            try:
                return serialization.load_pem_public_key(Path(public_key).read_bytes())
            except (OSError, ValueError):
                fail("PAYMENT_CONFIGURATION", "微信平台公钥无法加载", 503)
        paths = os.environ.get("WECHATPAY_PLATFORM_CERT_FILE", "").split(os.pathsep)
        for path in filter(None, paths):
            try:
                cert = x509.load_pem_x509_certificate(Path(path).read_bytes())
                actual = format(cert.serial_number, "X")
                if actual.lstrip("0").upper() != serial.lstrip("0").upper():
                    continue
                now = datetime.now(timezone.utc)
                require(cert.not_valid_before_utc <= now <= cert.not_valid_after_utc, "PLATFORM_CERT_EXPIRED", "平台验签证书已过期或尚未生效", 502)
                return cert.public_key()
            except (OSError, ValueError):
                continue
        # D06: 401 would trigger the web/miniprogram logout flow for a server-side
        # certificate problem; provider/verify failures must be 5xx-class.
        fail("SIGNATURE_CERTIFICATE", "未知的平台签名证书，请更新服务端证书配置", 502)

    def verify(self, headers, body):
        headers = {key.lower(): value for key, value in headers.items()}
        timestamp = headers.get("wechatpay-timestamp", "")
        nonce = headers.get("wechatpay-nonce", "")
        signature = headers.get("wechatpay-signature", "")
        serial = headers.get("wechatpay-serial", "")
        try:
            # D06: 401-class responses make browsers and the mini program log the
            # user out; verify failures on provider messages are 502-class.
            require(timestamp.isdigit() and abs(time.time() - int(timestamp)) <= 300,
                    "SIGNATURE_TIMESTAMP", "支付消息时间戳无效", 502)
            require(1 <= len(nonce) <= 128 and bool(serial), "SIGNATURE_HEADERS", "支付签名头不完整", 502)
            message = timestamp.encode() + b"\n" + nonce.encode() + b"\n" + body + b"\n"
            key = self.verification_key(serial)
            key.verify(base64.b64decode(signature, validate=True), message, padding.PKCS1v15(), hashes.SHA256())
        except (InvalidSignature, ValueError, TypeError):
            fail("SIGNATURE_INVALID", "支付消息签名验证失败", 502)

    def request(self, method, path, payload=None):
        body = compact(payload).encode() if payload is not None else b""
        timestamp = str(int(time.time()))
        nonce = secrets.token_hex(16)
        signature = self.sign(f"{method}\n{path}\n{timestamp}\n{nonce}\n{body.decode()}\n")
        authorization = f'WECHATPAY2-SHA256-RSA2048 mchid="{self.mch_id}",nonce_str="{nonce}",timestamp="{timestamp}",serial_no="{self.serial}",signature="{signature}"'
        headers = {"Authorization": authorization, "Accept": "application/json", "Content-Type": "application/json", "User-Agent": "ZhangjiajieMall/1.0"}
        if os.environ.get("WECHATPAY_PLATFORM_PUBLIC_KEY_FILE") and os.environ.get("WECHATPAY_PLATFORM_KEY_ID"):
            headers["Wechatpay-Serial"] = os.environ["WECHATPAY_PLATFORM_KEY_ID"]
        try:
            with HTTP_CLIENT(timeout=15, follow_redirects=False) as client:
                response = client.request(method, WECHAT_API + path, content=body or None,
                                          headers=headers)
            self.verify(response.headers, response.content)
            data = response.json() if response.content else {}
            require(response.is_success, "PAYMENT_PROVIDER", "支付服务暂未完成请求，请查询订单或稍后重试", 502)
            return data
        except httpx.HTTPError:
            fail("PAYMENT_NETWORK", "支付服务连接失败，订单状态尚未改变", 502)
        except json.JSONDecodeError:
            fail("PAYMENT_PROVIDER", "支付服务返回了无法验证的数据", 502)

    def decrypt(self, resource):
        require(resource.get("algorithm") == "AEAD_AES_256_GCM", "RESOURCE_ALGORITHM", "不支持的支付通知加密算法", 400)
        try:
            plain = AESGCM(self.api_key).decrypt(resource["nonce"].encode(), base64.b64decode(resource["ciphertext"], validate=True), resource.get("associated_data", "").encode())
            return json.loads(plain)
        except (KeyError, ValueError, TypeError, InvalidTag):
            fail("RESOURCE_INVALID", "支付通知解密失败", 400)

    def create(self, order, attempt, mode, client_ip, openid=None):
        require(mode in ("native", "h5", "jsapi"), "PAYMENT_MODE", "不支持的支付方式")
        payload = {"mchid": self.mch_id, "appid": self.app_id, "description": "澧沄臻品商城订单 " + order["number"],
                   "out_trade_no": attempt["external_no"], "notify_url": self.public_base + "/mall-api/payments/wechat/notify",
                   "amount": {"total": order["total_cents"], "currency": "CNY"}}
        with db.transaction() as conn:
            from .profitsharing import prepare_payment
            if prepare_payment(conn, order):
                payload["settle_info"] = {"profit_sharing": True}
        if order.get("expires_at"):
            payload["time_expire"] = datetime.fromtimestamp(order["expires_at"], timezone.utc).isoformat()
        if mode == "jsapi":
            require(openid, "WECHAT_BINDING", "请先关联当前微信身份", 409)
            payload["payer"] = {"openid": openid}
        if mode == "h5":
            payload["scene_info"] = {"payer_client_ip": client_ip, "h5_info": {"type": "Wap"}}
        data = self.request("POST", "/v3/pay/transactions/" + mode, payload)
        result = {"provider": "wechatpay", "mode": mode, "order_id": order["id"], "status": "pending_payment"}
        if mode == "native":
            result["code_url"] = data["code_url"]
            try:
                import qrcode
                buffer = io.BytesIO()
                qrcode.make(data["code_url"]).save(buffer, format="PNG")
                result["qr_data_url"] = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
            except ImportError:
                fail("PAYMENT_CONFIGURATION", "服务器缺少支付二维码组件", 503)
        elif mode == "h5":
            result["h5_url"] = data["h5_url"]
            result["redirect_url"] = data["h5_url"]
        else:
            timestamp = str(db.now())
            nonce = secrets.token_hex(16)
            package = "prepay_id=" + data["prepay_id"]
            result["payment_params"] = {"appId": self.app_id, "timeStamp": timestamp, "nonceStr": nonce,
                                        "package": package, "signType": "RSA", "paySign": self.sign(f"{self.app_id}\n{timestamp}\n{nonce}\n{package}\n")}
        return result

    def query(self, external_no):
        return self.request("GET", "/v3/pay/transactions/out-trade-no/" + quote(external_no) + "?" + urlencode({"mchid": self.mch_id}))

    def refund(self, refund, attempt):
        order = refund["order"]
        require(order["payment_provider"] == "wechat", "REFUND_PROVIDER", "该订单不属于微信支付，不能使用此退款通道", 409)
        return self.request("POST", "/v3/refund/domestic/refunds", {
            "transaction_id": order["paid_reference"], "out_refund_no": attempt["external_no"],
            "reason": str(refund.get("reason", "订单退款"))[:80], "notify_url": self.public_base + "/mall-api/refunds/wechat/notify",
            "amount": {"refund": refund["amount_cents"], "total": order["paid_cents"], "currency": "CNY"}})


class PaymentInput(BaseModel):
    mode: str = "native"
    wx_code: str | None = Field(default=None, max_length=512)


class WechatLinkInput(BaseModel):
    code: str = Field(min_length=1, max_length=512)


@router.post("/auth/wechat/link")
def bind_wechat(body: WechatLinkInput, user=Depends(auth.current_user)):
    link_wechat(user["id"], body.code)
    return {"data": {"linked": True}}


def code2session(code):
    """Exchange a wx.login code for (appid, openid). The session_key is never stored."""
    appid = os.environ.get("WECHATPAY_APP_ID")
    secret = os.environ.get("WECHAT_MINIAPP_SECRET")
    require(appid and secret, "WECHAT_NOT_CONFIGURED", "小程序身份服务尚未配置", 503)
    require(isinstance(code, str) and 1 <= len(code) <= 512, "WECHAT_CODE", "微信登录凭证无效", 400)
    try:
        with HTTP_CLIENT(timeout=10, follow_redirects=False) as client:
            response = client.get("https://api.weixin.qq.com/sns/jscode2session", params={"appid": appid, "secret": secret, "js_code": code, "grant_type": "authorization_code"})
            response.raise_for_status()
            value = response.json()
        require(isinstance(value, dict) and value.get("openid") and not value.get("errcode"), "WECHAT_CODE", "微信身份校验未通过，请重新授权", 400)
    except (httpx.HTTPError, ValueError):
        fail("WECHAT_NETWORK", "暂时无法完成微信身份验证", 502)
    return appid, value["openid"]


def link_wechat(user_id, code):
    appid, openid = code2session(code)
    value = {"openid": openid}
    with db.transaction() as conn:
        _schema(conn)
        existing = conn.execute("SELECT user_id FROM integration_bindings WHERE app_id=? AND openid=?", (appid, value["openid"])).fetchone()
        require(not existing or existing["user_id"] == user_id, "WECHAT_BOUND", "此微信身份已绑定其他账号", 409)
        db.upsert(conn, "integration_bindings", ("user_id", "app_id", "openid", "created_at"),
                  (user_id, appid, value["openid"], db.now()), ("user_id", "app_id"), ("openid", "created_at"))
    return value["openid"]


@router.post("/orders/{order_id}/payment")
def create_payment(order_id: str, request: Request, body: PaymentInput = PaymentInput(), user=Depends(auth.current_user)):
    with db.reading() as conn:
        order = commerce.get_order(conn, order_id)
        commerce.order_access(user, order, owner_only=True)
        require(order["status"] == "pending_payment" and order["total_cents"] > 0, "ORDER_STATE", "订单当前无需付款", 409)
        require(order.get("expires_at", db.now()+1) > db.now(), "ORDER_EXPIRED", "订单已过付款期限，请重新下单", 409)
        require(db.settings(conn).get("rules_confirmed"), "RULES_UNCONFIRMED", "平台尚未确认分账与赔付规则，暂不能启用真实支付", 503)
    provider = WechatPay()
    attempt = ensure_attempt("payment", order_id)
    openid = None
    if body.wx_code:
        try:
            openid = link_wechat(user["id"], body.wx_code)
        except Exception as exc:
            # D35: a WeChat identity bound to another platform account must not
            # silently re-bind; surface an actionable message instead.
            detail = getattr(exc, "detail", {})
            code = detail.get("code") if isinstance(detail, dict) else None
            if code == "WECHAT_BOUND":
                fail("WECHAT_BOUND",
                     "当前微信已绑定其他平台账号，无法用于本账号付款。请改用已绑定本账号的微信，或先在原账号解绑后再试。",
                     409)
            raise
    if body.mode == "jsapi" and not openid:
        with db.reading() as conn:
            row = conn.execute("SELECT openid FROM integration_bindings WHERE user_id=? AND app_id=?", (user["id"], provider.app_id)).fetchone()
            openid = row["openid"] if row else None
    try:
        result = provider.create(order, attempt, body.mode, request.client.host if request.client else "127.0.0.1", openid)
    except Exception:
        # A timeout can happen after the provider commits the prepay request.
        # Keep reconciliation open until the provider confirms the state.
        with db.transaction() as conn:
            conn.execute("UPDATE integration_attempts SET response=?,updated_at=? WHERE kind='payment' AND entity_id=?",
                         (compact({"provider_state": "PREPAY_UNCERTAIN"}), db.now(), order_id))
        raise
    # Do not store JSAPI paySign or the user's temporary authorization code.
    with db.transaction() as conn:
        conn.execute("UPDATE integration_attempts SET response=?,updated_at=? WHERE kind='payment' AND entity_id=?",
                     (compact({k:v for k,v in result.items() if k not in ("payment_params", "qr_data_url")}), db.now(), order_id))
        db.audit(conn, user, "payment.created", "order", order_id, {"mode": body.mode})
    return {"data": result}


def accept_transaction(conn, transaction):
    require(transaction.get("mchid") == os.environ.get("WECHATPAY_MCH_ID") and transaction.get("appid") == os.environ.get("WECHATPAY_APP_ID"), "PAYMENT_SUBJECT", "支付商户或应用不匹配", 400)
    row = conn.execute("SELECT entity_id FROM integration_attempts WHERE kind='payment' AND external_no=?", (transaction.get("out_trade_no"),)).fetchone()
    require(row, "PAYMENT_ORDER", "支付商户订单号未登记", 400)
    amount = transaction.get("amount", {})
    require(amount.get("currency") == "CNY" and type(amount.get("total")) is int, "PAYMENT_CURRENCY", "支付币种或金额格式不匹配", 400)
    require(transaction.get("trade_state") == "SUCCESS", "PAYMENT_STATE", "支付尚未成功", 409)
    require(transaction.get("transaction_id"), "PAYMENT_REFERENCE", "支付流水号缺失", 400)
    return commerce.mark_paid(conn, row["entity_id"], transaction["transaction_id"], provider="wechat", amount_cents=amount["total"])


@router.post("/orders/{order_id}/payment/refresh")
def refresh_payment(order_id: str, user=Depends(auth.current_user)):
    with db.reading() as conn:
        order = commerce.get_order(conn, order_id)
        commerce.order_access(user, order, owner_only=True)
        if order.get("paid_at"):
            return {"data": order}
    attempt = ensure_attempt("payment", order_id)
    transaction = WechatPay().query(attempt["external_no"])
    require(transaction.get("out_trade_no") == attempt["external_no"] and transaction.get("mchid") == os.environ.get("WECHATPAY_MCH_ID") and transaction.get("appid") == os.environ.get("WECHATPAY_APP_ID"), "PAYMENT_QUERY_MISMATCH", "支付查询响应主体或订单不一致", 502)
    if transaction.get("trade_state") != "SUCCESS":
        return {"data": {**order, "provider_state": transaction.get("trade_state")}}
    with db.transaction() as conn:
        return {"data": accept_transaction(conn, transaction)}


async def _read_event(request):
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        require(len(body) <= 65536, "WEBHOOK_SIZE", "支付通知过大", 413)
    return bytes(body)


def verified_event(request, body):
    # D02: signature verification + AES-GCM decryption are CPU work; run them
    # off the event loop via the sync handler path (run_in_threadpool).
    provider = WechatPay()
    provider.verify(request.headers, body)
    try:
        event = json.loads(body)
        require(isinstance(event, dict), "WEBHOOK_FORMAT", "支付通知结构无效")
        require(isinstance(event.get("id"), str) and 1 <= len(event["id"]) <= 128, "WEBHOOK_ID", "通知标识无效")
        require(isinstance(event.get("resource"), dict), "WEBHOOK_FORMAT", "支付通知资源无效")
        resource = provider.decrypt(event["resource"])
        require(isinstance(resource, dict), "WEBHOOK_FORMAT", "支付通知资源无效")
    except (ValueError, KeyError, TypeError):
        fail("WEBHOOK_FORMAT", "支付通知结构无效", 400)
    return event, resource, hashlib.sha256(body).hexdigest()


def duplicate_event(conn, event, digest):
    _schema(conn)
    prior = conn.execute("SELECT * FROM integration_events WHERE event_id=?", (event["id"],)).fetchone()
    if prior:
        require(prior["body_hash"] == digest, "WEBHOOK_CONFLICT", "同一通知标识的数据不一致", 409)
        return True
    return False


@router.post("/payments/wechat/notify")
async def payment_notify(request: Request):
    body = await _read_event(request)
    event, transaction, digest = await run_in_threadpool(verified_event, request, body)
    require(event.get("event_type") == "TRANSACTION.SUCCESS", "WEBHOOK_TYPE", "支付事件类型不匹配", 400)
    await run_in_threadpool(_apply_payment_event, event, transaction, digest)
    return {"code": "SUCCESS", "message": "成功"}


def _apply_payment_event(event, transaction, digest):
    with db.transaction() as conn:
        if not duplicate_event(conn, event, digest):
            order = accept_transaction(conn, transaction)
            conn.execute("INSERT INTO integration_events VALUES(?,?,?,?,?,?)", (event["id"], "payment", digest, order["id"], "processed", db.now()))


@router.post("/refunds/wechat/notify")
async def refund_notify(request: Request):
    body = await _read_event(request)
    event, resource, digest = await run_in_threadpool(verified_event, request, body)
    require(event.get("event_type") == "REFUND.SUCCESS" and resource.get("refund_status") == "SUCCESS", "WEBHOOK_TYPE", "退款尚未成功", 400)
    require(resource.get("mchid") == os.environ.get("WECHATPAY_MCH_ID"), "PAYMENT_SUBJECT", "退款商户不匹配", 400)
    await run_in_threadpool(_apply_refund_event, event, resource, digest)
    return {"code": "SUCCESS", "message": "成功"}


def _apply_refund_event(event, resource, digest):
    with db.transaction() as conn:
        if not duplicate_event(conn, event, digest):
            attempt = conn.execute("SELECT * FROM integration_attempts WHERE kind='refund' AND external_no=?", (resource.get("out_refund_no"),)).fetchone()
            require(attempt, "REFUND_ORDER", "退款单未登记", 400)
            refund = commerce.approved_refund(conn, attempt["entity_id"], lock=True)
            amount = resource.get("amount", {})
            require(type(amount.get("refund")) is int and type(amount.get("total")) is int and amount.get("currency") == "CNY" and amount.get("refund") == refund["amount_cents"] and amount.get("total") == refund["order"]["paid_cents"], "REFUND_AMOUNT", "退款金额与原实付不一致", 400)
            require(resource.get("transaction_id") == refund["order"]["paid_reference"], "REFUND_REFERENCE", "退款原支付流水不一致", 400)
            require(isinstance(resource.get("refund_id"), str) and resource["refund_id"], "REFUND_REFERENCE", "退款流水号缺失", 400)
            commerce.mark_refunded(conn, refund["id"], resource["refund_id"])
            conn.execute("UPDATE outbox SET status='completed' WHERE operation='refund' AND entity_id=?", (refund["id"],))
            conn.execute("INSERT INTO integration_events VALUES(?,?,?,?,?,?)", (event["id"], "refund", digest, refund["id"], "processed", db.now()))


# Kuaidi100 returnCode -> operator-facing reason (R2-003). Configuration
# problems are logged for the operator; customers get a neutral message.
KUAIDI_ERRORS = {
    "400": "承运商编码或单号格式不被物流服务接受，请核对承运商及单号",
    "500": "物流服务暂未查到该单号轨迹（单号较新或有误），请稍后再查",
    "503": "物流查询服务配置异常，请联系平台处理",
    "601": "物流查询服务额度已用完，请联系平台处理",
}


def query_tracking(order):
    require(order.get("tracking_no") and order.get("carrier_code"), "TRACKING_PENDING", "商家尚未录入快递单号", 409)
    require(os.environ.get("KUAIDI100_KEY") and os.environ.get("KUAIDI100_CUSTOMER"), "LOGISTICS_NOT_CONFIGURED", "实时物流查询服务尚未配置；目前仅能查看履约记录", 503)
    parameter = {"com": order["carrier_code"], "num": order["tracking_no"], "resultv2": "4"}
    phone = order.get("address", {}).get("phone", "")
    if phone:
        parameter["phone"] = phone[-4:]
    raw = compact(parameter)
    customer = os.environ["KUAIDI100_CUSTOMER"]
    signature = hashlib.md5((raw + os.environ["KUAIDI100_KEY"] + customer).encode()).hexdigest().upper()
    try:
        with HTTP_CLIENT(timeout=10, follow_redirects=False) as client:
            response = client.post(KUAIDI_API, data={"customer": customer, "sign": signature, "param": raw})
            response.raise_for_status()
            data = response.json()
        if str(data.get("status")) != "200":
            code = str(data.get("returnCode") or data.get("status") or "")
            # Never log key/customer; returnCode and provider message identify the cause
            # (503 signature mismatch, 601 no remaining quota, 500 no trace yet).
            log.warning("kuaidi100 query failed: returnCode=%s message=%s carrier=%s", code, str(data.get("message", ""))[:120], order["carrier_code"])
            fail("LOGISTICS_PROVIDER", KUAIDI_ERRORS.get(code, "物流服务暂未返回轨迹，请核对承运商及单号"), 502)
        return {"source": "kuaidi100", "simulated": False, "tracking_no": order["tracking_no"], "carrier_code": order["carrier_code"], "state": data.get("state"), "events": data.get("data", []), "queried_at": db.now()}
    except (httpx.HTTPError, ValueError):
        fail("LOGISTICS_NETWORK", "物流查询暂不可用，未生成模拟轨迹", 502)


@router.get("/orders/{order_id}/tracking")
def tracking(order_id: str, user=Depends(auth.current_user)):
    with db.reading() as conn:
        order = commerce.get_order(conn, order_id)
        commerce.order_access(user, order)
    if order.get("carrier_code") == "community" or order["kind"] in ("water", "gift"):
        return {"data": {"source": "community_delivery", "events": order["logistics_events"], "status": order["status"], "rider_id": order.get("rider_id")}}
    if os.environ.get("MALL_LOGISTICS_PROVIDER", "kuaidi100") == "mock":
        require(auth.development(), "MOCK_DISABLED", "生产环境禁止模拟物流", 403)
        return {"data": {"source": "sandbox/mock", "simulated": True, "message": "开发环境模拟物流：仅展示本订单系统履约事件，不代表承运商揽收或签收。", "tracking_no": order.get("tracking_no"), "carrier_code": order.get("carrier_code"), "status": order["status"], "events": order["logistics_events"], "queried_at": db.now()}}
    require(os.environ.get("MALL_LOGISTICS_PROVIDER", "kuaidi100") == "kuaidi100", "LOGISTICS_NOT_CONFIGURED", "物流渠道未配置", 503)
    return {"data": cached_tracking(order)}


def tracking_cache_seconds():
    raw = os.environ.get("MALL_TRACKING_CACHE_SECONDS", "0").strip()
    return int(raw) if raw.isdigit() and int(raw) <= 86400 else 0


def cached_tracking(order):
    """Optional short cache of successful real queries (R2-003).

    Each Kuaidi100 query is billed; order pages fetch tracking on every view.
    Disabled by default (0). Only successful provider answers are cached, keyed
    by carrier + tracking number, so a corrected number is queried afresh.
    """
    ttl = tracking_cache_seconds()
    if not ttl:
        return query_tracking(order)
    with db.transaction() as conn:
        _schema(conn)
        row = conn.execute("SELECT response,fetched_at FROM tracking_cache WHERE order_id=? AND carrier_code=? AND tracking_no=?",
                           (order["id"], order["carrier_code"], order["tracking_no"])).fetchone()
    if row and row["fetched_at"] > db.now() - ttl:
        return {**json.loads(row["response"]), "cached": True}
    result = query_tracking(order)
    with db.transaction() as conn:
        db.upsert(conn, "tracking_cache", ("order_id", "carrier_code", "tracking_no", "response", "fetched_at"),
                  (order["id"], order["carrier_code"], order["tracking_no"], compact(result), db.now()),
                  ("order_id",), ("carrier_code", "tracking_no", "response", "fetched_at"))
    return result


def process_outbox(limit=20):
    completed, pending, errors = [], [], []
    with db.transaction() as conn:
        _schema(conn)
        jobs = db.rows(conn, "SELECT o.* FROM outbox o LEFT JOIN integration_jobs j ON j.outbox_id=o.id WHERE o.operation='refund' AND o.status IN ('pending','processing') AND COALESCE(j.lease_until,0)<=? ORDER BY COALESCE(j.updated_at,0),o.created_at,o.id LIMIT ?", (db.now(), max(1, min(limit, 100))))
    for job in jobs:
        if job["operation"] != "refund":
            pending.append({"id": job["id"], "operation": job["operation"], "reason": "需配置并核验该资金业务的真实出款通道"})
            continue
        with db.transaction() as conn:
            outbox = conn.execute("SELECT status FROM outbox WHERE id=?", (job["id"],)).fetchone()
            if not outbox or outbox["status"] not in ("pending", "processing"):
                continue
            lease = conn.execute("SELECT * FROM integration_jobs WHERE outbox_id=?", (job["id"],)).fetchone()
            if lease and lease["lease_until"] > db.now():
                continue
            refund = commerce.approved_refund(conn, job["entity_id"], lock=True)
            if refund["status"] == "refunded":
                conn.execute("UPDATE outbox SET status='completed' WHERE id=?", (job["id"],))
                completed.append(job["id"])
                continue
            generation = lease["attempts"] + 1 if lease else 1
            db.upsert(conn, "integration_jobs", ("outbox_id", "lease_until", "attempts", "last_error", "updated_at"),
                      (job["id"], db.now() + 60, generation, "", db.now()), ("outbox_id",),
                      ("lease_until", "attempts", "updated_at"))
            conn.execute("UPDATE outbox SET status='processing' WHERE id=?", (job["id"],))
        try:
            with db.transaction() as conn:
                from .profitsharing import refund_guard
                refund_guard(conn, refund["order"]["id"])
            attempt = ensure_attempt("refund", refund["id"])
            if refund["order"]["payment_provider"] == "alipay":
                # Alipay refunds are synchronous: success is final, no callback follows.
                from .payments import alipay_refund
                reference = alipay_refund(refund, attempt)
                with db.transaction() as conn:
                    active = conn.execute("SELECT attempts FROM integration_jobs WHERE outbox_id=?", (job["id"],)).fetchone()
                    if not active or active["attempts"] != generation:
                        continue
                    conn.execute("UPDATE integration_attempts SET provider_reference=?,response=?,updated_at=? WHERE kind='refund' AND entity_id=?", (reference, compact({"status": "SUCCESS", "provider": "alipay"}), db.now(), refund["id"]))
                    if commerce.approved_refund(conn, refund["id"])["status"] != "refunded":
                        commerce.mark_refunded(conn, refund["id"], reference)
                    conn.execute("UPDATE outbox SET status='completed' WHERE id=?", (job["id"],))
                    conn.execute("UPDATE integration_jobs SET lease_until=0,last_error='',updated_at=? WHERE outbox_id=?", (db.now(), job["id"]))
                    completed.append(job["id"])
                continue
            result = WechatPay().refund(refund, attempt)
            require(result.get("out_refund_no") == attempt["external_no"] and result.get("transaction_id") == refund["order"]["paid_reference"], "REFUND_REFERENCE", "退款响应与原支付或退款单不一致", 502)
            amounts = result.get("amount", {})
            require(type(amounts.get("refund")) is int and type(amounts.get("total")) is int and amounts.get("refund") == refund["amount_cents"] and amounts.get("total") == refund["order"]["paid_cents"] and amounts.get("currency") == "CNY", "REFUND_AMOUNT", "退款响应金额不一致", 502)
            require(isinstance(result.get("refund_id"), str) and result["refund_id"], "REFUND_REFERENCE", "退款响应缺少流水号", 502)
            with db.transaction() as conn:
                active = conn.execute("SELECT attempts FROM integration_jobs WHERE outbox_id=?", (job["id"],)).fetchone()
                if not active or active["attempts"] != generation:
                    continue
                conn.execute("UPDATE integration_attempts SET provider_reference=?,response=?,updated_at=? WHERE kind='refund' AND entity_id=?", (result.get("refund_id"), compact({"status": result.get("status")}), db.now(), refund["id"]))
                if commerce.approved_refund(conn, refund["id"])["status"] == "refunded":
                    conn.execute("UPDATE outbox SET status='completed' WHERE id=?", (job["id"],))
                    completed.append(job["id"])
                elif result.get("status") == "SUCCESS":
                    commerce.mark_refunded(conn, refund["id"], result["refund_id"])
                    conn.execute("UPDATE outbox SET status='completed' WHERE id=?", (job["id"],))
                    completed.append(job["id"])
                else:
                    conn.execute("UPDATE refunds SET status='processing' WHERE id=?", (refund["id"],))
                    pending.append({"id": job["id"], "reason": "等待支付服务商退款成功回调"})
                conn.execute("UPDATE integration_jobs SET lease_until=0,last_error='',updated_at=? WHERE outbox_id=?", (db.now(), job["id"]))
        except Exception as exc:
            code = getattr(exc, "detail", {}).get("code", "PROVIDER_FAILURE") if isinstance(getattr(exc, "detail", {}), dict) else "PROVIDER_FAILURE"
            with db.transaction() as conn:
                active = conn.execute("SELECT attempts FROM integration_jobs WHERE outbox_id=?", (job["id"],)).fetchone()
                if not active or active["attempts"] != generation:
                    continue
                changed = conn.execute("UPDATE outbox SET status='pending' WHERE id=? AND status='processing'", (job["id"],)).rowcount
                if not changed:
                    continue
                conn.execute("UPDATE integration_jobs SET lease_until=0,last_error=?,updated_at=? WHERE outbox_id=?", (code, db.now(), job["id"]))
            errors.append({"id": job["id"], "code": code, "reason": "外部服务未完成处理，已保留待重试状态"})
    return {"completed": completed, "pending": pending, "errors": errors}


def reconcile_payments(limit=20):
    """Recover missed callbacks by querying signed provider records, then expire holds."""
    recovered, errors = [], []
    with db.transaction() as conn:
        _schema(conn)
        provider_state = "json_extract(a.response,'$.provider_state')"
        if db.is_mysql(conn):
            provider_state = "JSON_UNQUOTE(" + provider_state + ")"
        attempts = db.rows(conn, "SELECT a.* FROM integration_attempts a JOIN orders o ON o.id=a.entity_id "
                           "WHERE a.kind='payment' AND o.paid_at IS NULL AND o.status IN ('pending_payment','cancelled') "
                           f"AND COALESCE({provider_state},'') NOT IN ('CLOSED','REVOKED') "
                           "ORDER BY a.updated_at,a.entity_id LIMIT ?", (max(1, min(limit, 100)),))
    if configured():
        provider = WechatPay()
        for attempt in attempts:
            try:
                transaction = provider.query(attempt["external_no"])
                require(transaction.get("mchid") == provider.mch_id and transaction.get("appid") == provider.app_id and transaction.get("out_trade_no") == attempt["external_no"], "PAYMENT_QUERY_MISMATCH", "对账响应主体或订单不一致", 502)
                with db.transaction() as conn:
                    if transaction.get("trade_state") == "SUCCESS":
                        recovered.append(accept_transaction(conn, transaction)["id"])
                    response = {**json.loads(attempt["response"]), "provider_state": transaction.get("trade_state")}
                    conn.execute("UPDATE integration_attempts SET updated_at=?,response=? WHERE kind='payment' AND entity_id=?", (db.now(), compact(response), attempt["entity_id"]))
            except Exception as exc:
                detail = getattr(exc, "detail", {})
                with db.transaction() as conn:
                    conn.execute("UPDATE integration_attempts SET updated_at=? WHERE kind='payment' AND entity_id=?", (db.now(), attempt["entity_id"]))
                errors.append({"order_id": attempt["entity_id"], "code": detail.get("code", "PROVIDER_FAILURE") if isinstance(detail, dict) else "PROVIDER_FAILURE"})
    with db.transaction() as conn:
        commerce.expire_pending(conn)
    return {"recovered": recovered, "errors": errors}


@router.post("/integrations/reconcile")
def reconcile(user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    return {"data": reconcile_payments()}


@router.post("/integrations/outbox/process")
def run_outbox(user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    return {"data": process_outbox()}


@router.get("/integrations/status")
def integration_status(user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    with db.transaction() as conn:
        _schema(conn)
        return {"data": {"capabilities": capabilities(db.settings(conn)),
                         "jobs": db.rows(conn, "SELECT o.id,o.operation,o.entity_id,o.status,o.created_at,j.attempts,j.last_error FROM outbox o LEFT JOIN integration_jobs j ON j.outbox_id=o.id ORDER BY o.created_at DESC LIMIT 100")}}
