from fastapi import APIRouter, Depends, Query
from . import auth, commerce, db, media, validation as v
from .errors import fail, require

router = APIRouter()


def result(value):
    return {"data": value}


def paged(items, total=None, page=1, page_size=100):
    return result({"items": items, "total": len(items) if total is None else total, "page": page, "page_size": page_size})


def product_view(conn, row):
    value = dict(row)
    value["images"] = [m for x in commerce.json.loads(value["images"]) if (m := media.view_media(conn, x))]
    value["video"] = media.view_media(conn, value["video_id"]) if value["video_id"] else None
    value["merchant_name"] = conn.execute("SELECT name FROM merchants WHERE id=?", (value["merchant_id"],)).fetchone()[0]
    return value


def product_views(conn, rows):
    """D43: batch product_view for lists (one merchant lookup + one media lookup)."""
    if not rows:
        return []
    values = [dict(r) for r in rows]
    merchant_ids = {v["merchant_id"] for v in values}
    merchant_names = {m["id"]: m["name"] for m in conn.execute(
        "SELECT id,name FROM merchants WHERE id IN (%s)" % ",".join("?" * len(merchant_ids)),
        tuple(merchant_ids))}
    media_ids = set()
    for v in values:
        media_ids.update(commerce.json.loads(v["images"]))
        if v["video_id"]:
            media_ids.add(v["video_id"])
    media_map = {}
    if media_ids:
        for m in conn.execute("SELECT * FROM media WHERE id IN (%s)" % ",".join("?" * len(media_ids)),
                              tuple(media_ids)):
            view = dict(m)
            view.pop("path", None)
            view["url"] = "/mall-api/media/" + m["id"]
            media_map[m["id"]] = view
    out = []
    for v in values:
        v["images"] = [media_map[x] for x in commerce.json.loads(v["images"]) if x in media_map]
        v["video"] = media_map.get(v["video_id"]) if v["video_id"] else None
        v["merchant_name"] = merchant_names.get(v["merchant_id"], "")
        out.append(v)
    return out


def location_check(conn, city_id, community_id=None):
    require(conn.execute("SELECT 1 FROM cities WHERE id=? AND active=1", (city_id,)).fetchone(), "CITY", "城市不存在或未开通")
    if community_id:
        require(conn.execute("SELECT 1 FROM communities WHERE id=? AND city_id=? AND active=1", (community_id, city_id)).fetchone(), "COMMUNITY", "小区不属于该城市或未开通")


@router.get("/cities")
def cities():
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT * FROM cities WHERE active=1 ORDER BY name"))


@router.get("/communities")
def communities(city_id: str = ""):
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT * FROM communities WHERE active=1 AND (?='' OR city_id=?) ORDER BY name", (city_id, city_id)))


@router.get("/stores")
def stores(city_id: str = "", community_id: str = ""):
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT id,name,city_id,community_id,latitude,longitude,buyout_status FROM stores WHERE active=1 AND (?='' OR city_id=?) AND (?='' OR community_id=?)", (city_id, city_id, community_id, community_id)))


@router.get("/catalog/products")
def products(city_id: str = "", category: str = "", q: str = Query("", max_length=100), page: int = Query(1, ge=1, le=100000), page_size: int = Query(20, ge=1, le=100)):
    clause = "p.status='approved' AND p.kind='goods' AND m.status='approved' AND c.active=1 AND (?='' OR p.city_id=?) AND (?='' OR p.category=?) AND p.name LIKE ?"
    args = (city_id, city_id, category, category, "%" + q + "%")
    with db.reading() as conn:
        total = conn.execute("SELECT count(*) FROM products p JOIN merchants m ON m.id=p.merchant_id JOIN cities c ON c.id=p.city_id WHERE " + clause, args).fetchone()[0]
        rows = conn.execute("SELECT p.* FROM products p JOIN merchants m ON m.id=p.merchant_id JOIN cities c ON c.id=p.city_id WHERE " + clause + " ORDER BY p.created_at DESC,p.id LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size)).fetchall()
        return paged(product_views(conn, rows), total, page, page_size)


@router.get("/catalog/categories")
def categories(city_id: str = ""):
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT p.category AS name,count(*) AS count FROM products p JOIN merchants m ON m.id=p.merchant_id JOIN cities c ON c.id=p.city_id WHERE p.status='approved' AND p.kind='goods' AND m.status='approved' AND c.active=1 AND (?='' OR p.city_id=?) GROUP BY p.category ORDER BY p.category", (city_id, city_id)))


@router.get("/catalog/products/{product_id}")
def product(product_id: str):
    with db.reading() as conn:
        row = conn.execute("SELECT p.* FROM products p JOIN merchants m ON m.id=p.merchant_id JOIN cities c ON c.id=p.city_id WHERE p.id=? AND p.status='approved' AND m.status='approved' AND c.active=1", (product_id,)).fetchone()
        require(row, "NOT_FOUND", "商品未上架或不存在", 404)
        value = product_view(conn, row)
        if db.is_mysql(conn):
            includes_product = "JSON_CONTAINS(items, JSON_OBJECT('product_id', ?))"
        else:
            includes_product = "EXISTS(SELECT 1 FROM json_each(items) j WHERE json_extract(j.value,'$.product_id')=?)"
        value["reviews"] = [commerce.json.loads(x[0]) for x in conn.execute(
            "SELECT review FROM orders WHERE review IS NOT NULL AND " + includes_product
            + " ORDER BY created_at DESC,id LIMIT 100", (product_id,),
        )]
        return result(value)


@router.get("/addresses")
def addresses(user=Depends(auth.current_user)):
    with db.reading() as conn:
        return paged(db.rows(conn, "SELECT * FROM addresses WHERE user_id=? AND active=1 ORDER BY is_default DESC,id", (user["id"],)))


def save_address(conn, user, body, address_id=None):
    v.allowed(body, {"name", "phone", "city_id", "community_id", "detail", "latitude", "longitude", "coord_system", "is_default"})
    db.lock(conn, f"customer-write:{user['id']}")
    old = dict(conn.execute("SELECT * FROM addresses WHERE id=? AND user_id=? AND active=1", (address_id, user["id"])).fetchone() or {}) if address_id else {}
    require(not address_id or old, "NOT_FOUND", "地址不存在", 404)
    data = {**old, **body}
    fields = {key: v.text(data, key, maximum=500 if key == "detail" else 100) for key in ("name", "city_id", "community_id", "detail")}
    fields["phone"] = v.phone(data)
    fields.update(v.coordinates(data))
    coord_system = data.get("coord_system")
    require(coord_system in (None, "", "wgs84", "gcj02"), "COORD_SYSTEM", "坐标系只能是 wgs84 或 gcj02")
    fields["coord_system"] = coord_system or None
    fields["is_default"] = int(v.boolean(body, "is_default", bool(old.get("is_default", False))))
    location_check(conn, fields["city_id"], fields["community_id"])
    if fields["is_default"]:
        conn.execute("UPDATE addresses SET is_default=0 WHERE user_id=?", (user["id"],))
    if address_id:
        conn.execute("UPDATE addresses SET " + ",".join(k + "=?" for k in fields) + " WHERE id=?", (*fields.values(), address_id))
    else:
        address_id = db.uid("ad_")
        conn.execute("INSERT INTO addresses(id,user_id," + ",".join(fields) + ") VALUES(" + ",".join("?" for _ in range(len(fields) + 2)) + ")", (address_id, user["id"], *fields.values()))
    return dict(conn.execute("SELECT * FROM addresses WHERE id=?", (address_id,)).fetchone())


@router.post("/addresses")
def add_address(body: dict, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(save_address(conn, user, body))


@router.patch("/addresses/{address_id}")
def patch_address(address_id: str, body: dict, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(save_address(conn, user, body, address_id))


@router.delete("/addresses/{address_id}")
def delete_address(address_id: str, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        db.lock(conn, f"customer-write:{user['id']}")
        require(conn.execute("UPDATE addresses SET active=0 WHERE id=? AND user_id=?", (address_id, user["id"])).rowcount, "NOT_FOUND", "地址不存在", 404)
        return result({"deleted": True})


def cart_view(conn, user):
    items = []
    for row in conn.execute("SELECT p.*,c.quantity FROM cart c JOIN products p ON p.id=c.product_id WHERE c.user_id=?", (user["id"],)):
        product = product_view(conn, row)
        items.append({**product, "product_id": product["id"]})
    return {"items": items, "total_cents": sum(x["price_cents"] * x["quantity"] for x in items)}


@router.get("/cart")
def cart(user=Depends(auth.current_user)):
    with db.reading() as conn:
        return result(cart_view(conn, user))


@router.post("/cart/items")
def cart_add(body: dict, user=Depends(auth.current_user)):
    quantity = v.integer(body, "quantity", minimum=1, maximum=10000)
    product_id = v.text(body, "product_id")
    with db.transaction() as conn:
        db.lock(conn, f"customer-write:{user['id']}")
        product = conn.execute("SELECT p.stock FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.id=? AND p.status='approved' AND p.kind='goods' AND m.status='approved'", (product_id,)).fetchone()
        require(product, "PRODUCT_UNAVAILABLE", "商品当前不可购买", 409)
        old = conn.execute("SELECT quantity FROM cart WHERE user_id=? AND product_id=?", (user["id"], product_id)).fetchone()
        total = quantity + (old[0] if old else 0)
        require(total <= min(product["stock"], 10000), "OUT_OF_STOCK", "库存不足或商品数量超限", 409)
        db.upsert(conn, "cart", ("user_id", "product_id", "quantity"),
                  (user["id"], product_id, total), ("user_id", "product_id"), ("quantity",))
        return result(cart_view(conn, user))


@router.patch("/cart/items/{product_id}")
def cart_change(product_id: str, body: dict, user=Depends(auth.current_user)):
    quantity = v.integer(body, "quantity", minimum=1, maximum=10000)
    with db.transaction() as conn:
        db.lock(conn, f"customer-write:{user['id']}")
        p = conn.execute("SELECT p.stock FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.id=? AND p.status='approved' AND p.kind='goods' AND m.status='approved'", (product_id,)).fetchone()
        require(p and p["stock"] >= quantity, "OUT_OF_STOCK", "商品不可用或库存不足", 409)
        require(conn.execute("UPDATE cart SET quantity=? WHERE user_id=? AND product_id=?", (quantity, user["id"], product_id)).rowcount, "NOT_FOUND", "购物车项目不存在", 404)
        return result(cart_view(conn, user))


@router.delete("/cart/items/{product_id}")
def cart_delete(product_id: str, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        db.lock(conn, f"customer-write:{user['id']}")
        conn.execute("DELETE FROM cart WHERE user_id=? AND product_id=?", (user["id"], product_id))
        return result(cart_view(conn, user))


@router.post("/orders")
def order_create(body: dict, user=Depends(auth.current_user)):
    v.allowed(body, {"items", "address_id", "referral_user_id", "idempotency_key"})
    require(isinstance(body.get("items"), list) and all(isinstance(x, dict) for x in body["items"]), "ITEMS", "商品列表无效")
    for item in body["items"]:
        v.allowed(item, {"product_id", "quantity"})
        v.text(item, "product_id")
        v.integer(item, "quantity", minimum=1, maximum=10000)
    v.text(body, "address_id")
    v.text(body, "idempotency_key", minimum=8, maximum=128)
    # D42: sweep expired holds in their own short transaction BEFORE the order
    # write transaction opens (a big backlog must not extend the write lock).
    commerce.expire_pending()
    with db.transaction() as conn:
        return result(commerce.create_orders(conn, user, body))


@router.get("/orders")
def orders(status: str = "", kind: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), user=Depends(auth.current_user)):
    clause, args = commerce.order_filter(user)
    clause += " AND (?='' OR status=?) AND (?='' OR kind=?)"
    args += [status, status, kind, kind]
    # D03: read-only listing. Expiry sweeping runs in the worker / expire-orders
    # CLI / order-create transaction, never on the read path.
    with db.reading() as conn:
        total = conn.execute("SELECT count(*) FROM orders WHERE " + clause, args).fetchone()[0]
        ids = conn.execute("SELECT id FROM orders WHERE " + clause + " ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size)).fetchall()
        return paged([order_view(commerce.get_order(conn, x[0]), user) for x in ids], total, page, page_size)


def order_view(order, user):
    if user["role"] != "store":
        return order
    address = order.get("address") or {}
    phone = address.get("phone") or ""
    community_fulfilment = order["kind"] in ("water", "gift") or order["carrier_code"] == "community"
    visible = {key: address.get(key) for key in ("name", "city_id", "community_id")}
    if community_fulfilment:
        visible.update({key: address.get(key) for key in ("detail", "latitude", "longitude", "coord_system")})
    else:
        name = str(visible["name"] or "")
        visible["name"] = name[:1] + "*" * max(1, len(name) - 1) if name else ""
        order["user_id"] = None
    visible["phone_masked"] = phone[:3] + "****" + phone[-4:] if len(phone) >= 7 else "***"
    order["address"] = visible
    return order


@router.get("/orders/{order_id}")
def order_get(order_id: str, user=Depends(auth.current_user)):
    # D03: read-only detail access.
    with db.reading() as conn:
        order = commerce.get_order(conn, order_id)
        commerce.order_access(user, order)
        return result(order_view(order, user))


@router.post("/orders/{order_id}/sandbox-pay")
def sandbox_pay(order_id: str, user=Depends(auth.current_user)):
    require(auth.development(), "SANDBOX_DISABLED", "生产环境禁止模拟支付", 403)
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        commerce.order_access(user, order, owner_only=True)
        # D12: cancelled orders must not be "sandbox-paid"; the late-payment path
        # is for real provider captures only.
        require(order["status"] == "pending_payment" and order["expires_at"] is not None and order["expires_at"] > db.now(),
                "ORDER_STATE", "订单不在待支付状态，无法模拟支付", 409)
        from .profitsharing import mode, prepare_payment
        require(mode() != "wechat", "PROFITSHARING_PAYMENT", "真实分账通道不能使用模拟付款", 409)
        prepare_payment(conn, order)
        return result(commerce.mark_paid(conn, order_id, "sandbox:" + order_id, provider="sandbox", amount_cents=order["total_cents"]))


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(commerce.cancel(conn, user, order_id))


@router.post("/orders/{order_id}/receive")
def receive(order_id: str, user=Depends(auth.current_user)):
    with db.transaction() as conn:
        return result(commerce.receive(conn, user, order_id))


@router.post("/orders/{order_id}/review")
def review(order_id: str, body: dict, user=Depends(auth.current_user)):
    review_data = {"rating": v.integer(body, "rating", minimum=1, maximum=5), "content": v.text(body, "content", maximum=2000), "created_at": db.now()}
    with db.transaction() as conn:
        order = commerce.get_order(conn, order_id, lock=True)
        commerce.order_access(user, order, owner_only=True)
        require(order["status"] == "completed", "ORDER_STATE", "仅已完成订单可评价", 409)
        require(not order["review"], "REVIEW_EXISTS", "订单已经评价", 409)
        conn.execute("UPDATE orders SET review=? WHERE id=?", (commerce.serial(review_data), order_id))
        return result(commerce.get_order(conn, order_id))


@router.post("/orders/{order_id}/refunds")
def refund_create(order_id: str, body: dict, user=Depends(auth.current_user)):
    body["reason"] = v.text(body, "reason", maximum=2000)
    require(body.get("type", "refund") in ("refund", "counterfeit"), "REFUND_TYPE", "售后类型无效")
    body.setdefault("type", "refund")
    require(isinstance(body.get("evidence_media_ids", []), list) and len(body.get("evidence_media_ids", [])) <= 10, "EVIDENCE", "证据列表无效")
    with db.transaction() as conn:
        return result(commerce.request_refund(conn, user, order_id, body))


@router.get("/refunds")
def refunds(status: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), user=Depends(auth.current_user)):
    clause, args = commerce.order_filter(user)
    clause += " AND refund_id IS NOT NULL"
    if status:
        # Filter on the refund row's status, not the order's.
        clause += " AND EXISTS(SELECT 1 FROM refunds r WHERE r.order_id=orders.id AND r.status=?)"
        args.append(status)
    # D19: paginate instead of a hard 100-row cap.
    with db.reading() as conn:
        total = conn.execute("SELECT count(*) FROM orders WHERE " + clause, args).fetchone()[0]
        ids = conn.execute("SELECT id,number FROM orders WHERE " + clause + " ORDER BY created_at DESC LIMIT ? OFFSET ?", (*args, page_size, (page - 1) * page_size)).fetchall()
        # D29: attach order_number so the admin UI never shows raw internal ids.
        output = []
        for row in ids:
            refund = commerce.get_order(conn, row["id"])["refund"]
            refund["order_number"] = row["number"]
            output.append(refund)
        return paged(output, total, page, page_size)


@router.post("/refunds/{refund_id}/decision")
def refund_decision(refund_id: str, body: dict, user=Depends(auth.current_user)):
    if "note" in body:
        body["note"] = v.text(body, "note", minimum=0, maximum=2000)
    with db.transaction() as conn:
        decided = commerce.decide_refund(conn, user, refund_id, body)
    # Approved refunds of real payments are submitted to the provider at once instead of waiting for the worker.
    if decided["status"] == "approved" and decided["order"]["payment_provider"] in ("wechat", "alipay"):
        try:
            from .integrations import process_outbox
            process_outbox(limit=5)
        except Exception:  # the outbox keeps the job; the worker retries it
            pass
        with db.reading() as conn:
            decided = commerce.approved_refund(conn, refund_id)
    return result(decided)


@router.get("/water")
def water(user=Depends(auth.current_user)):
    with db.reading() as conn:
        # D22: only water products in the user's city (fallback: all, for
        # city-less accounts before they pick a city).
        if user.get("city_id"):
            products = conn.execute("SELECT p.* FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.kind='water' AND p.status='approved' AND m.status='approved' AND p.city_id=? ORDER BY p.created_at DESC", (user["city_id"],)).fetchall()
        else:
            products = conn.execute("SELECT p.* FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.kind='water' AND p.status='approved' AND m.status='approved' ORDER BY p.created_at DESC").fetchall()
        order_ids = conn.execute("SELECT id FROM orders WHERE user_id=? AND kind IN ('water','gift','ticket') ORDER BY created_at DESC LIMIT 100", (user["id"],)).fetchall()
        recent = db.rows(conn, "SELECT t.batch_id,t.store_id,s.name AS store_name,SUM(t.quantity) AS quantity,MAX(t.created_at) AS created_at FROM ticket_redemptions t JOIN stores s ON s.id=t.store_id WHERE t.user_id=? GROUP BY t.batch_id,t.store_id,s.name ORDER BY created_at DESC,t.batch_id LIMIT 20", (user["id"],))
        return result({"products": [product_view(conn, x) for x in products], "progress": commerce.water_progress(conn, user["id"]), "orders": [commerce.get_order(conn, x[0]) for x in order_ids], "tickets": {**commerce.ticket_summary(conn, user["id"]), "redemptions": recent}})


@router.post("/water/orders")
@router.post("/store/water-orders")
def water_order(body: dict, user=Depends(auth.current_user)):
    payload = {"items": [{"product_id": v.text(body, "product_id"), "quantity": v.integer(body, "quantity", minimum=1, maximum=10000)}], "address_id": v.text(body, "address_id"), "idempotency_key": v.text(body, "idempotency_key", minimum=8, maximum=128)}
    # D42: expiry sweep before the write transaction (see order_create).
    commerce.expire_pending()
    with db.transaction() as conn:
        return result(commerce.create_orders(conn, user, payload, kind="water"))


@router.post("/water/redeem")
def water_redeem(body: dict, user=Depends(auth.current_user)):
    payload = {"address_id": v.text(body, "address_id"), "idempotency_key": v.text(body, "idempotency_key", minimum=8, maximum=128)}
    with db.transaction() as conn:
        return result(commerce.redeem_water(conn, user, payload))


@router.post("/water/tickets")
def water_ticket_order(body: dict, user=Depends(auth.current_user)):
    """Buy prepaid water tickets: paid now, redeemed later by scanning the community store's code."""
    v.allowed(body, {"product_id", "quantity", "address_id", "idempotency_key"})
    payload = {"items": [{"product_id": v.text(body, "product_id"), "quantity": v.integer(body, "quantity", minimum=1, maximum=1000)}], "address_id": v.text(body, "address_id"), "idempotency_key": v.text(body, "idempotency_key", minimum=8, maximum=128)}
    commerce.expire_pending()
    with db.transaction() as conn:
        return result(commerce.create_orders(conn, user, payload, kind="ticket"))


TICKET_FLOW_CHANGED = "水票改为由门店或送水员核销：请在「社区订水 → 我的水票」出示核销码，由门店或送水员扫码"


@router.get("/water/tickets/store")
def water_ticket_store(code: str = Query("", max_length=64), user=Depends(auth.current_user)):
    """Retired 2026-11-27: customers no longer redeem by scanning the store's code."""
    fail("TICKET_FLOW_CHANGED", TICKET_FLOW_CHANGED, 410)


@router.post("/water/tickets/redeem")
def water_ticket_redeem(body: dict, user=Depends(auth.current_user)):
    """Retired 2026-11-27: see /staff/water-tickets/redeem."""
    fail("TICKET_FLOW_CHANGED", TICKET_FLOW_CHANGED, 410)

