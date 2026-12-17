"""Explicitly gated ordinary-merchant adapter; never infers product approval.

Official contracts: merchant/4012524936, 4012525210, 4012528995,
4012525287 at pay.wechatpay.cn. Mock is development-only and clearly labelled.
"""
import base64
import hashlib
import json
import os
from urllib.parse import quote, urlencode
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import APIRouter, Depends
from . import auth, commerce, db, validation as v
from .errors import require

router = APIRouter()


def number(prefix, entity):
    return prefix + hashlib.sha256(entity.encode()).hexdigest()[:31]


def mode():
    value = os.environ.get("MALL_PROFITSHARING_PROVIDER", "disabled")
    return value if value in ("disabled", "mock", "wechat") else "disabled"


def gate():
    value = mode()
    require(value != "disabled", "PROFITSHARING_DISABLED", "自动分账默认禁用；须先确认获准产品路线", 503)
    if value == "mock":
        require(auth.development(), "MOCK_DISABLED", "生产环境禁止模拟分账", 403)
        return {"mode": value, "mchid": "SANDBOX_MERCHANT", "max_bps": 10000, "approval_reference": "DEVELOPMENT_SIMULATION_ONLY"}
    require(os.environ.get("MALL_PROFITSHARING_APPROVED_ROUTE") == "ordinary" and len(os.environ.get("MALL_PROFITSHARING_APPROVAL_REFERENCE", "")) >= 5, "PROFITSHARING_ROUTE_UNAPPROVED", "普通商户分账路线及批准依据未配置；不得用于未经许可的平台代收", 503)
    raw = os.environ.get("MALL_PROFITSHARING_MAX_BPS", "3000")
    require(raw.isdigit() and 1 <= int(raw) <= 10000, "PROFITSHARING_LIMIT", "获准比例上限配置无效", 503)
    with db.reading() as conn:
        require(db.settings(conn)["rules_confirmed"], "RULES_UNCONFIRMED", "真实分账规则尚未确认", 503)
    from .integrations import WechatPay
    provider = WechatPay()
    return {"mode": value, "mchid": provider.mch_id, "app_id": provider.app_id, "max_bps": int(raw), "approval_reference": os.environ["MALL_PROFITSHARING_APPROVAL_REFERENCE"]}


def encrypt_name(provider, name):
    serial = os.environ.get("WECHATPAY_PLATFORM_KEY_ID")
    require(serial, "PROFITSHARING_PUBLIC_KEY", "分账须配置微信支付公钥及ID", 503)
    return base64.b64encode(provider.verification_key(serial).encrypt(name.encode(), padding.OAEP(mgf=padding.MGF1(hashes.SHA1()), algorithm=hashes.SHA1(), label=None))).decode()


def subject(conn, kind, owner_id):
    if kind == "platform":
        require(owner_id == "platform", "OWNER", "平台主体标识无效")
        return None
    table = {"merchant": "merchants", "store": "stores", "referral": "users"}.get(kind)
    require(table and conn.execute("SELECT 1 FROM " + table + " WHERE id=?", (owner_id,)).fetchone(), "OWNER", "收益主体不存在")
    if kind == "referral":
        return owner_id
    row = conn.execute("SELECT id FROM users WHERE " + kind + "_id=? AND role=? AND active=1", (owner_id, kind)).fetchone()
    return row[0] if row else None


@router.post("/admin/profitsharing/receivers")
def register_receiver(body: dict, user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    policy = gate()
    v.allowed(body, {"owner_type", "owner_id", "type", "account", "name", "relation_type", "consent_reference"})
    kind, owner_id = v.text(body, "owner_type"), v.text(body, "owner_id")
    receiver_type = body.get("type")
    require(receiver_type in ("MERCHANT_ID", "PERSONAL_OPENID"), "RECEIVER_TYPE", "接收方类型无效")
    name = v.text(body, "name", maximum=100)
    consent = v.text(body, "consent_reference", minimum=5, maximum=200)
    relation = v.text(body, "relation_type", default="PARTNER", maximum=32)
    require(relation in ("STORE", "STAFF", "STORE_OWNER", "PARTNER", "HEADQUARTER", "BRAND", "DISTRIBUTOR", "USER", "SUPPLIER"), "RELATION", "分账关系类型无效")
    with db.reading() as conn:
        user_id = subject(conn, kind, owner_id)
        account = v.text(body, "account", default="", minimum=0, maximum=64)
        if receiver_type == "PERSONAL_OPENID" and policy["mode"] == "wechat":
            exists = db.table_present(conn, "integration_bindings")
            binding = conn.execute("SELECT openid FROM integration_bindings WHERE user_id=? AND app_id=?", (user_id, os.environ.get("WECHATPAY_APP_ID"))).fetchone() if exists and user_id else None
            require(binding and (not account or account == binding[0]), "RECEIVER_BINDING", "个人账号须匹配收益主体已绑定的微信身份", 409)
            account = binding[0]
        require(account, "ACCOUNT", "接收账号不能为空")
        old = conn.execute("SELECT * FROM profitsharing_receivers WHERE owner_type=? AND owner_id=?", (kind, owner_id)).fetchone()
        if old and conn.execute("SELECT 1 FROM profitsharing_lines WHERE owner_type=? AND owner_id=? LIMIT 1", (kind, owner_id)).fetchone():
            require(old["account"] == account and old["receiver_type"] == receiver_type, "RECEIVER_IMMUTABLE", "已有分账记录的收款身份不可改写", 409)
    if policy["mode"] == "wechat" and account != policy["mchid"]:
        from .integrations import WechatPay
        provider = WechatPay()
        result = provider.request("POST", "/v3/profitsharing/receivers/add", {"appid": provider.app_id, "type": receiver_type, "account": account, "name": encrypt_name(provider, name), "relation_type": relation})
        require(result.get("type") == receiver_type and result.get("account") == account, "RECEIVER_RESPONSE", "微信登记结果与申请不符", 502)
    with db.transaction() as conn:
        old = conn.execute("SELECT * FROM profitsharing_receivers WHERE owner_type=? AND owner_id=?", (kind, owner_id)).fetchone()
        if old and conn.execute("SELECT 1 FROM profitsharing_lines WHERE owner_type=? AND owner_id=? LIMIT 1", (kind, owner_id)).fetchone():
            require(old["account"] == account and old["receiver_type"] == receiver_type,
                    "RECEIVER_IMMUTABLE", "已有分账记录的收款身份不可改写", 409)
        db.upsert(conn, "profitsharing_receivers",
                  ("owner_type", "owner_id", "receiver_type", "account", "name", "relation_type", "consent_reference", "status", "updated_at"),
                  (kind, owner_id, receiver_type, account, name, relation, consent, "registered", db.now()),
                  ("owner_type", "owner_id"), ("receiver_type", "account", "name", "relation_type", "consent_reference", "status", "updated_at"))
        db.audit(conn, user, "profitsharing.receiver_registered", kind, owner_id, {"simulated": policy["mode"] == "mock", "consent_reference": consent})
    return {"data": {"owner_type": kind, "owner_id": owner_id, "status": "registered", "simulated": policy["mode"] == "mock"}}


def allocations(order):
    config, amount = order["rule_snapshot"], order["total_cents"]
    merchant = amount * config["merchant_bps"] // 10000
    referral = amount * config["referral_bps"] // 10000
    store = amount * config["store_bps"] // 10000
    return [("merchant", order["merchant_id"], merchant), ("platform", "platform", amount - merchant - referral - store), ("referral", order["referral_user_id"], referral), ("store", order["store_id"], store)]


def prepare_payment(conn, order):
    """Snapshot route and receiver identities before the first prepay request."""
    old = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order["id"],)).fetchone()
    if old:
        if old["mode"] != "disabled":
            current = gate()
            require(current["mode"] == old["mode"] and current["mchid"] == old["mchid"] and (old["mode"] == "mock" or all(x.get("app_id") == current["app_id"] for x in json.loads(old["snapshot"]))), "PROFITSHARING_MODE_CHANGED", "该订单分账通道、商户与AppID不可切换", 409)
        return old["mode"] != "disabled"
    policy = gate() if mode() != "disabled" else {"mode": "disabled", "mchid": "", "max_bps": 0, "approval_reference": ""}
    snapshot = []
    if policy["mode"] != "disabled":
        for kind, owner_id, amount in allocations(order):
            if amount == 0:
                continue
            if not owner_id:
                require(policy["mode"] == "mock", "RECEIVER_PENDING", "存在未绑定收益主体，不能自动外部分账", 409)
                kind, owner_id = "unallocated_" + kind, order["id"]
            receiver = conn.execute("SELECT * FROM profitsharing_receivers WHERE owner_type=? AND owner_id=? AND status='registered'", (kind, owner_id)).fetchone()
            if policy["mode"] == "mock" and not receiver:
                receiver = {"receiver_type": "MERCHANT_ID", "account": policy["mchid"] if kind == "merchant" or kind.startswith("unallocated_") else "SANDBOX_" + kind + "_" + owner_id, "name": "仅模拟接收方"}
            require(receiver, "RECEIVER_PENDING", "收益主体尚未登记真实接收方", 409)
            if policy["mode"] == "wechat" and receiver["receiver_type"] == "PERSONAL_OPENID":
                user_id = subject(conn, kind, owner_id)
                exists = db.table_present(conn, "integration_bindings")
                binding = conn.execute("SELECT openid FROM integration_bindings WHERE user_id=? AND app_id=?", (user_id, policy["app_id"])).fetchone() if exists and user_id else None
                require(binding and binding[0] == receiver["account"], "RECEIVER_BINDING", "个人接收方与当前AppID绑定不符，须重新核验", 409)
            retained = receiver["receiver_type"] == "MERCHANT_ID" and receiver["account"] == policy["mchid"]
            snapshot.append({"owner_type": kind, "owner_id": owner_id, "amount_cents": amount, "receiver_type": receiver["receiver_type"], "account": receiver["account"], "name": receiver["name"], "retained": retained, "app_id": policy.get("app_id", "")})
        outward = sum(x["amount_cents"] for x in snapshot if not x["retained"])
        require(outward * 10000 <= order["total_cents"] * policy["max_bps"], "PROFITSHARING_RATIO", "外部分账超过获准比例，不能默认放行平台代收95%的路线", 409)
    conn.execute("INSERT INTO profitsharing_orders(order_id,mode,mchid,max_bps,approval_reference,snapshot,out_order_no,status,updated_at) VALUES(?,?,?,?,?,?,?,?,?)", (order["id"], policy["mode"], policy["mchid"], policy["max_bps"], policy["approval_reference"], commerce.serial(snapshot), number("S", order["id"]), "prepared" if snapshot else "disabled", db.now()))
    return bool(snapshot)


def enqueue(conn, order):
    row = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order["id"],)).fetchone()
    if not row or row["mode"] == "disabled" or row["status"] != "prepared":
        return
    require(row["mode"] == "mock" or order["payment_provider"] == "wechat", "PROFITSHARING_PAYMENT", "真实分账须有真实微信付款记录", 409)
    for line in json.loads(row["snapshot"]):
        conn.execute("INSERT INTO profitsharing_lines(order_id,owner_type,owner_id,receiver_type,account,amount_cents,status) VALUES(?,?,?,?,?,?,?)", (order["id"], line["owner_type"], line["owner_id"], line["receiver_type"], line["account"], line["amount_cents"], "retained" if line["retained"] else "pending"))
    conn.execute("UPDATE profitsharing_orders SET status='queued',updated_at=? WHERE order_id=?", (db.now(), order["id"]))
    db.insert_if_absent(conn, "outbox", ("id", "operation", "entity_id", "payload", "status", "created_at"),
                        (db.uid("out_"), "profitsharing", order["id"], "{}", "pending", db.now()),
                        ("operation", "entity_id"))
    db.audit(conn, None, "profitsharing.queued", "order", order["id"], {"simulated": row["mode"] == "mock"})


def grouped(row):
    values = {}
    for line in json.loads(row["snapshot"]):
        if not line["retained"]:
            key = (line["receiver_type"], line["account"])
            value = values.setdefault(key, {"type": key[0], "account": key[1], "name": line["name"], "amount": 0, "description": "订单约定收益"})
            value["amount"] += line["amount_cents"]
    return list(values.values())


def apply_result(conn, row, order, response):
    provider_id = response.get("order_id")
    require(response.get("transaction_id") == order["paid_reference"] and response.get("out_order_no") == row["out_order_no"] and isinstance(provider_id, str) and 1 <= len(provider_id) <= 64 and (not row["provider_order_id"] or row["provider_order_id"] == provider_id), "PROFITSHARING_RESPONSE", "响应与原支付/分账单不一致", 502)
    require(response.get("state") in ("PROCESSING", "FINISHED"), "PROFITSHARING_RESPONSE", "分账状态无效", 502)
    expected = {(x["type"], x["account"]): x for x in grouped(row)}
    received = response.get("receivers", [])
    # D07 (verified 2026-11-16 against pay.wechatpay.cn docs 4012524936/4012525210):
    # the official request/query docs do not document an automatic "unfreeze"
    # entry in receivers, but the query endpoint can return the unfreeze result.
    # Tolerate exactly one extra entry whose account is the initiator merchant
    # (the retained self-share) and verify it separately; any other extra entry
    # is still rejected.
    filtered = []
    for entry in received:
        key = (entry.get("type"), entry.get("account"))
        if key not in expected:
            retained = {(x["receiver_type"], x["account"]) for x in json.loads(row["snapshot"]) if x["retained"]}
            require(entry.get("type") == "MERCHANT_ID" and key in retained and isinstance(entry.get("amount"), int) and entry["amount"] >= 0,
                    "PROFITSHARING_RESPONSE", "接收方结果不完整", 502)
            continue  # self unfreeze record: acknowledged, no ledger impact
        filtered.append(entry)
    require(isinstance(received, list) and len(filtered) == len(expected), "PROFITSHARING_RESPONSE", "接收方结果不完整", 502)
    seen = set()
    for result in filtered:
        key = (result.get("type"), result.get("account"))
        require(key in expected and key not in seen and type(result.get("amount")) is int and result["amount"] == expected[key]["amount"] and result.get("result") in ("PENDING", "SUCCESS", "CLOSED"), "PROFITSHARING_RESPONSE", "接收方、金额或结果不符", 502)
        seen.add(key)
        for line in conn.execute("SELECT * FROM profitsharing_lines WHERE order_id=? AND receiver_type=? AND account=?", (order["id"], *key)).fetchall():
            if line["status"] in ("paid", "returned"):
                require(result["result"] == "SUCCESS", "PROFITSHARING_CONFLICT", "成功结果不可降级", 502)
                continue
            if result["result"] == "SUCCESS":
                commerce.entries(conn, "profitsharing:" + order["id"], order["id"], [(line["owner_type"], line["owner_id"], -line["amount_cents"]), ("external_distribution", line["owner_type"] + ":" + line["owner_id"], line["amount_cents"])], "profitsharing", "模拟分账" if row["mode"] == "mock" else "微信接收方分账成功")
                state = "paid"
            else:
                state = "closed" if result["result"] == "CLOSED" else "pending"
            conn.execute("UPDATE profitsharing_lines SET status=? WHERE order_id=? AND owner_type=? AND owner_id=?", (state, order["id"], line["owner_type"], line["owner_id"]))
    states = [x[0] for x in conn.execute("SELECT status FROM profitsharing_lines WHERE order_id=? AND status!='retained'", (order["id"],))]
    require(response["state"] != "FINISHED" or "pending" not in states, "PROFITSHARING_RESPONSE", "终态仍有未完成接收方", 502)
    state = "processing" if response["state"] == "PROCESSING" else ("review_required" if "closed" in states else "paid")
    conn.execute("UPDATE profitsharing_orders SET status=?,provider_order_id=?,response=?,last_error='',lease_until=0,updated_at=? WHERE order_id=?", (state, response["order_id"], commerce.serial(response), db.now(), order["id"]))
    conn.execute("UPDATE outbox SET status=? WHERE operation='profitsharing' AND entity_id=?", ("completed" if state in ("paid", "review_required") else "pending", order["id"]))
    db.audit(conn, None, "profitsharing.result", "order", order["id"], {"status": state, "simulated": row["mode"] == "mock"})


def process_one(order_id):
    policy = gate()
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order_id,)).fetchone()
        require(row and row["mode"] == policy["mode"] and row["mchid"] == policy["mchid"], "PROFITSHARING_MODE_CHANGED", "分账单与当前通道不一致", 409)
        require(row["mode"] == "mock" or all(x.get("app_id") == policy["app_id"] for x in json.loads(row["snapshot"])), "PROFITSHARING_MODE_CHANGED", "分账单AppID与当前配置不一致", 409)
        if row["status"] in ("paid", "review_required", "cancelled"):
            return public_order(conn, order_id)
        require(row["status"] in ("queued", "submitting", "processing"), "PROFITSHARING_STATE", "须先确认收货并完成账本结算", 409)
        require(row["lease_until"] <= db.now(), "PROFITSHARING_BUSY", "该单正在处理", 409)
        order = commerce.get_order(conn, order_id)
        require(order["status"] == "completed" or (order["status"] == "refund_pending" and row["status"] in ("submitting", "processing")), "PROFITSHARING_REFUND_PENDING", "订单已进入售后，须先核对分账结果", 409)
        conn.execute("UPDATE profitsharing_orders SET lease_until=?,status=? WHERE order_id=?", (db.now() + 60, "processing" if row["status"] == "processing" else "submitting", order_id))
        row = dict(row)
    try:
        receivers = grouped(row)
        if row["mode"] == "mock":
            response = {"transaction_id": order["paid_reference"], "out_order_no": row["out_order_no"], "order_id": number("MOCK", order_id), "state": "FINISHED", "receivers": [{"type": x["type"], "account": x["account"], "amount": x["amount"], "result": "SUCCESS"} for x in receivers]}
        else:
            from .integrations import WechatPay
            provider = WechatPay()
            # D08: a previously submitted order must be queried first; resubmitting
            # the same out_order_no would be rejected as duplicate.
            if row["status"] in ("submitting", "processing") or order["status"] == "refund_pending":
                response = provider.request("GET", "/v3/profitsharing/orders/" + quote(row["out_order_no"], safe="") + "?" + urlencode({"transaction_id": order["paid_reference"]}))
            else:
                payload = [{**x, "name": encrypt_name(provider, x["name"])} for x in receivers]
                response = provider.request("POST", "/v3/profitsharing/orders", {"appid": provider.app_id, "transaction_id": order["paid_reference"], "out_order_no": row["out_order_no"], "receivers": payload, "unfreeze_unsplit": True})
        with db.transaction() as conn:
            apply_result(conn, row, order, response)
            return public_order(conn, order_id)
    except Exception as exc:
        detail = getattr(exc, "detail", {})
        code = detail.get("code", "PROVIDER_FAILURE") if isinstance(detail, dict) else "PROVIDER_FAILURE"
        with db.transaction() as conn:
            conn.execute("UPDATE profitsharing_orders SET lease_until=0,last_error=?,updated_at=? WHERE order_id=?", (code, db.now(), order_id))
            db.audit(conn, None, "profitsharing.retry_required", "order", order_id, {"code": code})
        raise


def public_order(conn, order_id):
    row = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order_id,)).fetchone()
    require(row, "NOT_FOUND", "该订单没有自动分账记录", 404)
    return {"order_id": order_id, "status": row["status"], "mode": row["mode"], "simulated": row["mode"] == "mock", "last_error": row["last_error"], "message": "开发环境模拟分账，不代表微信或银行到账" if row["mode"] == "mock" else "仅以微信逐接收方成功结果记账", "items": db.rows(conn, "SELECT owner_type,owner_id,amount_cents,status,return_status FROM profitsharing_lines WHERE order_id=?", (order_id,))}


def process_pending(limit=20):
    output = {"completed": [], "errors": [], "mode": mode()}
    if mode() == "disabled":
        return output
    with db.reading() as conn:
        ids = [x[0] for x in conn.execute("SELECT order_id FROM profitsharing_orders WHERE status IN ('queued','submitting','processing') AND lease_until<=? ORDER BY updated_at,order_id LIMIT ?", (db.now(), max(1, min(limit, 100))))]
    for order_id in ids:
        try:
            if process_one(order_id)["status"] == "paid":
                output["completed"].append(order_id)
        except Exception as exc:
            detail = getattr(exc, "detail", {})
            output["errors"].append({"order_id": order_id, "code": detail.get("code", "PROVIDER_FAILURE") if isinstance(detail, dict) else "PROVIDER_FAILURE"})
    return output


@router.get("/orders/{order_id}/profitsharing")
def get_profitsharing(order_id: str, user=Depends(auth.current_user)):
    with db.reading() as conn:
        commerce.order_access(user, commerce.get_order(conn, order_id))
        return {"data": public_order(conn, order_id)}


@router.post("/admin/profitsharing/orders/{order_id}/process")
def process_route(order_id: str, user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    return {"data": process_one(order_id)}


@router.post("/admin/profitsharing/process")
def process_routes(user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    return {"data": process_pending()}


@router.post("/admin/profitsharing/orders/{order_id}/returns/{owner_type}/{owner_id}")
def return_share(order_id: str, owner_type: str, owner_id: str, user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    policy = gate()
    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order_id,)).fetchone()
        line = conn.execute("SELECT * FROM profitsharing_lines WHERE order_id=? AND owner_type=? AND owner_id=?", (order_id, owner_type, owner_id)).fetchone()
        require(row and line and row["mode"] == policy["mode"] and row["mchid"] == policy["mchid"], "NOT_FOUND", "该主体没有对应分账记录", 404)
        require(line["receiver_type"] == "MERCHANT_ID", "PERSONAL_RETURN_UNSUPPORTED", "微信不支持个人分账回退；不得虚报已追回，请核对退款备付与追偿", 409)
        require(line["status"] in ("paid", "returned"), "PROFITSHARING_STATE", "仅能回退已分账成功资金", 409)
        if line["status"] == "returned":
            return {"data": public_order(conn, order_id)}
        require(row["mode"] == "mock" or json.loads(row["response"]).get("state") == "FINISHED", "PROFITSHARING_RECONCILIATION", "原分账单尚未完成，须先查询核对再回退", 409)
        require(row["lease_until"] <= db.now(), "PROFITSHARING_BUSY", "该单正在处理", 409)
        conn.execute("UPDATE profitsharing_orders SET lease_until=? WHERE order_id=?", (db.now() + 60, order_id))
        row, line = dict(row), dict(line)
    reference = number("B", order_id + ":" + owner_type + ":" + owner_id)
    try:
        if row["mode"] == "mock":
            result = {"out_order_no": row["out_order_no"], "out_return_no": reference, "return_mchid": line["account"], "amount": line["amount_cents"], "return_id": number("MOCKR", reference), "result": "SUCCESS"}
        else:
            from .integrations import WechatPay
            provider = WechatPay()
            if line["return_status"] == "processing":
                result = provider.request("GET", "/v3/profitsharing/return-orders/" + reference + "?" + urlencode({"out_order_no": row["out_order_no"]}))
            else:
                result = provider.request("POST", "/v3/profitsharing/return-orders", {"out_order_no": row["out_order_no"], "out_return_no": reference, "return_mchid": line["account"], "amount": line["amount_cents"], "description": "原订单退款，申请原分账回退"})
        require(result.get("out_order_no") == row["out_order_no"] and result.get("out_return_no") == reference and result.get("return_mchid") == line["account"] and type(result.get("amount")) is int and result["amount"] == line["amount_cents"] and isinstance(result.get("return_id"), str) and 1 <= len(result["return_id"]) <= 64 and (not line["return_reference"] or line["return_reference"] == result["return_id"]) and result.get("result") in ("SUCCESS", "PROCESSING", "FAILED"), "PROFITSHARING_RETURN_RESPONSE", "回退响应与原分配不一致", 502)
        with db.transaction() as conn:
            if result["result"] == "SUCCESS":
                commerce.entries(conn, "profitsharing_return:" + reference, order_id, [(owner_type, owner_id, line["amount_cents"]), ("external_distribution", owner_type + ":" + owner_id, -line["amount_cents"])], "profitsharing_return", "模拟回退" if row["mode"] == "mock" else "微信商户原分账回退成功")
            conn.execute("UPDATE profitsharing_lines SET status=?,return_status=?,return_reference=? WHERE order_id=? AND owner_type=? AND owner_id=?", ("returned" if result["result"] == "SUCCESS" else "paid", result["result"].lower(), result["return_id"], order_id, owner_type, owner_id))
            conn.execute("UPDATE profitsharing_orders SET lease_until=0,updated_at=? WHERE order_id=?", (db.now(), order_id))
            db.audit(conn, user, "profitsharing.return_result", "order", order_id, {"result": result["result"], "simulated": row["mode"] == "mock"})
            return {"data": public_order(conn, order_id)}
    except Exception:
        with db.transaction() as conn:
            conn.execute("UPDATE profitsharing_orders SET lease_until=0 WHERE order_id=?", (order_id,))
        raise


def refund_guard(conn, order_id):
    row = conn.execute("SELECT * FROM profitsharing_orders WHERE order_id=?", (order_id,)).fetchone()
    if not row or row["mode"] == "disabled":
        return
    require(row["lease_until"] <= db.now() and row["status"] not in ("submitting", "processing"), "PROFITSHARING_RECONCILIATION", "分账结果未核清，退款任务保留待重试", 409)
    if row["status"] == "review_required":
        require(not conn.execute("SELECT 1 FROM profitsharing_lines WHERE order_id=? AND status='pending'", (order_id,)).fetchone(), "PROFITSHARING_RECONCILIATION", "仍有分账接收方结果待核对", 409)
    require(not conn.execute("SELECT 1 FROM profitsharing_lines WHERE order_id=? AND status='paid'", (order_id,)).fetchone(), "PROFITSHARING_RETURN_REQUIRED", "先回退商户分账；个人分账不支持回退，须另核对退款资金来源", 409)
    if row["status"] in ("queued", "prepared"):
        conn.execute("UPDATE profitsharing_orders SET status='cancelled' WHERE order_id=?", (order_id,))
        conn.execute("UPDATE profitsharing_lines SET status='cancelled' WHERE order_id=? AND status='pending'", (order_id,))
        conn.execute("UPDATE outbox SET status='completed' WHERE operation='profitsharing' AND entity_id=?", (order_id,))
