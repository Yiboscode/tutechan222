from concurrent.futures import ThreadPoolExecutor

from server import db

from conftest import anon, order, pay_and_ship, req


def test_checkout_retries_reserve_stock_once(env):
    product_id = env["products"]["a_goods"]
    address_id = env["consumers"]["a"]["address_id"]
    with db.transaction() as conn:
        conn.execute("UPDATE products SET stock=1 WHERE id=?", (product_id,))

    def place_order(key):
        body = {"address_id": address_id, "items": [{"product_id": product_id, "quantity": 1}],
                "idempotency_key": key}
        response, data = req(env, "POST", "/orders", body=body)
        return response.status_code, data

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(place_order, ["reserve-stock-once"] * 6))
    assert all(status == 200 for status, _ in results), results
    order_ids = {data["data"]["orders"][0]["id"] for _, data in results}
    assert len(order_ids) == 1
    status, data = place_order("reserve-next-order")
    assert status == 409 and data["error"]["code"] == "OUT_OF_STOCK"
    with db.reading() as conn:
        assert conn.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM inventory WHERE product_id=?", (product_id,)).fetchone()[0] == 1


def test_online_ticket_cannot_ship_or_conflict_with_water_order(env):
    body = {"address_id": env["consumers"]["a"]["address_id"], "product_id": env["products"]["a_water"],
            "quantity": 1, "idempotency_key": "water-and-ticket-scope"}
    _, result = req(env, "POST", "/water/tickets", body=body, expected=200)
    order_id = result["data"]["orders"][0]["id"]
    _, conflict = req(env, "POST", "/water/orders", body=body, expected=409)
    assert conflict["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    req(env, "POST", f"/orders/{order_id}/sandbox-pay", expected=200)
    _, ship = req(env, "POST", f"/merchant/orders/{order_id}/ship", actor="merchant_a",
                  body={"carrier_code": "community", "tracking_no": ""}, expected=409)
    assert ship["error"]["code"] == "ORDER_KIND"
    _, order = req(env, "GET", f"/orders/{order_id}", expected=200)
    assert order["data"]["status"] == "paid" and order["data"]["ticket"]["remaining"] == 1


def test_product_detail_only_includes_reviews_for_that_product(env):
    purchased = order(env)
    pay_and_ship(env, purchased, receive=True)
    req(env, "POST", f"/orders/{purchased['id']}/review", body={"rating": 5, "content": "交付评价"}, expected=200)

    _, reviewed = anon(env, "GET", f"/catalog/products/{env['products']['a_goods']}", expected=200)
    _, other = anon(env, "GET", f"/catalog/products/{env['products']['b_goods']}", expected=200)
    assert [review["content"] for review in reviewed["data"]["reviews"]] == ["交付评价"]
    assert other["data"]["reviews"] == []
