from conftest import anon, order, pay_and_ship, req


def test_dashboard_aggregates_paid_goods_and_tickets(env):
    goods = pay_and_ship(env, order(env, quantity=2), receive=True)
    _, placed = req(env, "POST", "/water/tickets", actor="user_a", expected=200, body={
        "product_id": env["products"]["a_water"],
        "quantity": 3,
        "address_id": env["consumers"]["a"]["address_id"],
        "idempotency_key": "dashboard-water-ticket",
    })
    ticket = placed["data"]["orders"][0]
    req(env, "POST", f"/orders/{ticket['id']}/sandbox-pay", actor="user_a", expected=200)

    path = "/admin/dashboard?city_id=" + env["city_a"]
    anon(env, "GET", path, expected=401)
    req(env, "GET", path, actor="merchant_a", expected=403)
    _, response = req(env, "GET", path, actor="admin_a", expected=200)
    chart = response["data"]
    total = goods["total_cents"] + ticket["total_cents"]
    assert chart["summary"]["paid_cents"] == total
    assert type(chart["summary"]["paid_cents"]) is int
    assert sum(day["paid_cents"] for day in chart["trend"]) == total
    assert sum(hour["paid_orders"] for hour in chart["hourly"]) == 2
    assert {p["product_id"]: p["quantity"] for p in chart["top_products"]} == {
        env["products"]["a_goods"]: 2,
        env["products"]["a_water"]: 3,
    }
    assert sum(allocation["cents"] for allocation in chart["allocation"]) == goods["total_cents"]

    _, records = req(env, "GET", "/store/ticket-redemptions", actor="store_a", expected=200)
    assert records["data"]["stats"]["outstanding"] == 3
