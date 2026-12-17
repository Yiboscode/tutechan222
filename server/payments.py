"""Alipay and bank-card payments (2026-11-27). WeChat Pay stays in integrations.py.

Alipay
* gateway mode: MALL_ENABLE_ALIPAY=1 plus ALIPAY_APP_ID, ALIPAY_PRIVATE_KEY_FILE (app private key),
  ALIPAY_PUBLIC_KEY_FILE (Alipay public key). ALIPAY_GATEWAY defaults to Alipay's sandbox
  https://openapi-sandbox.dl.alipaydev.com/gateway.do. Orders are paid by scanning a
  alipay.trade.precreate QR code; the async notification and alipay.trade.query confirm payment;
  refunds use alipay.trade.refund. All requests are RSA2 signed, all responses verified.
* simulated mode (no Alipay app configured, simulation enabled): a local cashier; nothing is charged.

Bank card (simulated only)
* Binding: card number (Luhn-checked, never stored; only bank, last 4 digits and a provider token
  are kept), holder name and phone (stored masked), confirmed with a 6-digit code. The simulation
  shows the code on screen instead of sending an SMS.
* Paying: pick a bound card, confirm with a fresh code. Real bank-card payment needs a licensed
  payment institution (协议支付/快捷支付); see docs/支付宝与银行卡真实支付上线清单.md.
"""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qsl

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from . import auth, catalog, commerce, db, paymodes, promotion, validation as v
from .errors import fail, require

router = APIRouter()
result = catalog.result
HTTP_CLIENT = httpx.Client
CHINA = timezone(timedelta(hours=8))
CHALLENGE_TTL = 300
CHALLENGE_ATTEMPTS = 5
CHALLENGES_PER_10_MIN = 10
MAX_CARDS = 5
PENDING_CARD_TTL = 3600
TRADE_SUCCESS = ("TRADE_SUCCESS", "TRADE_FINISHED")
# First six digits of common debit cards; used only to label simulated cards.
BINS = {"622202": "中国工商银行", "622208": "中国工商银行", "621700": "中国建设银行", "622848": "中国农业银行",
        "621661": "中国银行", "622588": "招商银行", "622262": "交通银行", "621799": "中国邮政储蓄银行"}


# ---------------------------------------------------------------- helpers

def yuan(cents):
    return "%d.%02d" % (cents // 100, cents % 100)


def cents(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{1,12}(\.\d{1,2})?", value), "ALIPAY_AMOUNT", "支付宝金额格式无效", 502)
    whole, _, frac = value.partition(".")
    return int(whole) * 100 + int((frac + "00")[:2])


def luhn_ok(number):
    total = 0
    for index, char in enumerate(reversed(number)):
        digit = int(char)
        if index % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def mask_holder(name):
    return name[:1] + "*" * min(3, max(1, len(name) - 1))


def card_view(row):
    return {"id": row["id"], "bank_name": row["bank_name"], "card_type": row["card_type"], "last4": row["card_last4"],
            "holder": row["holder_masked"], "phone_masked": row["phone_masked"], "status": row["status"],
            "simulated": row["provider"] == "bankcard_sim", "created_at": row["created_at"]}


def payable_order(conn, user, order_id, *, lock=False):
    order = commerce.get_order(conn, order_id, lock=lock)
    commerce.order_access(user, order, owner_only=True)
    require(order["status"] == "pending_payment" and order["total_cents"] > 0, "ORDER_STATE", "订单当前无需付款", 409)
    require((order.get("expires_at") or 0) > db.now(), "ORDER_EXPIRED", "订单已过付款期限，请重新下单", 409)
    return order


def new_trade(conn, order, provider, out_trade_no, card_id=None):
    trade_id = db.uid("pt_")
    conn.execute("INSERT INTO payment_trades(id,order_id,provider,out_trade_no,amount_cents,status,card_id,response,created_at,updated_at) "
                 "VALUES(?,?,?,?,?,?,?,?,?,?)", (trade_id, order["id"], provider, out_trade_no, order["total_cents"], "created", card_id, "{}", db.now(), db.now()))
    return dict(conn.execute("SELECT * FROM payment_trades WHERE id=?", (trade_id,)).fetchone())


def trade_for(conn, order_id, out_trade_no, provider):
    row = conn.execute(db.for_update("SELECT * FROM payment_trades WHERE out_trade_no=? AND order_id=? AND provider=?", conn),
                       (out_trade_no, order_id, provider)).fetchone()
    require(row, "PAYMENT_TRADE", "支付单不存在，请重新发起付款", 404)
    return dict(row)


def mark_trade_paid(conn, trade, reference, response=None):
    conn.execute("UPDATE payment_trades SET status='paid',provider_reference=?,response=?,updated_at=? WHERE id=?",
                 (reference, json.dumps(response or {}, ensure_ascii=False), db.now(), trade["id"]))


# ---------------------------------------------------------------- verification codes (simulated SMS)

def new_challenge(conn, user, purpose, entity_id):
    recent = conn.execute("SELECT count(*) FROM payment_challenges WHERE user_id=? AND created_at>=?", (user["id"], db.now() - 600)).fetchone()[0]
    require(recent < CHALLENGES_PER_10_MIN, "RATE_LIMIT", "验证码请求过于频繁，请10分钟后再试", 429)
    challenge_id = db.uid("pc_")
    code = "%06d" % secrets.randbelow(1000000)
    digest = hashlib.sha256((challenge_id + ":" + code).encode()).hexdigest()
    conn.execute("INSERT INTO payment_challenges(id,purpose,user_id,entity_id,code_hash,attempts,expires_at,created_at) VALUES(?,?,?,?,?,0,?,?)",
                 (challenge_id, purpose, user["id"], entity_id, digest, db.now() + CHALLENGE_TTL, db.now()))
    return {"challenge_id": challenge_id, "expires_in": CHALLENGE_TTL, "sandbox_code": code,
            "sms_note": "模拟环境不发送短信，验证码直接显示在页面上"}


def check_challenge(user, purpose, entity_id, challenge_id, code):
    """Verify a code in its own transaction so failed attempts are counted even when the caller aborts."""
    require(isinstance(challenge_id, str) and isinstance(code, str), "VALIDATION", "请填写验证码")
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM payment_challenges WHERE id=? AND user_id=? AND purpose=? AND entity_id=?", conn),
                           (challenge_id, user["id"], purpose, entity_id)).fetchone()
        problem = None
        if not row or row["consumed_at"]:
            problem = ("CHALLENGE", "验证码已失效，请重新获取")
        elif row["expires_at"] <= db.now():
            problem = ("CHALLENGE_EXPIRED", "验证码已过期，请重新获取")
        elif row["attempts"] >= CHALLENGE_ATTEMPTS:
            problem = ("CHALLENGE_LOCKED", "验证码错误次数过多，请重新获取")
        else:
            expected = hashlib.sha256((challenge_id + ":" + code.strip()).encode()).hexdigest()
            if hmac.compare_digest(expected, row["code_hash"]):
                conn.execute("UPDATE payment_challenges SET consumed_at=? WHERE id=?", (db.now(), challenge_id))
            else:
                conn.execute("UPDATE payment_challenges SET attempts=attempts+1 WHERE id=?", (challenge_id,))
                problem = ("CHALLENGE_CODE", "验证码错误，还可尝试 %d 次" % (CHALLENGE_ATTEMPTS - row["attempts"] - 1))
    if problem:
        fail(problem[0], problem[1], 409)


# ---------------------------------------------------------------- methods

@router.get("/payments/methods")
def payment_methods(user=Depends(auth.current_user)):
    from .integrations import capabilities
    with db.reading() as conn:
        caps = capabilities(db.settings(conn))
    return result({"methods": caps["payment_methods"], "simulation": paymodes.simulation_enabled()})


# ---------------------------------------------------------------- Alipay gateway

def _pem(path, kind):
    text = Path(path).read_text(encoding="utf-8").strip()
    if "-----BEGIN" in text:
        return text.encode()
    body = "\n".join(text[i:i + 64] for i in range(0, len(text), 64))
    return ("-----BEGIN %s-----\n%s\n-----END %s-----\n" % (kind, body, kind)).encode()


def sign_content(params, exclude=("sign",)):
    return "&".join("%s=%s" % (k, params[k]) for k in sorted(params) if k not in exclude and params[k] not in (None, ""))


def extract_node(text, node):
    """Exact JSON text of one response node: Alipay signs these bytes, not a re-serialization."""
    key = text.find('"%s"' % node)
    require(key >= 0, "ALIPAY_RESPONSE", "支付宝响应缺少业务节点", 502)
    start = text.find("{", key)
    depth, in_string, escaped = 0, False, False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    fail("ALIPAY_RESPONSE", "支付宝响应格式无效", 502)


class AlipayGateway:
    def __init__(self):
        require(paymodes.alipay_configured(), "ALIPAY_NOT_CONFIGURED", "支付宝尚未配置", 503)
        self.app_id = os.environ["ALIPAY_APP_ID"].strip()
        self.gateway = paymodes.alipay_gateway()
        try:
            try:
                self.private_key = serialization.load_pem_private_key(_pem(os.environ["ALIPAY_PRIVATE_KEY_FILE"], "PRIVATE KEY"), password=None)
            except ValueError:
                self.private_key = serialization.load_pem_private_key(_pem(os.environ["ALIPAY_PRIVATE_KEY_FILE"], "RSA PRIVATE KEY"), password=None)
            self.public_key = serialization.load_pem_public_key(_pem(os.environ["ALIPAY_PUBLIC_KEY_FILE"], "PUBLIC KEY"))
        except (OSError, ValueError, TypeError):
            fail("ALIPAY_CONFIGURATION", "支付宝密钥无法加载，请检查服务端配置", 503)

    def sign(self, params):
        signature = self.private_key.sign(sign_content(params).encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
        return base64.b64encode(signature).decode()

    def verify(self, content, signature):
        try:
            self.public_key.verify(base64.b64decode(signature, validate=True), content.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
            return True
        except (InvalidSignature, ValueError, TypeError):
            return False

    def verify_notify(self, params):
        return params.get("sign_type") == "RSA2" and self.verify(sign_content(params, ("sign", "sign_type")), params.get("sign", ""))

    def call(self, method, biz, notify=False):
        params = {"app_id": self.app_id, "method": method, "format": "JSON", "charset": "utf-8", "sign_type": "RSA2",
                  "timestamp": datetime.now(CHINA).strftime("%Y-%m-%d %H:%M:%S"), "version": "1.0",
                  "biz_content": json.dumps(biz, ensure_ascii=False, separators=(",", ":"))}
        base = promotion.public_base()
        if notify and base:
            params["notify_url"] = base + "/mall-api/payments/alipay/notify"
        params["sign"] = self.sign(params)
        try:
            with HTTP_CLIENT(timeout=15, follow_redirects=False) as client:
                response = client.post(self.gateway, data=params, headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"})
                response.raise_for_status()
                text = response.text
        except httpx.HTTPError:
            fail("ALIPAY_NETWORK", "暂时无法连接支付宝，订单状态未改变", 502)
        node = method.replace(".", "_") + "_response"
        content = extract_node(text, node)
        try:
            signature = json.loads(text).get("sign", "")
            data = json.loads(content)
        except ValueError:
            fail("ALIPAY_RESPONSE", "支付宝响应无法解析", 502)
        require(signature and self.verify(content, signature), "ALIPAY_SIGNATURE", "支付宝响应验签失败", 502)
        return data

    def precreate(self, order, out_trade_no):
        minutes = max(1, (order["expires_at"] - db.now()) // 60)
        data = self.call("alipay.trade.precreate", {"out_trade_no": out_trade_no, "total_amount": yuan(order["total_cents"]),
                                                    "subject": "澧沄臻品商城订单 " + order["number"], "timeout_express": "%dm" % minutes}, notify=True)
        require(data.get("code") == "10000" and data.get("qr_code"), "ALIPAY_PRECREATE", "支付宝下单失败：" + str(data.get("sub_msg") or data.get("msg") or ""), 502)
        return data

    def query(self, out_trade_no):
        data = self.call("alipay.trade.query", {"out_trade_no": out_trade_no})
        if data.get("code") != "10000":
            return {"trade_status": "NOT_FOUND" if data.get("sub_code") == "ACQ.TRADE_NOT_EXIST" else "UNKNOWN"}
        return data

    def refund(self, out_trade_no, amount_cents, out_request_no, reason):
        return self.call("alipay.trade.refund", {"out_trade_no": out_trade_no, "refund_amount": yuan(amount_cents),
                                                 "out_request_no": out_request_no, "refund_reason": reason[:80]})


def alipay_out_trade_no(order_id):
    return "A" + hashlib.sha256(order_id.encode()).hexdigest()[:31]


def qr_data_url(text):
    try:
        import qrcode
    except ImportError:
        return None
    import io
    buffer = io.BytesIO()
    qrcode.make(text, box_size=8, border=2).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def accept_alipay(conn, trade, data):
    """Confirm an Alipay trade reported by a verified notification or query."""
    require(data.get("out_trade_no") == trade["out_trade_no"], "ALIPAY_TRADE", "支付宝订单号不一致", 400)
    require(data.get("trade_status") in TRADE_SUCCESS, "ALIPAY_STATE", "支付宝交易尚未成功", 409)
    require(cents(data.get("total_amount")) == trade["amount_cents"], "PAYMENT_AMOUNT", "支付宝支付金额不一致", 409)
    require(isinstance(data.get("trade_no"), str) and data["trade_no"], "ALIPAY_TRADE", "支付宝交易号缺失", 400)
    order = commerce.mark_paid(conn, trade["order_id"], data["trade_no"], provider="alipay", amount_cents=trade["amount_cents"])
    mark_trade_paid(conn, trade, data["trade_no"], {"trade_status": data.get("trade_status")})
    return order


@router.post("/orders/{order_id}/payment/alipay")
def alipay_create(order_id: str, user=Depends(auth.current_user)):
    mode = paymodes.alipay_mode()
    require(mode, "ALIPAY_DISABLED", "当前未开通支付宝支付", 503)
    with db.transaction() as conn:
        order = payable_order(conn, user, order_id, lock=True)
        if mode == "simulated":
            trade = new_trade(conn, order, "alipay_sim", "AS" + secrets.token_hex(15))
            return result({"method": "alipay", "mode": "simulated", "trade_no": trade["out_trade_no"], "amount_cents": order["total_cents"],
                           "title": "支付宝收银台（模拟）", "note": "模拟环境，确认后订单即为已付款，不会产生真实扣款"})
        require(db.settings(conn).get("rules_confirmed"), "RULES_UNCONFIRMED", "平台尚未确认分账与赔付规则，暂不能启用支付宝支付", 503)
        out_trade_no = alipay_out_trade_no(order_id)
        trade = conn.execute("SELECT * FROM payment_trades WHERE out_trade_no=?", (out_trade_no,)).fetchone()
        trade = dict(trade) if trade else new_trade(conn, order, "alipay", out_trade_no)
    data = AlipayGateway().precreate(order, trade["out_trade_no"])
    with db.transaction() as conn:
        conn.execute("UPDATE payment_trades SET response=?,updated_at=? WHERE id=?", (json.dumps({"qr_code": data["qr_code"]}), db.now(), trade["id"]))
    return result({"method": "alipay", "mode": "gateway", "sandbox": paymodes.alipay_sandbox_gateway(), "trade_no": trade["out_trade_no"],
                   "amount_cents": order["total_cents"], "qr_code": data["qr_code"], "qr_image": qr_data_url(data["qr_code"]),
                   "note": ("请用支付宝沙箱版 App 扫码付款（沙箱环境不产生真实扣款），付款后点「我已完成付款」" if paymodes.alipay_sandbox_gateway()
                            else "请用支付宝扫码付款，付款后点「我已完成付款」")})


@router.post("/orders/{order_id}/payment/alipay/confirm")
def alipay_confirm(order_id: str, body: dict, user=Depends(auth.current_user)):
    """Simulated cashier only: the customer confirms and the order is paid without real money."""
    v.allowed(body, {"trade_no"})
    trade_no = v.text(body, "trade_no", maximum=64)
    require(paymodes.alipay_mode() == "simulated", "ALIPAY_SIMULATION", "真实支付宝付款须由支付宝回调确认", 409)
    with db.transaction() as conn:
        payable_order(conn, user, order_id, lock=True)
        trade = trade_for(conn, order_id, trade_no, "alipay_sim")
        require(trade["status"] == "created", "PAYMENT_TRADE", "该支付单已处理", 409)
        order = commerce.mark_paid(conn, order_id, trade_no, provider="alipay_sim", amount_cents=trade["amount_cents"])
        mark_trade_paid(conn, trade, trade_no, {"simulated": True})
        db.audit(conn, user, "payment.simulated", "order", order_id, {"provider": "alipay_sim"})
        return result(order)


@router.post("/orders/{order_id}/payment/alipay/refresh")
def alipay_refresh(order_id: str, user=Depends(auth.current_user)):
    with db.reading() as conn:
        order = commerce.get_order(conn, order_id)
        commerce.order_access(user, order, owner_only=True)
        if order.get("paid_at") or not paymodes.alipay_configured():
            return result(order)
        trade = conn.execute("SELECT * FROM payment_trades WHERE order_id=? AND provider='alipay' ORDER BY created_at DESC LIMIT 1", (order_id,)).fetchone()
        require(trade, "PAYMENT_TRADE", "尚未发起支付宝付款", 404)
        trade = dict(trade)
    data = AlipayGateway().query(trade["out_trade_no"])
    if data.get("trade_status") not in TRADE_SUCCESS:
        return result({**order, "provider_state": data.get("trade_status")})
    with db.transaction() as conn:
        return result(accept_alipay(conn, trade_for(conn, order_id, trade["out_trade_no"], "alipay"), data))


@router.post("/payments/alipay/notify")
async def alipay_notify(request: Request):
    body = await request.body()
    require(len(body) <= 65536, "WEBHOOK_SIZE", "支付宝通知过大", 413)
    # RSA verification and the database write run off the event loop, like the WeChat notification.
    return await run_in_threadpool(handle_alipay_notify, body)


def handle_alipay_notify(body):
    try:
        params = dict(parse_qsl(body.decode("utf-8"), keep_blank_values=True, strict_parsing=False))
    except UnicodeDecodeError:
        return PlainTextResponse("failure", status_code=400)
    gateway = AlipayGateway()
    if not gateway.verify_notify(params) or params.get("app_id") != gateway.app_id:
        return PlainTextResponse("failure", status_code=400)
    seller = os.environ.get("ALIPAY_SELLER_ID", "").strip()
    if seller and params.get("seller_id") != seller:
        return PlainTextResponse("failure", status_code=400)
    if params.get("trade_status") not in TRADE_SUCCESS:
        return PlainTextResponse("success")
    with db.transaction() as conn:
        trade = conn.execute(db.for_update("SELECT * FROM payment_trades WHERE out_trade_no=? AND provider='alipay'", conn), (params.get("out_trade_no"),)).fetchone()
        if not trade:
            return PlainTextResponse("failure", status_code=400)
        trade = dict(trade)
        if trade["status"] == "paid":
            return PlainTextResponse("success")
        order = commerce.get_order(conn, trade["order_id"])
        if order.get("paid_at") and order["paid_reference"] != params.get("trade_no"):
            # Paid twice through different channels: keep the record for a manual refund.
            conn.execute("UPDATE payment_trades SET status='duplicate',provider_reference=?,updated_at=? WHERE id=?", (params.get("trade_no"), db.now(), trade["id"]))
            db.audit(conn, None, "payment.duplicate", "order", trade["order_id"], {"provider": "alipay", "trade_no": params.get("trade_no")})
            return PlainTextResponse("success")
        accept_alipay(conn, trade, params)
    return PlainTextResponse("success")


def alipay_refund(refund, attempt):
    """Called by integrations.process_outbox for orders paid through the Alipay gateway."""
    order = refund["order"]
    require(order["payment_provider"] == "alipay", "REFUND_PROVIDER", "该订单不属于支付宝支付", 409)
    with db.reading() as conn:
        trade = conn.execute("SELECT out_trade_no FROM payment_trades WHERE order_id=? AND provider='alipay' AND status='paid'", (order["id"],)).fetchone()
    require(trade, "PAYMENT_TRADE", "未找到原支付宝交易", 409)
    data = AlipayGateway().refund(trade["out_trade_no"], refund["amount_cents"], attempt["external_no"], str(refund.get("reason") or "订单退款"))
    require(data.get("code") == "10000", "ALIPAY_REFUND", "支付宝退款未成功：" + str(data.get("sub_msg") or data.get("msg") or ""), 502)
    require(data.get("out_trade_no") == trade["out_trade_no"], "ALIPAY_REFUND", "支付宝退款响应订单号不一致", 502)
    return str(data.get("trade_no", "")) + ":" + attempt["external_no"]


# ---------------------------------------------------------------- bank cards (simulated)

def _card_mode():
    require(paymodes.bankcard_mode(), "BANKCARD_DISABLED", "当前未开通银行卡支付", 503)


@router.get("/payment/bank-cards")
def list_cards(user=Depends(auth.current_user)):
    _card_mode()
    with db.transaction() as conn:
        conn.execute("DELETE FROM bank_cards WHERE user_id=? AND status='pending' AND created_at<?", (user["id"], db.now() - PENDING_CARD_TTL))
        rows = conn.execute("SELECT * FROM bank_cards WHERE user_id=? AND status='active' ORDER BY created_at DESC", (user["id"],)).fetchall()
    return result({"items": [card_view(r) for r in rows], "max_cards": MAX_CARDS, "simulated": True})


@router.post("/payment/bank-cards")
def bind_card(body: dict, user=Depends(auth.current_user)):
    _card_mode()
    v.allowed(body, {"card_number", "holder_name", "phone"})
    number = re.sub(r"\s+", "", v.text(body, "card_number", minimum=12, maximum=30))
    require(re.fullmatch(r"\d{16,19}", number) and luhn_ok(number), "CARD_NUMBER", "银行卡号无效，请核对后重新输入")
    holder = v.text(body, "holder_name", maximum=50)
    phone = v.phone(body)
    with db.transaction() as conn:
        count = conn.execute("SELECT count(*) FROM bank_cards WHERE user_id=? AND status='active'", (user["id"],)).fetchone()[0]
        require(count < MAX_CARDS, "CARD_LIMIT", "最多绑定 %d 张银行卡" % MAX_CARDS, 409)
        bank = BINS.get(number[:6], "银行卡")
        require(not conn.execute("SELECT 1 FROM bank_cards WHERE user_id=? AND status='active' AND bank_name=? AND card_last4=?",
                                 (user["id"], bank, number[-4:])).fetchone(), "CARD_EXISTS", "这张卡已经绑定", 409)
        card_id = db.uid("bc_")
        conn.execute("INSERT INTO bank_cards(id,user_id,bank_name,card_type,card_last4,holder_masked,phone_masked,provider,provider_token,status,created_at) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (card_id, user["id"], bank, "储蓄卡", number[-4:], mask_holder(holder),
                                                        promotion.mask_phone(phone), "bankcard_sim", "SIM_" + secrets.token_hex(16), "pending", db.now()))
        challenge = new_challenge(conn, user, "card_bind", card_id)
        card = card_view(conn.execute("SELECT * FROM bank_cards WHERE id=?", (card_id,)).fetchone())
        db.audit(conn, user, "bankcard.bind_requested", "bank_card", card_id, {"bank": bank, "last4": number[-4:], "simulated": True})
    return result({"card": card, **challenge})


@router.post("/payment/bank-cards/{card_id}/verify")
def verify_card(card_id: str, body: dict, user=Depends(auth.current_user)):
    _card_mode()
    v.allowed(body, {"challenge_id", "code"})
    check_challenge(user, "card_bind", card_id, body.get("challenge_id"), body.get("code"))
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM bank_cards WHERE id=? AND user_id=?", conn), (card_id, user["id"])).fetchone()
        require(row and row["status"] in ("pending", "active"), "NOT_FOUND", "银行卡不存在", 404)
        conn.execute("UPDATE bank_cards SET status='active',verified_at=? WHERE id=?", (db.now(), card_id))
        db.audit(conn, user, "bankcard.bound", "bank_card", card_id, {"simulated": True})
        return result(card_view(conn.execute("SELECT * FROM bank_cards WHERE id=?", (card_id,)).fetchone()))


@router.delete("/payment/bank-cards/{card_id}")
def remove_card(card_id: str, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM bank_cards WHERE id=? AND user_id=?", conn), (card_id, user["id"])).fetchone()
        require(row and row["status"] != "removed", "NOT_FOUND", "银行卡不存在", 404)
        conn.execute("UPDATE bank_cards SET status='removed',removed_at=? WHERE id=?", (db.now(), card_id))
        db.audit(conn, user, "bankcard.removed", "bank_card", card_id)
    return result({"removed": True})


@router.post("/orders/{order_id}/payment/bankcard")
def bankcard_create(order_id: str, body: dict, user=Depends(auth.current_user)):
    _card_mode()
    v.allowed(body, {"card_id"})
    card_id = v.text(body, "card_id", maximum=96)
    with db.transaction() as conn:
        order = payable_order(conn, user, order_id, lock=True)
        card = conn.execute("SELECT * FROM bank_cards WHERE id=? AND user_id=? AND status='active'", (card_id, user["id"])).fetchone()
        require(card, "CARD", "请选择已绑定的银行卡", 409)
        trade = new_trade(conn, order, "bankcard_sim", "BS" + secrets.token_hex(15), card_id)
        challenge = new_challenge(conn, user, "card_pay", trade["id"])
    return result({"method": "bankcard", "mode": "simulated", "trade_no": trade["out_trade_no"], "amount_cents": order["total_cents"],
                   "card": card_view(card), **challenge})


@router.post("/orders/{order_id}/payment/bankcard/confirm")
def bankcard_confirm(order_id: str, body: dict, user=Depends(auth.current_user)):
    _card_mode()
    v.allowed(body, {"trade_no", "challenge_id", "code"})
    trade_no = v.text(body, "trade_no", maximum=64)
    with db.reading() as conn:
        trade = conn.execute("SELECT * FROM payment_trades WHERE out_trade_no=? AND order_id=? AND provider='bankcard_sim'", (trade_no, order_id)).fetchone()
        require(trade, "PAYMENT_TRADE", "支付单不存在，请重新发起付款", 404)
        trade_id = trade["id"]
    check_challenge(user, "card_pay", trade_id, body.get("challenge_id"), body.get("code"))
    with db.transaction() as conn:
        payable_order(conn, user, order_id, lock=True)
        trade = trade_for(conn, order_id, trade_no, "bankcard_sim")
        require(trade["status"] == "created", "PAYMENT_TRADE", "该支付单已处理", 409)
        order = commerce.mark_paid(conn, order_id, trade_no, provider="bankcard_sim", amount_cents=trade["amount_cents"])
        mark_trade_paid(conn, trade, trade_no, {"simulated": True, "card_id": trade["card_id"]})
        db.audit(conn, user, "payment.simulated", "order", order_id, {"provider": "bankcard_sim"})
        return result(order)
