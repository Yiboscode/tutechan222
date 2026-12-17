"""Transactional ordering, inventory, double-entry ledgers and refund state machines."""
import hashlib
import json
from . import auth, db, paymodes, validation as v
from .errors import require


def serial(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def idem_read(conn, scope, user_id, key, payload):
    require(isinstance(key, str) and 8 <= len(key) <= 128, "IDEMPOTENCY_KEY", "请提供8至128位幂等键")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    db.lock(conn, f"customer-write:{user_id}")
    row = conn.execute("SELECT * FROM idempotency WHERE scope=? AND user_id=? AND `key`=?", (scope, user_id, key)).fetchone()
    if row:
        require(row["payload_hash"] == digest, "IDEMPOTENCY_CONFLICT", "同一幂等键不能用于不同请求", 409)
        return json.loads(row["response"]), digest
    return None, digest


def idem_save(conn, scope, user_id, key, digest, response):
    conn.execute("INSERT INTO idempotency VALUES(?,?,?,?,?,?)", (scope, user_id, key, digest, serial(response), db.now()))


def get_order(conn, order_id, *, lock=False):
    query = "SELECT * FROM orders WHERE id=?"
    row = conn.execute(db.for_update(query, conn) if lock else query, (order_id,)).fetchone()
    require(row, "NOT_FOUND", "订单不存在", 404)
    value = dict(row)
    for key in ("address", "items", "review"):
        value[key] = json.loads(value[key]) if value[key] else None
    refund = conn.execute("SELECT * FROM refunds WHERE order_id=?", (order_id,)).fetchone()
    value["refund"] = dict(refund) if refund else None
    if value["refund"]:
        value["refund"]["amount_cents"] = refund_amount_cents(conn, refund)
    value["payment_method_name"] = paymodes.PROVIDER_NAMES.get(value["payment_provider"] or "", "")
    rule_row = conn.execute("SELECT rules FROM order_rules WHERE order_id=?", (order_id,)).fetchone()
    value["rule_snapshot"] = json.loads(rule_row[0]) if rule_row else None
    if value["refund"]:
        config = value["rule_snapshot"] or db.settings(conn)
        value["refund"]["expected_compensation_cents"] = refund["original_total_cents"] * config["counterfeit_multiplier"] if refund["type"] == "counterfeit" else 0
    value["logistics_events"] = db.rows(conn, "SELECT event,note,created_at FROM delivery_events WHERE order_id=? ORDER BY created_at,id", (order_id,))
    if value["kind"] == "ticket":
        value["ticket"] = ticket_balance(conn, value)
    return value


def ticket_balance(conn, order):
    """Prepaid water tickets of one order: bought, redeemed by store/rider staff, voided by a refund, remaining."""
    items = order["items"] if isinstance(order["items"], list) else json.loads(order["items"])
    quantity = sum(int(x["quantity"]) for x in items)
    redeemed = conn.execute("SELECT COALESCE(SUM(quantity),0) FROM ticket_redemptions WHERE order_id=?", (order["id"],)).fetchone()[0]
    void = conn.execute("SELECT voided_quantity FROM ticket_voids WHERE order_id=?", (order["id"],)).fetchone()
    usable = order["status"] == "paid" and not void
    return {"quantity": quantity, "redeemed": redeemed, "voided": void[0] if void else 0,
            "remaining": max(0, quantity - redeemed) if usable else 0}


def refund_amount_cents(conn, refund):
    """Money returned by a refund: the whole payment, or only the voided tickets of a partly used ticket order."""
    void = conn.execute("SELECT refund_cents FROM ticket_voids WHERE order_id=? AND refund_id=?", (refund["order_id"], refund["id"])).fetchone()
    return void[0] if void else refund["original_total_cents"]


def order_access(user, order, *, owner_only=False):
    if owner_only:
        require(order["user_id"] == user["id"], "FORBIDDEN", "只能操作本人订单", 403)
        return
    role = user["role"]
    allowed = role == "admin" or order["user_id"] == user["id"]
    allowed |= role == "merchant" and user.get("merchant_id") is not None and order["merchant_id"] == user["merchant_id"]
    allowed |= role == "store" and user.get("store_id") is not None and order["store_id"] == user["store_id"]
    allowed |= role == "rider" and order["rider_id"] == user["id"]
    require(allowed, "FORBIDDEN", "无权访问此订单", 403)


def order_filter(user):
    if user["role"] == "admin":
        return "1=1", []
    if user["role"] == "merchant":
        return "merchant_id=?", [user["merchant_id"]]
    if user["role"] == "store":
        return "store_id=?", [user["store_id"]]
    if user["role"] == "rider":
        return "rider_id=?", [user["id"]]
    return "user_id=?", [user["id"]]


def inventory_delta(conn, product_id, delta, reason, actor, order_id=None):
    require(type(delta) is int and delta != 0 and abs(delta) <= 1000000, "QUANTITY", "库存变更数量无效")
    product = conn.execute(db.for_update("SELECT stock FROM products WHERE id=?", conn), (product_id,)).fetchone()
    require(product, "NOT_FOUND", "商品不存在", 404)
    quantity = product["stock"] + delta
    require(quantity >= 0, "OUT_OF_STOCK", "库存不足，未进行任何扣减", 409)
    conn.execute("UPDATE products SET stock=?,updated_at=? WHERE id=?", (quantity, db.now(), product_id))
    conn.execute("INSERT INTO inventory VALUES(?,?,?,?,?,?,?,?,?)", (db.uid("iv_"), product_id, delta, product["stock"], quantity, reason, actor["id"], order_id, db.now()))


def _restore(conn, order, actor):
    for item in sorted(order["items"], key=lambda item: item["product_id"]):
        inventory_delta(conn, item["product_id"], item["quantity"], "订单取消/退款恢复库存", actor, order["id"])


def cancel(conn, user, order_id, *, expired=False):
    order = get_order(conn, order_id, lock=True)
    if not expired:
        order_access(user, order, owner_only=True)
    if order["status"] == "cancelled":
        return order
    require(order["status"] == "pending_payment" or (order["kind"] == "gift" and order["status"] == "paid"), "ORDER_STATE", "仅未支付订单或未配送赠品可取消", 409)
    _restore(conn, order, user)
    conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
    conn.execute("UPDATE gift_claims SET status='cancelled' WHERE order_id=?", (order_id,))
    db.audit(conn, user, "order.expire" if expired else "order.cancel", "order", order_id)
    return get_order(conn, order_id)


def expire_pending(conn=None, limit=50):
    """Cancel expired holds. Runs in its own short transaction when conn is None.

    D42: callers that are already inside a write transaction must NOT call this
    (it would open a second write transaction and self-deadlock). The catalog
    layer (order_create/water_order) calls it BEFORE opening the order write
    transaction; the worker / expire-orders CLI handle the rest.

    The per-request sweep is bounded to `limit` rows so
    a burst of expirations cannot turn one request into a long write
    transaction; the worker and `expire-orders` CLI drain the remainder.
    """
    if conn is None:
        with db.transaction() as expiry_transaction:
            expire_pending(expiry_transaction, limit)
        return
    query = db.for_update(
        "SELECT id,user_id FROM orders WHERE status='pending_payment' AND expires_at<=? ORDER BY expires_at,id LIMIT ?",
        conn, skip_locked=True,
    )
    for row in conn.execute(query, (db.now(), limit)).fetchall():
        cancel(conn, {"id": row["user_id"]}, row["id"], expired=True)


def create_orders(conn, user, payload, *, kind="goods", gift=False):
    # The catalog sweeps expired reservations before opening this transaction.
    cached, digest = idem_read(conn, "gift" if gift else "orders", user["id"], payload["idempotency_key"], payload)
    if cached is not None:
        require(all(order["kind"] == kind for order in cached["orders"]),
                "IDEMPOTENCY_CONFLICT", "同一幂等键不能用于不同订单类型", 409)
        return cached
    address = conn.execute("SELECT * FROM addresses WHERE id=? AND user_id=? AND active=1", (payload["address_id"], user["id"])).fetchone()
    require(address, "ADDRESS", "请使用本人有效收货地址", 403)
    community = conn.execute("SELECT * FROM communities WHERE id=? AND active=1", (address["community_id"],)).fetchone()
    city = conn.execute("SELECT * FROM cities WHERE id=? AND active=1", (address["city_id"],)).fetchone()
    require(community and city and community["city_id"] == city["id"], "ADDRESS", "收货地区暂未开通")
    store = conn.execute("SELECT id FROM stores WHERE community_id=? AND active=1", (address["community_id"],)).fetchone()
    if kind == "ticket":
        require(store, "TICKET_STORE", "收货小区暂无服务门店，暂不能购买水票；可直接订水送货上门", 409)
    # Sales attribution: a salesperson whose customer QR code the buyer scanned
    # (sales_user_id) earns the referral share; otherwise the registration
    # referrer does. Only these two stored relations are accepted.
    current = conn.execute("SELECT referrer_id,sales_user_id FROM users WHERE id=?", (user["id"],)).fetchone()
    bound = [x for x in ((current["sales_user_id"], current["referrer_id"]) if current else ()) if x]
    referrer = payload.get("referral_user_id") or (bound[0] if bound else None)
    if referrer:
        require(isinstance(referrer, str), "REFERRAL", "推荐人无效")
        r = conn.execute("SELECT id FROM users WHERE id=? AND tier IS NOT NULL", (referrer,)).fetchone()
        # D30: an inactive referrer must not block purchases; the referral link
        # is only used for attribution at order time.
        require(r and referrer != user["id"], "REFERRAL", "推荐人无效")
        require(referrer in bound, "REFERRAL", "只能采用已绑定推荐关系", 403)
    quantities = {}
    for item in payload["items"]:
        quantity = item["quantity"]
        require(type(quantity) is int and 0 < quantity <= 10000, "QUANTITY", "购买数量无效")
        quantities[item["product_id"]] = quantities.get(item["product_id"], 0) + quantity
    require(0 < len(quantities) <= 100 and all(v <= 10000 for v in quantities.values()), "ITEMS", "订单商品数量超限")
    products = {}
    for product_id in sorted(quantities):
        products[product_id] = conn.execute(
            db.for_update("SELECT * FROM products WHERE id=? AND status='approved'", conn),
            (product_id,),
        ).fetchone()
    grouped = {}
    for product_id, quantity in quantities.items():
        product = products[product_id]
        require(product and conn.execute("SELECT 1 FROM merchants WHERE id=? AND status='approved'",
                 (product["merchant_id"],)).fetchone(), "PRODUCT_UNAVAILABLE", "商品尚未通过审核、已下架或供应商已停用", 409)
        require(product["city_id"] == address["city_id"], "CITY_SCOPE", "商品与收货城市不一致")
        require(product["kind"] == ("water" if kind in ("water", "gift", "ticket") else "goods"), "PRODUCT_KIND", "商品类型不符合订单入口")
        grouped.setdefault(product["merchant_id"], []).append({"product_id": product_id, "name": product["name"], "price_cents": 0 if gift else product["price_cents"], "quantity": quantity})
    checkout_id = db.uid("co_")
    created = []
    config = db.settings(conn)
    for merchant_id, items in grouped.items():
        order_id = db.uid("o_")
        total = sum(x["price_cents"] * x["quantity"] for x in items)
        require(total <= 100000000000, "AMOUNT", "订单金额超限")
        for item in items:
            inventory_delta(conn, item["product_id"], -item["quantity"], "订单预占库存", user, order_id)
        status = "paid" if gift else "pending_payment"
        conn.execute("INSERT INTO orders(id,number,checkout_id,kind,user_id,merchant_id,store_id,city_id,referral_user_id,address,items,total_cents,status,created_at,expires_at,paid_at,payment_provider) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (order_id, "M" + order_id[2:].upper(), checkout_id, kind, user["id"], merchant_id, store["id"] if store else None, address["city_id"], referrer, serial(dict(address)), serial(items), total, status, db.now(), None if gift else db.now() + config["payment_expiry_seconds"], db.now() if gift else None, "gift" if gift else None))
        conn.execute("INSERT INTO order_rules VALUES(?,?)", (order_id, serial({k: config[k] for k in ("merchant_bps", "platform_bps", "referral_bps", "store_bps", "counterfeit_multiplier")})))
        if gift:
            conn.execute("INSERT INTO gift_claims VALUES(?,?,1,'reserved')", (order_id, user["id"]))
        for item in items:
            conn.execute("DELETE FROM cart WHERE user_id=? AND product_id=?", (user["id"], item["product_id"]))
        created.append(get_order(conn, order_id))
        db.audit(conn, user, "order.create", "order", order_id, {"checkout_id": checkout_id, "total_cents": total})
    result = {"orders": created, "checkout_id": checkout_id, "total_cents": sum(x["total_cents"] for x in created)}
    idem_save(conn, "gift" if gift else "orders", user["id"], payload["idempotency_key"], digest, result)
    return result


def entries(conn, event_key, order_id, allocations, kind, note=""):
    require(sum(a[2] for a in allocations) == 0, "LEDGER_BALANCE", "账本不平衡", 500)
    db.lock(conn, *(f"funds:{owner_type}:{owner_id}" for owner_type, owner_id, _ in allocations
                    if owner_type in ("merchant", "store", "referral")))
    for owner_type, owner_id, amount in allocations:
        conn.execute("INSERT INTO ledgers VALUES(?,?,?,?,?,?,?,?,?)", (db.uid("le_"), event_key, order_id, owner_type, owner_id, amount, kind, note, db.now()))


def mark_paid(conn, order_id, provider_reference, *, provider="wechat", amount_cents=None):
    order = get_order(conn, order_id, lock=True)
    if order["paid_at"]:
        require(order["paid_reference"] == provider_reference and order["payment_provider"] == provider, "PAYMENT_CONFLICT", "订单已由其他支付记录支付", 409)
        return order
    require(provider != "sandbox" or auth.development(), "SANDBOX_DISABLED", "生产环境禁止模拟支付", 403)
    require(provider not in paymodes.SIMULATED_PROVIDERS or paymodes.simulation_enabled(), "SIMULATION_DISABLED", "当前环境未开启模拟支付", 403)
    expired = order["status"] == "pending_payment" and (order["expires_at"] is None or order["expires_at"] <= db.now())
    if provider == "sandbox" or provider in paymodes.SIMULATED_PROVIDERS:
        require(order["status"] == "pending_payment" and not expired,
                "ORDER_STATE", "订单不在待支付状态，无法模拟支付", 409)
    if expired:
        cancel(conn, {"id": order["user_id"]}, order_id, expired=True)
        order = get_order(conn, order_id)
    require(order["status"] in ("pending_payment", "cancelled"), "ORDER_STATE", "订单不在可接收付款状态", 409)
    require(amount_cents is None or amount_cents == order["total_cents"], "PAYMENT_AMOUNT", "支付金额不一致", 409)
    db.lock(conn, f"payment-reference:{provider}:{provider_reference}")
    require(not conn.execute("SELECT 1 FROM orders WHERE paid_reference=? AND payment_provider=?", (provider_reference, provider)).fetchone(), "PAYMENT_REPLAY", "支付流水不可重复用于其他订单", 409)
    conn.execute("UPDATE orders SET status='paid',paid_at=?,paid_cents=total_cents,paid_reference=?,payment_provider=? WHERE id=?", (db.now(), provider_reference, provider, order_id))
    entries(conn, "payment:" + order_id, order_id, [("external", provider, -order["total_cents"]), ("escrow", order_id, order["total_cents"])], "payment")
    if order["status"] == "cancelled":
        # Late capture is accounted for and refunded; never consume somebody else's released stock.
        refund_id = db.uid("rf_")
        conn.execute("INSERT INTO refunds(id,order_id,reason,type,status,original_status,original_total_cents,created_at,decided_at) VALUES(?,?,?,'refund','approved','cancelled',?,?,?)", (refund_id, order_id, "取消/超时后收到迟到支付，自动原路退款", order["total_cents"], db.now(), db.now()))
        conn.execute("UPDATE orders SET status='refund_pending',refund_id=? WHERE id=?", (refund_id, order_id))
        conn.execute("INSERT INTO outbox VALUES(?,?,?,?,?,?)", (db.uid("out_"), "refund", refund_id, serial({"refund_id": refund_id, "order_id": order_id, "amount_cents": order["total_cents"], "paid_reference": provider_reference, "reason": "late_payment"}), "pending", db.now()))
        db.audit(conn, None, "payment.late_refund_required", "order", order_id)
    else:
        for item in sorted(order["items"], key=lambda item: item["product_id"]):
            conn.execute("UPDATE products SET sales_count=sales_count+? WHERE id=?", (item["quantity"], item["product_id"]))
    db.audit(conn, None, "payment.confirmed", "order", order_id, {"provider": provider, "reference": provider_reference})
    return get_order(conn, order_id)


def receive(conn, user, order_id):
    order = get_order(conn, order_id, lock=True)
    order_access(user, order, owner_only=True)
    if order["status"] == "completed":
        return order
    require(order["status"] == "delivered" or (order["kind"] == "goods" and order["carrier_code"] != "community" and order["status"] == "shipped"), "ORDER_STATE", "请在实际收到货物后确认收货；社区配送须先由配送员送达", 409)
    settle_order(conn, user, order, "用户确认收货；缺失受益人金额列待分配")
    db.audit(conn, user, "order.receive", "order", order_id)
    return get_order(conn, order_id)


def settle_order(conn, actor, order, note):
    """Unique settlement of one order: escrow -> merchant/platform/referral/store, then complete it."""
    order_id = order["id"]
    current_config = db.settings(conn)
    require(auth.development() or current_config["rules_confirmed"], "RULES_UNCONFIRMED", "经营分账规则尚未确认，暂不可结算", 409)
    config = order.get("rule_snapshot") or current_config
    require(not conn.execute("SELECT 1 FROM settlements WHERE order_id=?", (order_id,)).fetchone(), "ALREADY_SETTLED", "订单已经结算，不能重新分账", 409)
    amount = order["paid_cents"]
    merchant = amount * config["merchant_bps"] // 10000
    referral = amount * config["referral_bps"] // 10000
    store_amount = amount * config["store_bps"] // 10000
    platform = amount - merchant - referral - store_amount
    require(sum(config[k] for k in ("merchant_bps", "platform_bps", "referral_bps", "store_bps")) == 10000, "RULES", "分账比例必须合计100%", 409)
    allocations = [["merchant", order["merchant_id"], merchant], ["platform", "platform", platform]]
    allocations.append(["referral" if order["referral_user_id"] else "unallocated_referral", order["referral_user_id"] or order_id, referral])
    allocations.append(["store" if order["store_id"] else "unallocated_store", order["store_id"] or order_id, store_amount])
    entries(conn, "settlement:" + order_id, order_id, [("escrow", order_id, -amount)] + allocations, "settlement", note)
    conn.execute("INSERT INTO settlements VALUES(?,?,?,0,?)", (order_id, serial(allocations), amount, db.now()))
    conn.execute("UPDATE orders SET status='completed',settled_at=?,received_at=?,completed_at=? WHERE id=?", (db.now(), db.now(), db.now(), order_id))
    from .profitsharing import enqueue
    enqueue(conn, get_order(conn, order_id))
    conn.execute("UPDATE gift_claims SET status='completed' WHERE order_id=?", (order_id,))


def request_refund(conn, user, order_id, payload):
    order = get_order(conn, order_id, lock=True)
    order_access(user, order, owner_only=True)
    existing = conn.execute("SELECT * FROM refunds WHERE order_id=?", (order_id,)).fetchone()
    require(not existing or existing["status"] == "rejected",
            "ORDER_STATE", "当前状态不能申请退款", 409)
    require(order["kind"] != "gift", "GIFT_REFUND", "赠品不产生现金退款；未发货可取消")
    if order["kind"] == "ticket":
        # Unredeemed tickets can be refunded. On approval they are voided and only their value is returned;
        # buckets already handed over are settled normally.
        require(order["status"] == "paid", "TICKET_REFUND_STATE", "水票已全部核销或订单不在可退款状态", 409)
        require(order["ticket"]["remaining"] > 0, "TICKET_REDEEMED", "没有可退款的未核销水票", 409)
        require(payload.get("type", "refund") == "refund", "TICKET_REFUND_TYPE", "水票订单只能申请普通退款")
    require(order["status"] in ("paid", "shipped", "delivering", "delivered", "completed"), "ORDER_STATE", "当前状态不能申请退款", 409)
    for media_id in payload.get("evidence_media_ids", []):
        require(isinstance(media_id, str), "EVIDENCE", "退款证据标识须为文本")
        require(conn.execute("SELECT 1 FROM media WHERE id=? AND user_id=?", (media_id, user["id"])).fetchone(), "MEDIA_OWNER", "退款证据必须属于本人", 403)
    refund_id = existing["id"] if existing else db.uid("rf_")
    if existing:
        conn.execute("UPDATE refunds SET reason=?,type=?,evidence_media_ids=?,status='requested',original_status=?,note='',created_at=?,decided_at=NULL WHERE id=?", (payload["reason"], payload["type"], serial(payload.get("evidence_media_ids", [])), order["status"], db.now(), refund_id))
    else:
        conn.execute("INSERT INTO refunds(id,order_id,reason,type,evidence_media_ids,original_status,original_total_cents,created_at) VALUES(?,?,?,?,?,?,?,?)", (refund_id, order_id, payload["reason"], payload["type"], serial(payload.get("evidence_media_ids", [])), order["status"], order["paid_cents"], db.now()))
    conn.execute("UPDATE orders SET status='refund_pending',refund_id=? WHERE id=?", (refund_id, order_id))
    db.audit(conn, user, "refund.request", "refund", refund_id)
    return dict(conn.execute("SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone())


def approved_refund(conn, refund_id, *, lock=False):
    row = conn.execute("SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone()
    require(row, "NOT_FOUND", "退款不存在", 404)
    order = get_order(conn, row["order_id"], lock=lock)
    if lock:
        row = conn.execute(db.for_update("SELECT * FROM refunds WHERE id=?", conn), (refund_id,)).fetchone()
    result = dict(row)
    result["order"] = order
    result["amount_cents"] = refund_amount_cents(conn, row)
    config = result["order"].get("rule_snapshot") or db.settings(conn)
    result["expected_compensation_cents"] = row["original_total_cents"] * config["counterfeit_multiplier"] if row["type"] == "counterfeit" else 0
    return result


def decide_refund(conn, user, refund_id, payload):
    auth.require_role(user, "admin")
    refund = approved_refund(conn, refund_id, lock=True)
    approve = v.boolean(payload, "approve", default=None)
    if refund["status"] in ("approved", "refunded", "processing"):
        require(approve, "REFUND_STATE", "退款已审批不可再次拒绝", 409)
        return refund
    require(refund["status"] == "requested", "REFUND_STATE", "退款不在待审批状态", 409)
    order = refund["order"]
    if not approve:
        conn.execute("UPDATE refunds SET status='rejected',note=?,decided_at=? WHERE id=?", (payload.get("note", ""), db.now(), refund_id))
        conn.execute("UPDATE orders SET status=? WHERE id=?", (refund["original_status"], order["id"]))
    else:
        compensation = payload.get("approved_compensation_cents", 0) or 0
        require(type(compensation) is int and 0 <= compensation <= 100000000000, "COMPENSATION", "赔偿金额无效")
        require(refund["type"] == "counterfeit" or compensation == 0, "COMPENSATION", "普通退款不能自动变为赔付")
        if refund["type"] == "counterfeit":
            require(compensation <= refund["expected_compensation_cents"], "COMPENSATION", "批准赔偿不得超过订单快照规则；超限须走独立规则确认流程")
            require(compensation == refund["expected_compensation_cents"] or bool(payload.get("note", "").strip()), "COMPENSATION_REASON", "偏离约定赔偿金额须填写审批理由")
        require(compensation == 0 or auth.development() or db.settings(conn)["rules_confirmed"], "RULES_UNCONFIRMED", "赔偿规则尚未确认", 409)
        conn.execute("UPDATE refunds SET status='approved',approved_compensation_cents=?,note=?,decided_at=? WHERE id=?", (compensation, payload.get("note", ""), db.now(), refund_id))
        if order["kind"] == "ticket":
            void_tickets(conn, order, refund_id)
        amount = refund_amount_cents(conn, {"id": refund_id, "order_id": order["id"], "original_total_cents": refund["original_total_cents"]})
        queue_outbox(conn, "refund", refund_id, {"refund_id": refund_id, "order_id": order["id"], "amount_cents": amount, "paid_reference": order["paid_reference"]})
        if compensation:
            db.insert_if_absent(conn, "compensations", ("id", "refund_id", "amount_cents", "status", "created_at"),
                                (db.uid("comp_"), refund_id, compensation, "pending_payment", db.now()), ("refund_id",))
            queue_outbox(conn, "compensation", refund_id, {"refund_id": refund_id, "amount_cents": compensation, "user_id": order["user_id"]})
        # Approved refunds of simulated payments complete at once (no money moved). Real channels
        # (WeChat Pay, Alipay) go through the outbox; the decision route submits them right away.
        provider = order["payment_provider"]
        if (provider == "sandbox" and auth.development()) or provider in paymodes.SIMULATED_PROVIDERS:
            from .profitsharing import refund_guard
            refund_guard(conn, order["id"])
            mark_refunded(conn, refund_id, ("sandbox-refund:" if provider == "sandbox" else "sim-refund:") + refund_id)
    db.audit(conn, user, "refund.approve" if approve else "refund.reject", "refund", refund_id, {"note": payload.get("note", "")})
    return approved_refund(conn, refund_id)


def queue_outbox(conn, operation, entity_id, payload):
    db.insert_if_absent(conn, "outbox", ("id", "operation", "entity_id", "payload", "status", "created_at"),
                        (db.uid("out_"), operation, entity_id, serial(payload), "pending", db.now()), ("operation", "entity_id"))


def mark_refunded(conn, refund_id, provider_reference):
    refund = approved_refund(conn, refund_id, lock=True)
    if refund["status"] == "refunded":
        require(refund["provider_reference"] == provider_reference, "REFUND_CONFLICT", "退款回调流水不一致", 409)
        return refund
    require(refund["status"] in ("approved", "processing"), "REFUND_STATE", "退款尚未获批准", 409)
    order = refund["order"]
    void = conn.execute("SELECT * FROM ticket_voids WHERE order_id=? AND refund_id=?", (order["id"], refund_id)).fetchone()
    if void and void["consumed_cents"] > 0:
        _settle_redeemed_and_refund_voided(conn, order, dict(void))
    else:
        original = conn.execute("SELECT * FROM settlements WHERE order_id=?", (order["id"],)).fetchone()
        if original:
            require(not original["reversed"], "REFUND_STATE", "原分账已冲正", 409)
            allocations = json.loads(original["allocations"])
            # Reverse every original beneficiary, preserving exact integer cents and the original rule snapshot.
            reversal = [(a[0], a[1], -a[2]) for a in allocations] + [("external", order["payment_provider"], order["paid_cents"])]
            entries(conn, "refund:" + order["id"], order["id"], reversal, "refund", "原实付退款及原分配冲正")
            conn.execute("UPDATE settlements SET reversed=1 WHERE order_id=?", (order["id"],))
        else:
            entries(conn, "refund:" + order["id"], order["id"], [("escrow", order["id"], -order["paid_cents"]), ("external", order["payment_provider"], order["paid_cents"])], "refund")
        # Restock only goods that have not left fulfillment, avoiding inventing returned physical goods.
        if refund["original_status"] == "paid":
            _restore(conn, order, {"id": order["user_id"]})
        if refund["original_status"] != "cancelled":
            for item in sorted(order["items"], key=lambda item: item["product_id"]):
                conn.execute("UPDATE products SET sales_count=sales_count-? WHERE id=?", (item["quantity"], item["product_id"]))
    conn.execute("UPDATE refunds SET status='refunded',provider_reference=? WHERE id=?", (provider_reference, refund_id))
    conn.execute("UPDATE orders SET status='refunded' WHERE id=?", (order["id"],))
    conn.execute("UPDATE outbox SET status='completed' WHERE operation='refund' AND entity_id=?", (refund_id,))
    db.audit(conn, None, "refund.confirmed", "refund", refund_id, {"provider_reference": provider_reference})
    return approved_refund(conn, refund_id)


def void_tickets(conn, order, refund_id):
    """Refund approved for a ticket order: every unredeemed ticket is voided and only its value is refunded."""
    items = order["items"]
    quantity = sum(int(x["quantity"]) for x in items)
    redeemed = conn.execute("SELECT COALESCE(SUM(quantity),0) FROM ticket_redemptions WHERE order_id=?", (order["id"],)).fetchone()[0]
    voided = quantity - redeemed
    require(voided > 0, "TICKET_REDEEMED", "水票已全部核销，不能退款", 409)
    paid = order["paid_cents"]
    if not redeemed:
        refund_cents = paid
    elif len(items) == 1:
        refund_cents = min(paid, int(items[0]["price_cents"]) * voided)
    else:
        refund_cents = paid * voided // quantity
    db.insert_if_absent(conn, "ticket_voids", ("order_id", "refund_id", "voided_quantity", "redeemed_quantity", "refund_cents", "consumed_cents", "created_at"),
                        (order["id"], refund_id, voided, redeemed, refund_cents, paid - refund_cents, db.now()), ("order_id",))
    db.audit(conn, None, "ticket.void", "order", order["id"], {"refund_id": refund_id, "voided": voided, "redeemed": redeemed, "refund_cents": refund_cents})


def _settle_redeemed_and_refund_voided(conn, order, void):
    """Partly used ticket order: settle the redeemed buckets once and refund the voided tickets."""
    order_id, consumed, refunded = order["id"], void["consumed_cents"], void["refund_cents"]
    require(consumed + refunded == order["paid_cents"], "LEDGER_BALANCE", "水票退款金额与实付不一致", 500)
    require(not conn.execute("SELECT 1 FROM settlements WHERE order_id=?", (order_id,)).fetchone(), "ALREADY_SETTLED", "订单已经结算，不能重新分账", 409)
    config = order.get("rule_snapshot") or db.settings(conn)
    merchant = consumed * config["merchant_bps"] // 10000
    referral = consumed * config["referral_bps"] // 10000
    store_amount = consumed * config["store_bps"] // 10000
    allocations = [["merchant", order["merchant_id"], merchant], ["platform", "platform", consumed - merchant - referral - store_amount],
                   ["referral" if order["referral_user_id"] else "unallocated_referral", order["referral_user_id"] or order_id, referral],
                   ["store" if order["store_id"] else "unallocated_store", order["store_id"] or order_id, store_amount]]
    entries(conn, "settlement:" + order_id, order_id, [("escrow", order_id, -consumed)] + allocations, "settlement", "水票部分核销：已核销部分结算")
    conn.execute("INSERT INTO settlements VALUES(?,?,?,0,?)", (order_id, serial(allocations), consumed, db.now()))
    entries(conn, "refund:" + order_id, order_id, [("escrow", order_id, -refunded), ("external", order["payment_provider"], refunded)], "refund", "未核销水票退款并作废")
    items = order["items"]
    if len(items) == 1:
        inventory_delta(conn, items[0]["product_id"], void["voided_quantity"], "退款作废水票恢复库存", {"id": order["user_id"]}, order_id)
        conn.execute("UPDATE products SET sales_count=sales_count-? WHERE id=?", (void["voided_quantity"], items[0]["product_id"]))


def water_progress(conn, user_id):
    quantity = 0
    for row in conn.execute("SELECT items FROM orders WHERE user_id=? AND kind='water' AND status='completed' AND paid_cents>0", (user_id,)):
        quantity += sum(x["quantity"] for x in json.loads(row["items"]))
    # Prepaid tickets count once the bucket is actually handed over (redeemed).
    quantity += conn.execute("SELECT COALESCE(SUM(t.quantity),0) FROM ticket_redemptions t JOIN orders o ON o.id=t.order_id WHERE t.user_id=? AND o.kind='ticket' AND o.paid_cents>0 AND o.status IN ('paid','completed','refunded')", (user_id,)).fetchone()[0]
    earned = quantity // db.settings(conn)["water_gift_every"]
    claimed = conn.execute("SELECT COALESCE(SUM(quantity),0) FROM gift_claims WHERE user_id=? AND status!='cancelled'", (user_id,)).fetchone()[0]
    return {"paid_completed_quantity": quantity, "earned_gifts": earned, "claimed_gifts": claimed, "available_gifts": max(0, earned - claimed), "gift_debt": max(0, claimed - earned)}


def redeem_water(conn, user, payload):
    cached, digest = idem_read(conn, "redeem", user["id"], payload["idempotency_key"], payload)
    if cached is not None:
        return cached
    require(water_progress(conn, user["id"])["available_gifts"] > 0, "NO_GIFT", "未满十个已付款且已完成桶，暂无可兑换权益", 409)
    address = conn.execute("SELECT city_id FROM addresses WHERE id=? AND user_id=? AND active=1", (payload["address_id"], user["id"])).fetchone()
    require(address, "ADDRESS", "请使用本人有效地址", 403)
    product = conn.execute("SELECT p.id FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.kind='water' AND p.status='approved' AND p.city_id=? AND p.stock>0 AND m.status='approved' ORDER BY p.id LIMIT 1", (address["city_id"],)).fetchone()
    require(product, "OUT_OF_STOCK", "当前城市无可兑换赠水库存", 409)
    result = create_orders(conn, user, {**payload, "items": [{"product_id": product["id"], "quantity": 1}]}, kind="gift", gift=True)
    order = result["orders"][0]
    idem_save(conn, "redeem", user["id"], payload["idempotency_key"], digest, order)
    return order


def ticket_summary(conn, user_id, store_id=None):
    """Remaining prepaid water tickets per store (tickets are redeemed at the store of the purchase address)."""
    stores = {}
    orders = []
    args = [user_id] + ([store_id] if store_id else [])
    for row in conn.execute("SELECT o.*,s.name AS store_name FROM orders o JOIN stores s ON s.id=o.store_id WHERE o.user_id=? AND o.kind='ticket' AND o.status='paid'" + (" AND o.store_id=?" if store_id else "") + " ORDER BY o.paid_at,o.id", args):
        order = dict(row)
        balance = ticket_balance(conn, order)
        if balance["remaining"] <= 0:
            continue
        entry = stores.setdefault(order["store_id"], {"store_id": order["store_id"], "store_name": order["store_name"], "remaining": 0})
        entry["remaining"] += balance["remaining"]
        orders.append({"order_id": order["id"], "number": order["number"], "store_id": order["store_id"], "paid_at": order["paid_at"], **balance})
    return {"total": sum(x["remaining"] for x in stores.values()), "stores": list(stores.values()), "orders": orders}


TICKET_STAFF_ROLES = ("store", "rider")


def staff_ticket_scope(staff):
    """Which prepaid tickets a staff member may redeem: a store its own, a rider any store in the rider's city."""
    require(staff["role"] in TICKET_STAFF_ROLES, "TICKET_STAFF", "水票只能由门店或送水员扫码核销", 403)
    if staff["role"] == "store":
        require(staff.get("store_id"), "TICKET_STAFF", "门店账号未绑定门店", 403)
        return " AND o.store_id=?", [staff["store_id"]]
    require(staff.get("city_id"), "TICKET_STAFF", "送水员账号未设置城市", 403)
    return " AND o.city_id=?", [staff["city_id"]]


def redeemable_tickets(conn, holder_id, staff, *, lock=False):
    """Paid ticket orders of one customer that this staff member may redeem, oldest first."""
    clause, args = staff_ticket_scope(staff)
    sql = ("SELECT o.* FROM orders o JOIN stores s ON s.id=o.store_id WHERE o.user_id=? AND o.kind='ticket' "
           "AND o.status='paid' AND s.active=1" + clause + " ORDER BY o.paid_at,o.id")
    usable = []
    for row in conn.execute(db.for_update(sql, conn) if lock else sql, [holder_id] + args).fetchall():
        order = dict(row)
        balance = ticket_balance(conn, order)
        if balance["remaining"] > 0:
            usable.append((order, balance["remaining"]))
    return usable


def staff_redeem_tickets(conn, staff, holder_id, payload, customer=None):
    """A store or rider redeems a customer's prepaid tickets after scanning the customer's code.

    Each ticket order is settled once, when its last ticket is redeemed, so the
    escrow -> 80/5/15 settlement stays unique per order.
    """
    cached, digest = idem_read(conn, "staff_ticket_redeem", staff["id"], payload["idempotency_key"], payload)
    if cached is not None:
        return cached
    quantity = payload["quantity"]
    require(type(quantity) is int and 1 <= quantity <= 100, "QUANTITY", "核销数量须为1至100的整数")
    require(holder_id != staff["id"], "TICKET_SELF", "不能核销自己的水票", 403)
    usable = redeemable_tickets(conn, holder_id, staff, lock=True)
    available = sum(x[1] for x in usable)
    require(available >= quantity, "NO_TICKETS", "该客户在您可核销范围内的水票不足（剩余 %d 张）" % available, 409)
    batch_id = db.uid("tb_")
    left = quantity
    lines = []
    for order, remaining in usable:
        if not left:
            break
        take = min(left, remaining)
        conn.execute("INSERT INTO ticket_redemptions VALUES(?,?,?,?,?,?,?)", (db.uid("tr_"), batch_id, order["id"], holder_id, order["store_id"], take, db.now()))
        lines.append({"order_id": order["id"], "number": order["number"], "store_id": order["store_id"], "quantity": take})
        left -= take
        if take == remaining:
            settle_order(conn, staff, get_order(conn, order["id"]), "水票全部核销；缺失受益人金额列待分配")
    conn.execute("INSERT INTO ticket_redemption_staff VALUES(?,?,?,?)", (batch_id, staff["id"], staff["role"], db.now()))
    db.audit(conn, staff, "ticket.redeem", "user", holder_id, {"batch_id": batch_id, "quantity": quantity, "orders": [x["order_id"] for x in lines]})
    remaining_after = sum(x[1] for x in redeemable_tickets(conn, holder_id, staff))
    result = {"batch_id": batch_id, "quantity": quantity, "lines": lines, "remaining": remaining_after,
              "total_remaining": ticket_summary(conn, holder_id)["total"], "redeemed_at": db.now(),
              "staff": {"id": staff["id"], "role": staff["role"], "name": staff.get("name", "")}, "customer": customer}
    idem_save(conn, "staff_ticket_redeem", staff["id"], payload["idempotency_key"], digest, result)
    return result


def finance_summary(conn, user):
    owner_type, owner_id = auth.owner(user)
    balance = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type=? AND owner_id=?", (owner_type, owner_id)).fetchone()[0]
    held = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE owner_type=? AND owner_id=? AND status IN ('requested','approved','processing')", (owner_type, owner_id)).fetchone()[0]
    held += conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM profitsharing_lines WHERE owner_type=? AND owner_id=? AND status='pending'", (owner_type, owner_id)).fetchone()[0]
    paid = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE owner_type=? AND owner_id=? AND status='paid'", (owner_type, owner_id)).fetchone()[0]
    # D09: merchant/store accounts accrue referral commissions under
    # ("referral", <user id>); include them in their own finance view.
    if user["role"] in ("merchant", "store"):
        referral_balance = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='referral' AND owner_id=?", (user["id"],)).fetchone()[0]
        referral_held = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE owner_type='referral' AND owner_id=? AND status IN ('requested','approved','processing')", (user["id"],)).fetchone()[0]
        referral_held += conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM profitsharing_lines WHERE owner_type='referral' AND owner_id=? AND status='pending'", (user["id"],)).fetchone()[0]
        referral_paid = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE owner_type='referral' AND owner_id=? AND status='paid'", (user["id"],)).fetchone()[0]
        balance += referral_balance
        held += referral_held
        paid += referral_paid
    return {"balance_cents": balance, "held_cents": held, "available_cents": max(0, balance - held), "debt_cents": max(0, -balance), "paid_out_cents": paid, "owner_type": owner_type, "owner_id": owner_id}


def withdraw(conn, user, payload):
    require(user["role"] in ("merchant", "store") or user.get("tier") is not None, "FORBIDDEN", "当前账号无收益提现权限", 403)
    cached, digest = idem_read(conn, "withdraw", user["id"], payload["idempotency_key"], payload)
    if cached:
        return cached
    amount = payload["amount_cents"]
    require(type(amount) is int and amount > 0, "AMOUNT", "提现金额须为正整数分")
    lock_funds(conn, *auth.owner(user), user["id"])
    balance = finance_summary(conn, user)
    require(amount <= balance["available_cents"], "INSUFFICIENT_FUNDS", "可提现余额不足", 409)
    withdrawal_id = db.uid("wd_")
    conn.execute("INSERT INTO withdrawals(id,user_id,owner_type,owner_id,amount_cents,created_at) VALUES(?,?,?,?,?,?)", (withdrawal_id, user["id"], balance["owner_type"], balance["owner_id"], amount, db.now()))
    result = dict(conn.execute("SELECT * FROM withdrawals WHERE id=?", (withdrawal_id,)).fetchone())
    idem_save(conn, "withdraw", user["id"], payload["idempotency_key"], digest, result)
    db.audit(conn, user, "withdrawal.request", "withdrawal", withdrawal_id, {"amount_cents": amount})
    return result


def withdrawal_debit_owner(conn, withdrawal):
    """D09: merchant/store withdrawals may draw on their referral commission balance.

    Returns the allocations to debit when the payout settles: primary owner first,
    referral commission second. Kept symmetric so ledgers stay non-negative.
    """
    primary = (withdrawal["owner_type"], withdrawal["owner_id"])
    if withdrawal["owner_type"] not in ("merchant", "store"):
        return [(primary[0], primary[1], -withdrawal["amount_cents"])]
    user_id = withdrawal["user_id"]
    primary_balance = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type=? AND owner_id=?", primary).fetchone()[0]
    from_primary = min(max(0, primary_balance), withdrawal["amount_cents"])
    rest = withdrawal["amount_cents"] - from_primary
    allocations = [(primary[0], primary[1], -from_primary)] if from_primary else []
    if rest:
        allocations.append(("referral", user_id, -rest))
    return allocations


def lock_funds(conn, owner_type, owner_id, user_id):
    keys = [f"funds:{owner_type}:{owner_id}"]
    if owner_type in ("merchant", "store"):
        keys.append(f"funds:referral:{user_id}")
    db.lock(conn, *keys)


def mark_withdrawal_paid(conn, withdrawal_id, provider_reference):
    row = conn.execute(db.for_update("SELECT * FROM withdrawals WHERE id=?", conn), (withdrawal_id,)).fetchone()
    require(row, "NOT_FOUND", "提现不存在", 404)
    lock_funds(conn, row["owner_type"], row["owner_id"], row["user_id"])
    if row["status"] == "paid":
        require(row["paid_reference"] == provider_reference, "PAYMENT_CONFLICT", "出款流水不一致", 409)
        return dict(row)
    require(row["status"] in ("approved", "processing"), "WITHDRAWAL_STATE", "提现尚未批准", 409)
    # D09: debit the primary owner and (for merchant/store) referral commissions.
    debits = withdrawal_debit_owner(conn, row)
    allocations = [(kind, owner, delta) for kind, owner, delta in debits]
    allocations.append(("external", "withdrawal", row["amount_cents"]))
    entries(conn, "withdrawal:" + withdrawal_id, None, allocations, "withdrawal")
    conn.execute("UPDATE withdrawals SET status='paid',paid_reference=? WHERE id=?", (provider_reference, withdrawal_id))
    conn.execute("UPDATE outbox SET status='completed' WHERE operation='withdrawal' AND entity_id=?", (withdrawal_id,))
    return dict(conn.execute("SELECT * FROM withdrawals WHERE id=?", (withdrawal_id,)).fetchone())
