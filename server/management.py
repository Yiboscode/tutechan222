"""Role-scoped management, fulfillment, marketing qualifications and reporting."""
import json
import re
from fastapi import APIRouter, Depends, Query
from . import auth, catalog, commerce, db, media, validation as v
from .errors import require

router = APIRouter()
result, paged = catalog.result, catalog.paged


def admin(user):
    auth.require_role(user, "admin")


def merchant(user):
    auth.require_role(user, "merchant")


def entity(row):
    value = dict(row)
    if "profile" in value:
        profile = json.loads(value.pop("profile"))
        value = {**profile, **value}
    for key in ("allocations", "details", "evidence_media_ids", "payload"):
        if key in value and isinstance(value[key], str):
            value[key] = json.loads(value[key])
    return value


def product_save(conn, user, body, product_id=None):
    merchant(user)
    allowed = {"name", "category", "city_id", "kind", "price_cents", "description", "image_ids", "video_id"}
    v.allowed(body, allowed | ({"stock"} if not product_id else set()))
    old = conn.execute(db.for_update("SELECT * FROM products WHERE id=? AND merchant_id=?", conn),
                       (product_id, user["merchant_id"])).fetchone() if product_id else None
    require(not product_id or old, "NOT_FOUND", "商品不存在或不属于当前供应商", 404)
    data = {**dict(old or {}), **body}
    data.setdefault("city_id", user["city_id"])
    auth.scope_city(user, data["city_id"])
    catalog.location_check(conn, data["city_id"])
    fields = {key: v.text(data, key, maximum=200 if key == "name" else 100) for key in ("name", "category", "city_id")}
    fields["price_cents"] = v.integer(data, "price_cents", minimum=1)
    fields["description"] = v.text(data, "description", default="", minimum=0, maximum=20000)
    fields["kind"] = data.get("kind", "goods")
    require(fields["kind"] in ("goods", "water"), "PRODUCT_KIND", "商品类型无效")
    images = body.get("image_ids", json.loads(old["images"]) if old else [])
    video_id = data.get("video_id") or None
    require(video_id is None or isinstance(video_id, str), "MEDIA", "视频标识须为文本")
    media.validate_product_media(conn, user, images, video_id)
    fields.update(images=commerce.serial(images), video_id=video_id, status="pending", updated_at=db.now())
    if product_id:
        conn.execute("UPDATE products SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?", (*fields.values(), product_id))
    else:
        product_id = db.uid("p_")
        conn.execute("INSERT INTO products(id,merchant_id,stock,created_at," + ",".join(fields) + ") VALUES(" + ",".join("?" for _ in range(len(fields) + 4)) + ")", (product_id, user["merchant_id"], 0, db.now(), *fields.values()))
        quantity = v.integer(body, "stock", default=0, maximum=1000000)
        if quantity:
            commerce.inventory_delta(conn, product_id, quantity, "新建商品初始入库", user)
    db.audit(conn, user, "product.update" if old else "product.create", "product", product_id)
    return catalog.product_view(conn, conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone())


@router.get("/merchant/products")
def merchant_products(q: str = Query("", max_length=100), status: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), user=Depends(auth.current_user)):
    merchant(user)
    with db.reading() as conn:
        args = (user["merchant_id"], "%" + q + "%", status, status)
        clause = "merchant_id=? AND name LIKE ? AND (?='' OR status=?)"
        total = conn.execute("SELECT count(*) FROM products WHERE " + clause, args).fetchone()[0]
        selected = conn.execute("SELECT * FROM products WHERE " + clause + " ORDER BY created_at DESC,id LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size)).fetchall()
        return paged(catalog.product_views(conn, selected), total, page, page_size)


@router.post("/merchant/products")
def merchant_product_create(body: dict, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(product_save(conn, user, body))


@router.patch("/merchant/products/{product_id}")
def merchant_product_update(product_id: str, body: dict, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(product_save(conn, user, body, product_id))


@router.post("/merchant/products/{product_id}/inventory")
def inventory(product_id: str, body: dict, user=Depends(auth.current_user)):
    merchant(user)
    delta = v.integer(body, "delta", minimum=-1000000, maximum=1000000)
    reason = v.text(body, "reason", maximum=500)
    key = v.text(body, "idempotency_key", minimum=8, maximum=128)
    with db.transaction() as conn:
        require(conn.execute("SELECT 1 FROM products WHERE id=? AND merchant_id=?", (product_id, user["merchant_id"])).fetchone(), "FORBIDDEN", "无权调整此商品库存", 403)
        payload = {**body, "product_id": product_id}
        cached, digest = commerce.idem_read(conn, "inventory", user["id"], key, payload)
        if cached:
            return result(cached)
        commerce.inventory_delta(conn, product_id, delta, reason, user)
        output = catalog.product_view(conn, conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone())
        commerce.idem_save(conn, "inventory", user["id"], key, digest, output)
        db.audit(conn, user, "inventory.adjust", "product", product_id, {"delta": delta, "reason": reason})
        return result(output)


@router.get("/merchant/inventory")
def inventory_list(user=Depends(auth.current_user)):
    merchant(user)
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT i.*,p.name AS product_name FROM inventory i JOIN products p ON p.id=i.product_id WHERE p.merchant_id=? ORDER BY i.created_at DESC,i.id LIMIT 500", (user["merchant_id"],)))


@router.get("/merchant/orders")
def merchant_orders(status: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), user=Depends(auth.current_user)):
    merchant(user)
    return catalog.orders(status=status, kind="", page=page, page_size=page_size, user=user)


@router.post("/merchant/orders/{order_id}/ship")
def ship(order_id: str, body: dict, user=Depends(auth.current_user)):
    merchant(user)
    carrier = v.text(body, "carrier_code", maximum=40).lower()
    carrier = {"sf": "shunfeng", "yd": "yunda", "zto": "zhongtong"}.get(carrier, carrier)
    require(re.fullmatch(r"[a-z0-9]{1,40}", carrier), "CARRIER", "请填写承运商小写接口代码，如ems、youzhengguonei")
    tracking = v.text(body, "tracking_no", default="", minimum=0, maximum=32)
    if carrier == "community":
        require(not tracking, "TRACKING", "社区配送无需承运快递单号")
    else:
        require(re.fullmatch(r"[A-Za-z0-9-]{6,32}", tracking), "TRACKING", "请输入6至32位有效承运单号")
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        require(order["merchant_id"] == user["merchant_id"], "FORBIDDEN", "订单不属于当前供应商", 403)
        require(order["kind"] != "ticket", "ORDER_KIND", "线上水票在门店核销，无需发货", 409)
        if carrier == "community":
            community_store(conn, order)
        if order["status"] == "shipped" and order["tracking_no"] == tracking and order["carrier_code"] == carrier:
            return result(order)
        require(order["status"] == "paid", "ORDER_STATE", "订单尚未付款或已发货/退款", 409)
        conn.execute("UPDATE orders SET status='shipped',tracking_no=?,carrier_code=? WHERE id=?", (tracking, carrier, order_id))
        note = "商家确认已交付社区配送，等待本城配送员接单" if carrier == "community" else "商家录入承运单号；外部轨迹以物流服务返回为准"
        conn.execute("INSERT INTO delivery_events VALUES(?,?,?,?,?,?)", (db.uid("de_"), order_id, user["id"], "shipped", note, db.now()))
        db.audit(conn, user, "order.ship", "order", order_id, {"carrier_code": carrier, "tracking_no": tracking})
        return result(commerce.get_order(conn, order_id))


@router.get("/merchant/profile")
def merchant_profile(user=Depends(auth.current_user)):
    merchant(user)
    with db.reading() as conn:
        return result({**entity(conn.execute("SELECT * FROM merchants WHERE id=?", (user["merchant_id"],)).fetchone()), "phone": user["phone"]})


@router.patch("/merchant/profile")
def merchant_profile_update(body: dict, user=Depends(auth.current_user)):
    merchant(user)
    v.allowed(body, {"name", "source", "phone", "shipping_policy", "service", "guarantee", "description"})
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM merchants WHERE id=?", conn), (user["merchant_id"],)).fetchone()
        profile = json.loads(row["profile"])
        for key in body:
            value = v.text(body, key, minimum=0, maximum=2000)
            if key == "phone":
                if value:
                    conn.execute("UPDATE users SET phone=? WHERE id=?", (v.phone(body), user["id"]))
            elif key in ("name", "source"):
                require(key != "name" or value, "NAME", "店名不能为空")
                conn.execute("UPDATE merchants SET " + key + "=? WHERE id=?", (value, user["merchant_id"]))
            else:
                profile[key] = value
        conn.execute("UPDATE merchants SET profile=? WHERE id=?", (commerce.serial(profile), user["merchant_id"]))
        db.audit(conn, user, "merchant.profile", "merchant", user["merchant_id"])
        return result(entity(conn.execute("SELECT * FROM merchants WHERE id=?", (user["merchant_id"],)).fetchone()))


@router.get("/merchant/reviews")
def merchant_reviews(user=Depends(auth.current_user)):
    merchant(user)
    with db.reading() as conn:
        rows_ = conn.execute("SELECT id,review,items FROM orders WHERE merchant_id=? AND review IS NOT NULL ORDER BY created_at DESC", (user["merchant_id"],)).fetchall()
        output = []
        for row in rows_:
            # D29: include product names so merchants know what was reviewed.
            items = {x["product_id"]: x["name"] for x in json.loads(row["items"] or "[]")}
            output.append({**json.loads(row["review"]), "order_id": row["id"], "product_names": list(items.values())})
        return paged(output)


@router.get("/merchant/overview")
def merchant_overview(user=Depends(auth.current_user)):
    merchant(user)
    with db.reading() as conn:
        data = commerce.finance_summary(conn, user)
        data.update(order_count=conn.execute("SELECT count(*) FROM orders WHERE merchant_id=?", (user["merchant_id"],)).fetchone()[0], pending_orders=conn.execute("SELECT count(*) FROM orders WHERE merchant_id=? AND status='paid'", (user["merchant_id"],)).fetchone()[0], product_count=conn.execute("SELECT count(*) FROM products WHERE merchant_id=?", (user["merchant_id"],)).fetchone()[0], revenue_cents=conn.execute("SELECT COALESCE(SUM(total_cents),0) FROM orders WHERE merchant_id=? AND status='completed'", (user["merchant_id"],)).fetchone()[0])
        return result(data)


@router.get("/finance/summary")
@router.get("/merchant/earnings")
@router.get("/store/earnings")
def finance_summary(user=Depends(auth.current_user)):
    with db.reading() as conn:
        return result(commerce.finance_summary(conn, user))


@router.get("/finance/ledgers")
def finance_ledgers(user=Depends(auth.current_user)):
    with db.reading() as conn:
        kind, owner = auth.owner(user)
        return paged([{**x, "status": "posted"} for x in db.rows(conn, "SELECT * FROM ledgers WHERE owner_type=? AND owner_id=? ORDER BY created_at DESC,id LIMIT 500", (kind, owner))])


@router.get("/finance/withdrawals")
def finance_withdrawals(user=Depends(auth.current_user)):
    # D23: users can see their own withdrawal requests and rejection notes.
    kind, owner = auth.owner(user)
    with db.reading() as conn:
        # Merchant/store accounts may also hold referral commission withdrawals.
        user_id = user["id"]
        rows = db.rows(conn, "SELECT * FROM withdrawals WHERE (owner_type=? AND owner_id=?) OR (owner_type='referral' AND owner_id=?) ORDER BY created_at DESC, id LIMIT 200",
                       (kind, owner, user_id))
    return result([{**dict(row), "note": row["note"] or ""} for row in rows])


@router.post("/finance/withdrawals")
def withdraw(body: dict, user=Depends(auth.current_user)):
    payload = {"amount_cents": v.integer(body, "amount_cents", minimum=1), "idempotency_key": v.text(body, "idempotency_key", minimum=8, maximum=128)}
    with db.transaction() as conn:
        return result(commerce.withdraw(conn, user, payload))


def subject_funds(conn, owner_type, owner_id, user_id):
    """One merged balance for every withdrawal check (request, approval, payout).

    Merchant/store accounts may also hold referral commissions under
    ("referral", <requesting user id>) (D09); both the approval and the manual
    payout must see the same merged figure, otherwise an approved withdrawal
    can never be paid out (R2-001).
    """
    def total(sql, args):
        return conn.execute(sql, args).fetchone()[0]
    owners = [(owner_type, owner_id)]
    if owner_type in ("merchant", "store"):
        owners.append(("referral", user_id))
    balance = held = 0
    for kind, owner in owners:
        balance += total("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type=? AND owner_id=?", (kind, owner))
        held += total("SELECT COALESCE(SUM(amount_cents),0) FROM withdrawals WHERE owner_type=? AND owner_id=? AND status IN ('requested','approved','processing')", (kind, owner))
        held += total("SELECT COALESCE(SUM(amount_cents),0) FROM profitsharing_lines WHERE owner_type=? AND owner_id=? AND status='pending'", (kind, owner))
    return balance, held


@router.post("/admin/withdrawals/{withdrawal_id}/decision")
def withdrawal_decision(withdrawal_id: str, body: dict, user=Depends(auth.current_user)):
    admin(user)
    note = v.text(body, "note", default="", minimum=0, maximum=2000)
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM withdrawals WHERE id=?", conn), (withdrawal_id,)).fetchone()
        require(row, "NOT_FOUND", "提现不存在", 404)
        approve = v.boolean(body, "approve", default=None)
        commerce.lock_funds(conn, row["owner_type"], row["owner_id"], row["user_id"])
        if row["status"] == ("approved" if approve else "rejected"):
            return result(dict(row))
        require(row["status"] == "requested", "WITHDRAWAL_STATE", "提现已处理", 409)
        # D09/R2-001: same merged balance as the request and the manual payout.
        owner_balance, held = subject_funds(conn, row["owner_type"], row["owner_id"], row["user_id"])
        require(not approve or owner_balance >= held, "INSUFFICIENT_FUNDS", "退款冲正后余额不足，请拒绝该申请并核对账目", 409)
        conn.execute("UPDATE withdrawals SET status=?,note=?,decided_at=? WHERE id=?", ("approved" if approve else "rejected", note, db.now(), withdrawal_id))
        if approve:
            require(auth.development() or db.settings(conn)["rules_confirmed"], "RULES_UNCONFIRMED", "分账/出款规则尚未确认", 409)
            conn.execute("INSERT INTO outbox VALUES(?,?,?,?,?,?)", (db.uid("out_"), "withdrawal", withdrawal_id, commerce.serial({"withdrawal_id": withdrawal_id, "amount_cents": row["amount_cents"]}), "pending", db.now()))
        db.audit(conn, user, "withdrawal.approve" if approve else "withdrawal.reject", "withdrawal", withdrawal_id, {"note": note})
        return result(dict(conn.execute("SELECT * FROM withdrawals WHERE id=?", (withdrawal_id,)).fetchone()))


def manual_proof(conn, user, body, kind, entity_id, amount):
    require(v.boolean(body, "confirm_manual"), "MANUAL_CONFIRM", "须明确确认已人工核对真实打款凭证")
    reference = v.text(body, "reference", minimum=6, maximum=128)
    proof = v.text(body, "proof_media_id")
    note = v.text(body, "note", minimum=5, maximum=2000)
    require(conn.execute("SELECT 1 FROM media WHERE id=? AND user_id=? AND kind='license'", (proof, user["id"])).fetchone(), "PAYMENT_PROOF", "请上传管理员本人私有凭证(kind=license)", 403)
    existing = conn.execute("SELECT * FROM manual_payments WHERE kind=? AND entity_id=?", (kind, entity_id)).fetchone()
    if existing:
        require(existing["reference"] == reference and existing["amount_cents"] == amount, "PAYMENT_CONFLICT", "该记录已登记其他打款流水", 409)
        return dict(existing)
    payment_id = db.uid("mp_")
    conn.execute("INSERT INTO manual_payments VALUES(?,?,?,?,?,?,?,?,?)", (payment_id, kind, entity_id, reference, proof, amount, note, user["id"], db.now()))
    db.audit(conn, user, "payment.confirmed_manual", kind, entity_id, {"reference": reference, "amount_cents": amount, "proof_media_id": proof, "note": note})
    return dict(conn.execute("SELECT * FROM manual_payments WHERE id=?", (payment_id,)).fetchone())


@router.post("/admin/withdrawals/{withdrawal_id}/manual-payment")
def withdrawal_manual_payment(withdrawal_id: str, body: dict, user=Depends(auth.current_user)):
    admin(user)
    with db.transaction() as conn:
        withdrawal = conn.execute(db.for_update("SELECT * FROM withdrawals WHERE id=?", conn), (withdrawal_id,)).fetchone()
        require(withdrawal, "NOT_FOUND", "提现不存在", 404)
        commerce.lock_funds(conn, withdrawal["owner_type"], withdrawal["owner_id"], withdrawal["user_id"])
        require(withdrawal["status"] in ("approved", "processing", "paid"), "WITHDRAWAL_STATE", "须先完成提现审核", 409)
        require(auth.development() or db.settings(conn)["rules_confirmed"], "RULES_UNCONFIRMED", "经营规则尚未确认", 409)
        # R2-001: merchant/store payouts may draw on referral commission (D09);
        # the payout check must use the same merged balance as the approval.
        balance, held = subject_funds(conn, withdrawal["owner_type"], withdrawal["owner_id"], withdrawal["user_id"])
        require(withdrawal["status"] == "paid" or balance >= held, "INSUFFICIENT_FUNDS", "冲正或自动分账冻结后余额不足，不能确认出款", 409)
        proof = manual_proof(conn, user, body, "withdrawal", withdrawal_id, withdrawal["amount_cents"])
        output = commerce.mark_withdrawal_paid(conn, withdrawal_id, "manual:" + proof["reference"])
        return result({**output, "payment_confirmation": "confirmed_manual", "manual_payment": proof})


@router.get("/admin/compensations")
def compensation_list(user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT c.*,r.order_id,r.reason,r.type FROM compensations c JOIN refunds r ON r.id=c.refund_id ORDER BY c.created_at DESC"))


@router.post("/admin/compensations/{compensation_id}/manual-payment")
def compensation_manual_payment(compensation_id: str, body: dict, user=Depends(auth.current_user)):
    auth.require_role(user, "admin")
    with db.transaction() as conn:
        compensation = conn.execute(db.for_update("SELECT c.*,r.order_id,r.status AS refund_status FROM compensations c JOIN refunds r ON r.id=c.refund_id WHERE c.id=?", conn), (compensation_id,)).fetchone()
        require(compensation, "NOT_FOUND", "赔偿记录不存在", 404)
        require(compensation["refund_status"] == "refunded", "REFUND_STATE", "须先完成原实付退款，再登记额外赔偿", 409)
        require(auth.development() or db.settings(conn)["rules_confirmed"], "RULES_UNCONFIRMED", "赔付规则尚未确认", 409)
        proof = manual_proof(conn, user, body, "compensation", compensation_id, compensation["amount_cents"])
        if compensation["status"] != "paid_manual":
            commerce.entries(conn, "compensation:" + compensation_id, compensation["order_id"], [("treasury", "compensation", -compensation["amount_cents"]), ("external", "customer_compensation", compensation["amount_cents"])], "compensation", "管理员核对真实线下赔款凭证")
            conn.execute("UPDATE compensations SET status='paid_manual' WHERE id=?", (compensation_id,))
            conn.execute("UPDATE outbox SET status='completed' WHERE operation='compensation' AND entity_id=?", (compensation["refund_id"],))
        return result({**dict(conn.execute("SELECT * FROM compensations WHERE id=?", (compensation_id,)).fetchone()), "payment_confirmation": "confirmed_manual", "manual_payment": proof})


def store_row(conn, user, *, lock=False):
    auth.require_role(user, "store")
    query = "SELECT * FROM stores WHERE id=? AND active=1"
    row = conn.execute(db.for_update(query, conn) if lock else query, (user["store_id"],)).fetchone()
    require(row, "STORE", "门店未开通", 403)
    return entity(row)


@router.get("/store/profile")
def store_profile(user=Depends(auth.current_user)):
    with db.reading() as conn:
        return result({**store_row(conn, user), "phone": user["phone"]})


@router.patch("/store/profile")
def store_profile_update(body: dict, user=Depends(auth.current_user)):
    v.allowed(body, {"name", "phone", "address", "description", "latitude", "longitude", "coord_system", "note", "service"})
    with db.transaction() as conn:
        store = store_row(conn, user, lock=True)
        if "name" in body:
            conn.execute("UPDATE stores SET name=? WHERE id=?", (v.text(body, "name"), store["id"]))
        if "phone" in body:
            conn.execute("UPDATE users SET phone=? WHERE id=?", (v.phone(body), user["id"]))
        if "latitude" in body or "longitude" in body:
            point = v.coordinates(body)
            system = body.get("coord_system")
            require(system in (None, "", "wgs84", "gcj02"), "COORD_SYSTEM", "坐标系只能是 wgs84 或 gcj02")
            conn.execute("UPDATE stores SET latitude=?,longitude=?,coord_system=? WHERE id=?", (point["latitude"], point["longitude"], system or None, store["id"]))
        profile = json.loads(conn.execute("SELECT profile FROM stores WHERE id=?", (store["id"],)).fetchone()[0])
        for key in ("note", "service", "address", "description"):
            if key in body:
                profile[key] = v.text(body, key, minimum=0, maximum=2000)
        conn.execute("UPDATE stores SET profile=? WHERE id=?", (commerce.serial(profile), store["id"]))
        db.audit(conn, user, "store.profile", "store", store["id"])
        return result(store_row(conn, user))


@router.get("/store/overview")
def store_overview(user=Depends(auth.current_user)):
    with db.reading() as conn:
        store = store_row(conn, user)
        count = conn.execute("SELECT count(*) FROM orders WHERE store_id=?", (store["id"],)).fetchone()[0]
        revenue = conn.execute("SELECT COALESCE(SUM(total_cents),0) FROM orders WHERE store_id=? AND status='completed'", (store["id"],)).fetchone()[0]
        summary = commerce.finance_summary(conn, user)
        return result({"store": store, "order_count": count, "revenue_cents": revenue, "commission_cents": summary["balance_cents"], "pending_orders": conn.execute("SELECT count(*) FROM orders WHERE store_id=? AND status IN ('paid','shipped','delivering')", (store["id"],)).fetchone()[0], **summary})


@router.get("/store/orders")
def store_orders(status: str = "", page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), user=Depends(auth.current_user)):
    auth.require_role(user, "store")
    output = catalog.orders(status=status, kind="", page=page, page_size=page_size, user=user)
    with db.reading() as conn:
        for order in output["data"]["items"]:
            order["followups"] = db.rows(conn, "SELECT id,note,created_at FROM followups WHERE order_id=? ORDER BY created_at,id", (order["id"],))
    return output


def community_store(conn, order):
    require(order["store_id"] and conn.execute("SELECT 1 FROM stores s JOIN communities c ON c.id=s.community_id JOIN cities city ON city.id=s.city_id WHERE s.id=? AND s.active=1 AND c.active=1 AND city.active=1 AND s.city_id=? AND s.community_id=?", (order["store_id"], order["city_id"], order["address"].get("community_id"))).fetchone(), "COMMUNITY_STORE", "社区配送须关联当前地址所属的有效社区门店", 409)


@router.post("/store/orders/{order_id}/dispatch")
def store_dispatch(order_id: str, user=Depends(auth.current_user)):
    auth.require_role(user, "store")
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        require(order["store_id"] == user["store_id"], "FORBIDDEN", "只能交付本门店订单", 403)
        require(order["kind"] in ("water", "gift"), "ORDER_KIND", "门店仅交付水和赠水订单", 409)
        community_store(conn, order)
        if order["status"] == "shipped" and order["carrier_code"] == "community":
            return result(catalog.order_view(order, user))
        require(order["status"] == "paid", "ORDER_STATE", "订单尚未付款或已交付/退款", 409)
        conn.execute("UPDATE orders SET status='shipped',carrier_code='community',tracking_no=NULL WHERE id=?", (order_id,))
        conn.execute("INSERT INTO delivery_events VALUES(?,?,?,?,?,?)", (db.uid("de_"), order_id, user["id"], "shipped", "门店确认已交付社区配送，等待本城配送员接单", db.now()))
        db.audit(conn, user, "store.dispatch", "order", order_id)
        return result(catalog.order_view(commerce.get_order(conn, order_id), user))


@router.get("/store/customers")
def store_customers(user=Depends(auth.current_user)):
    with db.reading() as conn:
        store_row(conn, user)
        data = db.rows(conn, "SELECT u.id AS user_id,u.name,u.phone,count(o.id) AS order_count FROM orders o JOIN users u ON u.id=o.user_id WHERE o.store_id=? GROUP BY u.id,u.name,u.phone", (user["store_id"],))
        for row in data:
            phone = row.pop("phone")
            row.update(phone_masked=(phone[:3] + "****" + phone[-4:]) if len(phone) >= 7 else "***", platform_owned=True)
        return paged(data)


@router.post("/store/orders/{order_id}/followups")
def followup(order_id: str, body: dict, user=Depends(auth.current_user)):
    auth.require_role(user, "store")
    note = v.text(body, "note", maximum=2000)
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id)
        require(order["store_id"] == user["store_id"], "FORBIDDEN", "无权跟进其他门店订单", 403)
        followup_id = db.uid("fu_")
        conn.execute("INSERT INTO followups VALUES(?,?,?,?,?)", (followup_id, order_id, user["id"], note, db.now()))
        db.audit(conn, user, "store.followup", "order", order_id, {"note": note})
        return result(dict(conn.execute("SELECT * FROM followups WHERE id=?", (followup_id,)).fetchone()))


@router.get("/delivery/tasks")
def delivery_tasks(status: str = "", user=Depends(auth.current_user)):
    auth.require_role(user, "rider")
    status = {"available": "shipped", "accepted": "delivering", "completed": "delivered"}.get(status, status)
    with db.reading() as conn:
        available = available_delivery(conn)
        ids = conn.execute(
            "SELECT o.id FROM orders o WHERE o.city_id=? AND (rider_id=? OR (" + available
            + ")) AND (?='' OR status=?) ORDER BY created_at DESC,id",
            (user["city_id"], user["id"], status, status),
        ).fetchall()
        output = []
        for row in ids:
            order = commerce.get_order(conn, row[0])
            if order["rider_id"] is None:
                address = order["address"]
                order["address"] = {key: address.get(key) for key in ("city_id", "community_id", "coord_system")}
                for key in ("latitude", "longitude"):
                    point = address.get(key)
                    order["address"][key] = round(point, 3) if point is not None else None
                order["user_id"] = None
            output.append(order)
        return paged(output)


@router.post("/delivery/tasks/{order_id}/accept")
def delivery_accept(order_id: str, user=Depends(auth.current_user)):
    auth.require_role(user, "rider")
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        auth.scope_city(user, order["city_id"])
        require(order["carrier_code"] == "community", "TASK_KIND", "该订单由承运快递配送，不属于社区配送任务", 409)
        community_store(conn, order)
        if order["rider_id"] == user["id"] and order["status"] == "delivering":
            return result(order)
        require(order["status"] == "shipped" and order["rider_id"] is None, "TASK_TAKEN", "任务已被接取或不在待配送状态", 409)
        conn.execute("UPDATE orders SET rider_id=?,status='delivering' WHERE id=?", (user["id"], order_id))
        conn.execute("INSERT INTO delivery_events VALUES(?,?,?,?,?,?)", (db.uid("de_"), order_id, user["id"], "accepted", "配送员已接单", db.now()))
        db.audit(conn, user, "delivery.accept", "order", order_id)
        return result(commerce.get_order(conn, order_id))


@router.post("/delivery/tasks/{order_id}/complete")
def delivery_complete(order_id: str, user=Depends(auth.current_user)):
    auth.require_role(user, "rider")
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        require(order["rider_id"] == user["id"], "FORBIDDEN", "只能完成本人接取的任务", 403)
        if order["status"] in ("delivered", "completed"):
            return result(order)
        require(order["status"] == "delivering", "ORDER_STATE", "任务不在配送中", 409)
        conn.execute("UPDATE orders SET status='delivered' WHERE id=?", (order_id,))
        conn.execute("INSERT INTO delivery_events VALUES(?,?,?,?,?,?)", (db.uid("de_"), order_id, user["id"], "delivered", "配送员确认送达，等待用户收货", db.now()))
        db.audit(conn, user, "delivery.complete", "order", order_id)
        return result(commerce.get_order(conn, order_id))


def available_delivery(conn):
    community_id = "json_extract(o.address,'$.community_id')"
    if db.is_mysql(conn):
        community_id = f"JSON_UNQUOTE({community_id})"
    return (
        "o.rider_id IS NULL AND o.status='shipped' AND o.carrier_code='community' "
        "AND EXISTS (SELECT 1 FROM stores s JOIN communities c ON c.id=s.community_id "
        "JOIN cities city ON city.id=s.city_id WHERE s.id=o.store_id AND s.active=1 "
        "AND c.active=1 AND city.active=1 AND s.city_id=o.city_id AND s.community_id=" + community_id + ")"
    )


@router.get("/delivery/stats")
def delivery_stats(user=Depends(auth.current_user)):
    auth.require_role(user, "rider")
    with db.reading() as conn:
        return result({"available_count": conn.execute("SELECT count(*) FROM orders o WHERE city_id=? AND "
                       + available_delivery(conn), (user["city_id"],)).fetchone()[0], "accepted_count": conn.execute("SELECT count(*) FROM orders WHERE rider_id=? AND status='delivering'", (user["id"],)).fetchone()[0], "completed_count": conn.execute("SELECT count(DISTINCT order_id) FROM delivery_events WHERE actor_id=? AND event='delivered'", (user["id"],)).fetchone()[0]})


@router.get("/delivery/records")
def delivery_records(user=Depends(auth.current_user)):
    auth.require_role(user, "rider")
    with db.reading() as conn:
        return paged([commerce.get_order(conn, x[0]) for x in conn.execute("SELECT DISTINCT order_id FROM delivery_events WHERE actor_id=? AND event='delivered'", (user["id"],))])


TIER_NAMES = ["业务员", "业务经理", "个体合伙人", "有限公司合伙人", "公司副总", "城市总"]


def recruits(conn, user, target_tier=None):
    previous = user["tier"] if target_tier is None else target_tier - 1
    return db.rows(conn, "SELECT id,name,tier,city_id,active FROM users WHERE referrer_id=? AND active=1 AND tier>=? "
                   "AND (city_id=? OR (city_id IS NULL AND ? IS NULL))",
                   (user["id"], previous if previous is not None else 0, user["city_id"], user["city_id"]))


@router.get("/marketing/me")
def marketing_me(user=Depends(auth.current_user)):
    with db.reading() as conn:
        return result({"user": user, "tier": user["tier"], "tier_name": TIER_NAMES[user["tier"]] if user["tier"] is not None else "未加入", "valid_recruits": len(recruits(conn, user)), "referral_code": user["referral_code"], "permissions": user["permissions"], "licenses": [entity(x) for x in conn.execute("SELECT * FROM licenses WHERE user_id=? ORDER BY created_at DESC", (user["id"],))], "requirements": {"direct_recruits": 10, "individual_license_at": 2, "company_license_at": 3}})


@router.post("/marketing/join")
def marketing_join(body: dict, user=Depends(auth.current_user)):
    auth.require_role(user, "user", "merchant", "store")
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM users WHERE id=? AND active=1", conn), (user["id"],)).fetchone()
        require(row, "UNAUTHENTICATED", "登录已过期或已撤销", 401)
        user = auth.public_user(row, conn)
        if user["tier"] is not None:
            return result(user)
        referrer_id = user["referrer_id"]
        if body.get("referral_code"):
            requested = auth.resolve_referrer(conn, v.text(body, "referral_code"), user["id"])
            require(not referrer_id or requested == referrer_id, "REFERRAL_BOUND", "已有推荐关系不能更换", 409)
            referrer_id = requested
        if user["role"] in ("merchant", "store"):
            # D09: subject accounts cannot re-assign their city; the subject's
            # city is authoritative.
            city_id = user["city_id"]
        else:
            city_id = v.text(body, "city_id") if body.get("city_id") else user["city_id"]
            if not city_id and referrer_id:
                city_id = conn.execute("SELECT city_id FROM users WHERE id=?", (referrer_id,)).fetchone()[0]
        require(city_id, "CITY", "加入前请选择已开通城市")
        catalog.location_check(conn, city_id)
        conn.execute("UPDATE users SET tier=0,city_id=?,referrer_id=? WHERE id=?", (city_id, referrer_id, user["id"]))
        db.audit(conn, user, "marketing.join", "user", user["id"])
        return result(auth.public_user(conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone(), conn))


@router.get("/marketing/team")
def marketing_team(user=Depends(auth.current_user)):
    auth.permission(user, "marketing.team")
    with db.reading() as conn:
        # Direct relationships only; no unrelated user phone/account disclosure.
        return paged(db.rows(conn, "SELECT id,name,tier,city_id,active FROM users WHERE referrer_id=? ORDER BY created_at", (user["id"],)))


@router.get("/marketing/report")
def marketing_report(city_id: str = "", user=Depends(auth.current_user)):
    auth.permission(user, "marketing.report")
    with db.reading() as conn:
        if city_id:
            auth.permission(user, "marketing.city")
            require(user["role"] == "admin" or (user["tier"] is not None and user["tier"] >= 3), "TIER", "当前资格不支持城市报表", 403)
            auth.scope_city(user, city_id)
            return result({"city_id": city_id, "completed_order_count": conn.execute("SELECT count(*) FROM orders WHERE city_id=? AND status='completed'", (city_id,)).fetchone()[0], "revenue_cents": conn.execute("SELECT COALESCE(SUM(total_cents),0) FROM orders WHERE city_id=? AND status='completed'", (city_id,)).fetchone()[0]})
        return result({"team_count": conn.execute("SELECT count(*) FROM users WHERE referrer_id=? AND active=1", (user["id"],)).fetchone()[0], **commerce.finance_summary(conn, user)})


@router.post("/marketing/licenses")
def license_upload(body: dict, user=Depends(auth.current_user)):
    require(body.get("kind") in ("individual", "company"), "LICENSE_KIND", "执照类型无效")
    number = v.text(body, "number", minimum=5, maximum=100)
    media_id = v.text(body, "media_id")
    with db.transaction() as conn:
        db.lock(conn, f"license-number:{number}")
        require(conn.execute("SELECT 1 FROM media WHERE id=? AND kind='license' AND user_id=?", (media_id, user["id"])).fetchone(), "LICENSE_MEDIA", "须上传本人私有执照文件", 403)
        require(not conn.execute("SELECT 1 FROM licenses WHERE number=? AND user_id!=? AND status IN ('pending','approved')", (number, user["id"])).fetchone(), "LICENSE_DUPLICATE", "该执照已用于其他账户", 409)
        license_id = db.uid("lic_")
        conn.execute("INSERT INTO licenses(id,user_id,kind,media_id,number,created_at) VALUES(?,?,?,?,?,?)", (license_id, user["id"], body["kind"], media_id, number, db.now()))
        db.audit(conn, user, "license.submit", "license", license_id)
        return result(entity(conn.execute("SELECT * FROM licenses WHERE id=?", (license_id,)).fetchone()))


@router.post("/admin/licenses/{license_id}/review")
def license_review(license_id: str, body: dict, user=Depends(auth.current_user)):
    admin(user)
    with db.transaction() as conn:
        license_row = conn.execute("SELECT * FROM licenses WHERE id=?", (license_id,)).fetchone()
        require(license_row, "NOT_FOUND", "执照申请不存在", 404)
        approve = v.boolean(body, "approve", default=None)
        db.lock(conn, f"license-number:{license_row['number']}")
        target = conn.execute(db.for_update("SELECT tier FROM users WHERE id=?", conn),
                              (license_row["user_id"],)).fetchone()
        if approve:
            require(not conn.execute("SELECT 1 FROM licenses WHERE number=? AND user_id!=? AND status IN ('pending','approved')",
                                     (license_row["number"], license_row["user_id"])).fetchone(),
                    "LICENSE_DUPLICATE", "该执照已用于其他账户", 409)
        conn.execute("UPDATE licenses SET status=?,note=?,reviewed_at=? WHERE id=?", ("approved" if approve else "rejected", v.text(body, "note", default="", minimum=0, maximum=2000), db.now(), license_id))
        if not approve:
            # D10: only demote when no other valid license still supports the tier.
            # Tier 2 requires an approved individual license; tier 3+ requires an
            # approved company license.
            tier = target["tier"] if target else None
            if tier is not None and tier >= 2:
                need = "individual" if tier == 2 else "company"
                still_valid = conn.execute("SELECT 1 FROM licenses WHERE user_id=? AND kind=? AND status='approved' AND id!=?", (license_row["user_id"], need, license_id)).fetchone()
                if not still_valid:
                    conn.execute("UPDATE users SET tier=CASE WHEN tier>=2 THEN 1 ELSE tier END WHERE id=?", (license_row["user_id"],))
                    conn.execute("DELETE FROM sessions WHERE user_id=?", (license_row["user_id"],))
        db.audit(conn, user, "license.approve" if approve else "license.reject", "license", license_id)
        return result(entity(conn.execute("SELECT * FROM licenses WHERE id=?", (license_id,)).fetchone()))


@router.post("/admin/users/{user_id}/promotion")
def promotion(user_id: str, body: dict, user=Depends(auth.current_user)):
    admin(user)
    with db.transaction() as conn:
        row = conn.execute(db.for_update("SELECT * FROM users WHERE id=? AND active=1", conn), (user_id,)).fetchone()
        require(row and row["tier"] is not None, "TIER", "用户尚未加入营销体系")
        candidate = dict(row)
        target = row["tier"] + 1
        require(target <= 5, "TIER_MAX", "已达到最高等级", 409)
        require(len(recruits(conn, candidate, target)) >= 10, "PROMOTION_RECRUITS", "需10名有效且达到前一级的同城直属下级", 409)
        if target >= 2:
            kind = "individual" if target == 2 else "company"
            require(conn.execute("SELECT 1 FROM licenses WHERE user_id=? AND kind=? AND status='approved'", (user_id, kind)).fetchone(), "PROMOTION_LICENSE", "对应营业执照尚未审核通过", 409)
        conn.execute("UPDATE users SET tier=? WHERE id=?", (target, user_id))
        db.audit(conn, user, "marketing.promote", "user", user_id, {"before": row["tier"], "after": target})
        return result(auth.public_user(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone(), conn))
