"""Customer codes, prepaid water tickets and the operating dashboard.

Calls the service functions directly against an isolated SQLite database.
"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

PASSWORD = "Seed-password-2026"


def expect_error(want, fn, *args, **kwargs):
    with pytest.raises(HTTPException) as caught:
        fn(*args, **kwargs)
    assert caught.value.detail["code"] == want, caught.value.detail
    return caught.value.detail


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "mall.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    monkeypatch.setenv("MALL_PUBLIC_BASE_URL", "https://mall.example.com")
    monkeypatch.delenv("WECHATPAY_APP_ID", raising=False)
    monkeypatch.delenv("WECHAT_MINIAPP_SECRET", raising=False)
    from server import auth, db, seed
    db.close_local()
    info = seed.seed()

    def user(username):
        with db.reading() as conn:
            return auth.public_user(conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone(), conn)
    yield info, user
    db.close_local()


def test_dashboard_route_precedes_admin_catch_all():
    from server import main
    app = main.create_app()
    paths = []
    for route in app.routes:
        original = getattr(route, "original_router", None)
        if original is not None:
            for sub in original.routes:
                paths.append("/mall-api" + getattr(sub, "path", ""))
        else:
            paths.append(getattr(route, "path", ""))
    assert paths.index("/mall-api/admin/dashboard") < paths.index("/mall-api/admin/{module}")


def test_customer_code_tickets_and_dashboard(env, monkeypatch):
    pytest.importorskip("qrcode")
    from server import admin, auth, catalog, commerce, dashboard, db, main, management, promotion
    info, user = env
    admin_u, cust, store_u, rider, referrer = (user(x) for x in ("demo_admin", "demo_user", "demo_store", "demo_rider", "demo_referrer"))
    water_pid, goods_pid = info["product_ids"][2], info["product_ids"][0]

    # A second salesperson; a customer registers with A's referral code and B's customer code.
    with db.transaction() as conn:
        seller = auth.create_user(conn, username="seller_two", password="Seller-password-2026", name="王小二", city_id=info["city_id"])
        conn.execute("UPDATE users SET tier=0 WHERE id=?", (seller["id"],))
    seller = user("seller_two")
    request = SimpleNamespace(client=SimpleNamespace(host="10.0.0.9"))
    out = main.register({"username": "newbuyer", "password": "Buyer-password-2026", "name": "李四", "phone": "13900000002",
                         "referral_code": referrer["referral_code"], "sales_code": seller["referral_code"]}, request)
    assert out["data"]["sales_binding"]["status"] == "bound"
    buyer = user("newbuyer")
    assert buyer["referrer_id"] == referrer["id"] and buyer["sales_user_id"] == seller["id"]
    stale = main.register({"username": "plainbuyer", "password": "Buyer-password-2026", "name": "赵五", "phone": "13900000003", "sales_code": "not-a-real-code"}, request)
    assert stale["data"]["sales_binding"] is None
    with db.transaction() as conn:
        assert promotion.bind_customer(conn, buyer["id"], referrer["referral_code"])["status"] == "kept"
    expect_error("SALES_BIND_ROLE", promotion.marketing_bind, {"code": seller["referral_code"]}, user=store_u)

    # Orders of a bound customer earn the customer-code salesperson the referral share.
    with db.transaction() as conn:
        address = catalog.save_address(conn, buyer, {"name": "李四", "phone": "13900000002", "city_id": info["city_id"], "community_id": info["community_id"], "detail": "1栋1单元", "is_default": True})
    order = catalog.order_create({"items": [{"product_id": goods_pid, "quantity": 2}], "address_id": address["id"], "idempotency_key": "goods-key-0001"}, user=buyer)["data"]["orders"][0]
    assert order["referral_user_id"] == seller["id"]
    catalog.sandbox_pay(order["id"], user=buyer)
    management.ship(order["id"], {"carrier_code": "ems", "tracking_no": "EMS12345678"}, user=user("demo_merchant"))
    done = catalog.receive(order["id"], user=buyer)["data"]
    with db.reading() as conn:
        share = conn.execute("SELECT amount_cents FROM ledgers WHERE owner_type='referral' AND owner_id=? AND order_id=?", (seller["id"], order["id"])).fetchone()[0]
    assert share == done["paid_cents"] * 900 // 10000
    plain = catalog.order_create({"items": [{"product_id": goods_pid, "quantity": 1}], "address_id": info["customer_address_id"], "idempotency_key": "goods-key-0002"}, user=cust)["data"]["orders"][0]
    assert plain["referral_user_id"] == referrer["id"], "without a customer code the registration referrer is credited"

    # Prepaid tickets (2026-11-27): the customer shows a short-lived code; the store or a rider of the city redeems.
    from server import water_tickets
    ticket = catalog.water_ticket_order({"product_id": water_pid, "quantity": 3, "address_id": address["id"], "idempotency_key": "ticket-key-0001"}, user=buyer)["data"]["orders"][0]
    assert ticket["kind"] == "ticket" and ticket["ticket"]["remaining"] == 0
    catalog.sandbox_pay(ticket["id"], user=buyer)
    assert catalog.water(user=buyer)["data"]["tickets"]["total"] == 3
    expect_error("TICKET_FLOW_CHANGED", promotion.store_ticket_qrcode, user=store_u)
    expect_error("TICKET_FLOW_CHANGED", catalog.water_ticket_redeem, {"code": "OldStoreCode", "quantity": 1, "idempotency_key": "redeem-key-00"}, user=buyer)
    shown = water_tickets.holder_code(refresh=False, user=buyer)["data"]
    code = shown["code"]
    assert shown["scene"] == "h=" + code and shown["image"].startswith("data:image/png;base64,") and shown["tickets"]["total"] == 3
    assert water_tickets.holder_code(refresh=False, user=buyer)["data"]["code"] == code, "an unexpired code is reused"
    # Customers and administrators cannot redeem; only the store or a rider can.
    expect_error("TICKET_STAFF", water_tickets.staff_redeem, {"code": code, "quantity": 1, "idempotency_key": "redeem-key-00"}, user=buyer)
    expect_error("TICKET_STAFF", water_tickets.staff_lookup, code=code, user=admin_u)
    look = water_tickets.staff_lookup(code=code, user=store_u)["data"]
    assert look["remaining"] == 3 and look["customer"]["name"] == "李*" and look["outside_scope"] == 0
    first = water_tickets.staff_redeem({"code": code, "quantity": 2, "idempotency_key": "redeem-key-01"}, user=store_u)["data"]
    assert first["remaining"] == 1 and first["staff"]["role"] == "store" and first["customer"]["name"] == "李*"
    assert water_tickets.staff_redeem({"code": code, "quantity": 2, "idempotency_key": "redeem-key-01"}, user=store_u)["data"] == first
    expect_error("NO_TICKETS", water_tickets.staff_redeem, {"code": code, "quantity": 2, "idempotency_key": "redeem-key-02"}, user=store_u)
    water_tickets.staff_redeem({"code": code, "quantity": 1, "idempotency_key": "redeem-key-03"}, user=rider)
    with db.reading() as conn:
        final = commerce.get_order(conn, ticket["id"])
        assert final["status"] == "completed" and final["ticket"] == {"quantity": 3, "redeemed": 3, "voided": 0, "remaining": 0}
        assert conn.execute("SELECT count(*) FROM settlements WHERE order_id=?", (ticket["id"],)).fetchone()[0] == 1
        assert conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0] == 0
        assert commerce.water_progress(conn, buyer["id"])["paid_completed_quantity"] == 3
    expect_error("TICKET_REFUND_STATE", catalog.refund_create, ticket["id"], {"reason": "不想要了"}, user=buyer)
    rider_records = water_tickets.staff_records(user=rider)["data"]
    assert rider_records["total"] == 1 and rider_records["items"][0]["quantity"] == 1
    with db.transaction() as conn:
        conn.execute("UPDATE ticket_holder_codes SET expires_at=? WHERE code=?", (db.now() - 1, code))
    expect_error("HOLDER_CODE_EXPIRED", water_tickets.staff_lookup, code=code, user=store_u)
    expect_error("HOLDER_CODE", water_tickets.staff_lookup, code="NoSuchCode123", user=store_u)

    # Unused tickets refund in full and restock.
    spare = catalog.water_ticket_order({"product_id": water_pid, "quantity": 2, "address_id": address["id"], "idempotency_key": "ticket-key-0002"}, user=buyer)["data"]["orders"][0]
    catalog.sandbox_pay(spare["id"], user=buyer)
    with db.reading() as conn:
        stock = conn.execute("SELECT stock FROM products WHERE id=?", (water_pid,)).fetchone()[0]
    refund = catalog.refund_create(spare["id"], {"reason": "搬家了"}, user=buyer)["data"]
    catalog.refund_decision(refund["id"], {"approve": True, "note": "同意"}, user=admin_u)
    with db.reading() as conn:
        assert commerce.get_order(conn, spare["id"])["status"] == "refunded"
        assert conn.execute("SELECT stock FROM products WHERE id=?", (water_pid,)).fetchone()[0] == stock + 2

    # Partly used tickets: approval refunds at once, voids the rest and settles only the redeemed bucket.
    part = catalog.water_ticket_order({"product_id": water_pid, "quantity": 4, "address_id": address["id"], "idempotency_key": "ticket-key-0003"}, user=buyer)["data"]["orders"][0]
    catalog.sandbox_pay(part["id"], user=buyer)
    code = water_tickets.holder_code(refresh=True, user=buyer)["data"]["code"]
    water_tickets.staff_redeem({"code": code, "quantity": 1, "idempotency_key": "redeem-key-04"}, user=store_u)
    with db.reading() as conn:
        stock = conn.execute("SELECT stock FROM products WHERE id=?", (water_pid,)).fetchone()[0]
    expect_error("TICKET_REFUND_TYPE", catalog.refund_create, part["id"], {"reason": "假的", "type": "counterfeit"}, user=buyer)
    refund = catalog.refund_create(part["id"], {"reason": "搬家了"}, user=buyer)["data"]
    expect_error("NO_TICKETS", water_tickets.staff_redeem, {"code": code, "quantity": 1, "idempotency_key": "redeem-key-05"}, user=store_u)
    decided = catalog.refund_decision(refund["id"], {"approve": True, "note": "同意"}, user=admin_u)["data"]
    price = part["items"][0]["price_cents"]
    assert decided["status"] == "refunded" and decided["amount_cents"] == price * 3
    with db.reading() as conn:
        order = commerce.get_order(conn, part["id"])
        assert order["status"] == "refunded" and order["ticket"] == {"quantity": 4, "redeemed": 1, "voided": 3, "remaining": 0}
        assert order["refund"]["amount_cents"] == price * 3
        assert conn.execute("SELECT total_cents FROM settlements WHERE order_id=?", (part["id"],)).fetchone()[0] == price
        assert conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='escrow' AND owner_id=?", (part["id"],)).fetchone()[0] == 0
        assert conn.execute("SELECT amount_cents FROM ledgers WHERE owner_type='external' AND kind='refund' AND order_id=?", (part["id"],)).fetchone()[0] == price * 3
        assert conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers").fetchone()[0] == 0
        assert conn.execute("SELECT stock FROM products WHERE id=?", (water_pid,)).fetchone()[0] == stock + 3
        assert commerce.water_progress(conn, buyer["id"])["paid_completed_quantity"] == 4

    records = promotion.store_ticket_redemptions(user=store_u)["data"]
    assert records["total"] == 3 and records["stats"]["total_quantity"] == 4 and records["items"][0]["customer_name"] == "李*"
    assert {x["staff_role"] for x in records["items"]} == {"门店", "送水员"}

    perf = promotion.marketing_performance(user=seller)["data"]
    assert perf["customer_count"] == 1 and perf["order_count"] == 2 and perf["commission_cents"] > 0
    assert promotion.marketing_customers(user=seller)["data"]["items"][0]["phone_masked"] == "139****0002"
    assert promotion.marketing_qrcode(type="customer", user=seller)["data"]["page"] == "pages/mall/index"
    assert promotion.marketing_qrcode(type="referral", user=seller)["data"]["scene"] == "r=" + seller["referral_code"]
    assert promotion.marketing_qrcode(type="company", user=buyer)["data"]["scene"] == "c=home"
    expect_error("MARKETING_REQUIRED", promotion.marketing_qrcode, type="customer", user=buyer)

    assert admin.patch_user(buyer["id"], {"sales_user_id": referrer["id"]}, user=admin_u)["data"]["sales_user_id"] == referrer["id"]
    expect_error("SALES_USER", admin.patch_user, buyer["id"], {"sales_user_id": rider["id"]}, user=admin_u)

    with db.reading() as conn:
        data = dashboard.dashboard_data(conn)
    assert len(data["trend"]) == 30 and len(data["hourly"]) == 24
    assert sum(x["count"] for x in data["status_distribution"]) == data["summary"]["order_count"]
    assert {"goods", "ticket"} <= {x["kind"] for x in data["kind_distribution"]}
    assert data["summary"]["ticket_redeemed"] == 4 and data["top_products"] and data["top_sellers"]
    assert {x["type"] for x in data["allocation"]} >= {"merchant", "platform"}
    with db.reading() as conn:
        expect_error("DATE", dashboard.dashboard_data, conn, "2024-01-01", "2026-01-01")
    expect_error("NOT_FOUND", dashboard.console_asset, "../db.py")
    assert "script-src" in dashboard.console_page().headers["Content-Security-Policy"]
