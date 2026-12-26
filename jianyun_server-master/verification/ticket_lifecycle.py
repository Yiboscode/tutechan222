"""Water-ticket acceptance with a new loopback MySQL + test JAR. No external target option."""
from application import application
from business import exactly, make_water, race, tickets
from r8_commerce import ticket_refunds


def paper(api):
    base = "/admin/paper-tickets"
    issue = {"store_id": api.store, "product_id": api.water, "quantity": 2}
    api.call(base + "/batches", "demo_admin", {
        **issue, "product_id": api.goods, "idempotency_key": "bad-product"
    }, expected=409, code="PAPER_TICKET_PRODUCT")
    batches = exactly(race(12, lambda i: api.raw(base + "/batches", "demo_admin", {
        **issue, "idempotency_key": f"parallel-batch-{i}"
    })), 12)
    assert len({b["first_serial"] for b in batches}) == 12
    rows = api.query("SELECT id,code FROM paper_tickets WHERE batch_id=%s ORDER BY seq", (batches[0]["id"],))
    (ticket, code), (second, other) = rows
    path = "/paper-tickets/redeem"
    api.call(path, "demo_merchant", {"code": code}, expected=403)
    api.call(path, "otherstore", {"code": code}, expected=403, code="PAPER_TICKET_STORE")
    api.call(path, "demo_rider", {"code": None}, expected=400, code="PAPER_TICKET_CODE")
    api.query("UPDATE stores SET active=0 WHERE id=%s", (api.store,))
    try:
        api.call(path, "demo_rider", {"code": code}, expected=409, code="PAPER_TICKET_STORE_INACTIVE")
    finally:
        api.query("UPDATE stores SET active=1 WHERE id=%s", (api.store,))
    lookup = "/paper-tickets/lookup?code=" + code
    assert api.call(lookup, "demo_store")["can_redeem"]
    void = {"reason": "联调撤回未发放票"}
    for _ in range(2):
        assert api.call(base + "/" + ticket + "/void", "demo_admin", void)["status"] == "void"
    assert not api.call(lookup, "demo_store")["can_redeem"]
    api.call(path, "demo_store", {"code": code}, expected=409, code="PAPER_TICKET_VOID")
    row = api.call(base + "?q=" + batches[0]["first_serial"], "demo_admin")
    assert row["total"] == 1 and row["items"][0]["status"] == "void"
    replies = race(2, lambda i: api.raw(path, "demo_store", {"code": other}) if i else
                   api.raw(base + "/" + second + "/void", "demo_admin", void))
    result = api.scalar("SELECT status FROM paper_tickets WHERE id=%s", (second,))
    assert result in ("redeemed", "void")
    exactly(replies, 1, "PAPER_TICKET_USED" if result == "redeemed" else "PAPER_TICKET_VOID")
    assert api.scalar("SELECT COUNT(*) FROM audit WHERE action IN ('paper_ticket.void','paper_ticket.redeem') "
                      "AND entity_id IN (%s,%s)", (ticket, second)) == 2
    api.passed("12 concurrent paper batches, store scope, disabled store, idempotent void, serial lookup and void vs redeem")


def electronic(api):
    holder = "/water/tickets/holder-code"
    staff = "/staff/water-tickets"
    redeem = staff + "/redeem"
    user = "demo_user"
    api.call("/water/tickets/redeem", user, {}, expected=410, code="TICKET_FLOW_CHANGED")
    api.call("/water/tickets/store", user, expected=410, code="TICKET_FLOW_CHANGED")
    orders = [make_water(api, f"two-stores-{i}", 2, "tickets") for i in range(2)]
    api.call(holder, user, expected=409, code="NO_TICKETS")
    for order in orders:
        api.call("/orders/" + order + "/sandbox-pay", user, {})
    # Two same-city issuing stores. Give the first order a deterministic FIFO position.
    api.query("UPDATE orders SET paid_at=paid_at-5 WHERE id=%s", (orders[0],))
    api.query("UPDATE orders SET store_id='second-store' WHERE id=%s", (orders[1],))
    issued = exactly(race(12, lambda i: api.raw(holder, user)), 12)
    assert len({r["code"] for r in issued}) == 1
    old = issued[0]["code"]
    code = api.call(holder + "?refresh=1", user)["code"]
    payload = {"code": old, "quantity": 1, "idempotency_key": "ticket-verify-retry"}
    api.call(redeem, "demo_rider", payload, expected=404, code="HOLDER_CODE")
    api.query("UPDATE ticket_holder_codes SET expires_at=UNIX_TIMESTAMP()-1 WHERE code=%s", (code,))
    api.call(redeem, "demo_rider", {**payload, "code": code}, expected=409, code="HOLDER_CODE_EXPIRED")
    code = api.call(holder, user)["code"]
    payload.update(code=code, quantity=3)
    lookup = staff + "/lookup?code=" + code
    for actor, count in [("rider3", 0), ("demo_store", 2), ("otherstore", 2), ("demo_rider", 4)]:
        result = api.call(lookup, actor)
        assert result["remaining"] == count and result["outside_scope"] == 4 - count
        assert "*" in result["customer"]["name"] and "*" in result["customer"]["phone_masked"]
    for actor in ("demo_merchant", "demo_admin", "demo_user"):
        api.call(redeem, actor, payload, expected=403, code="TICKET_STAFF")
        api.call(staff + "/records", actor, expected=403, code="TICKET_STAFF")
    for count in [0, -1, 1.5, 101, "1", True]:
        api.call(redeem, "demo_store", {**payload, "quantity": count}, expected=400, code="VALIDATION")
    api.call(redeem, "demo_store", payload, expected=409, code="NO_TICKETS")
    assert api.call("/water", user)["tickets"]["total"] == 4
    api.passed("Unpaid tickets, retired flows, concurrent issue, rotation, expiry, masked identity, cross-store and quantity checks")

    receipt = api.call(redeem, "demo_rider", payload)
    assert [r["quantity"] for r in receipt["lines"]] == [2, 1]
    assert receipt["remaining"] == receipt["total_remaining"] == 1
    batch = receipt["batch_id"]
    history = api.call("/water", user)["tickets"]["redemptions"]
    assert {r["store_id"]: r["quantity"] for r in history if r["batch_id"] == batch} == {api.store: 2, "second-store": 1}
    records = api.call(staff + "/records", "demo_rider")
    assert [r["quantity"] for r in records["items"] if r["batch_id"] == batch] == [3]
    assert all(r["batch_id"] != batch for r in api.call(staff + "/records", "demo_store")["items"])
    next_code = api.call(holder + "?refresh=1", user)["code"]
    assert api.call(redeem, "demo_rider", payload) == receipt
    api.call(redeem, "demo_rider", {**payload, "quantity": 1}, expected=409, code="IDEMPOTENCY_CONFLICT")
    remaining = {"code": next_code, "quantity": 1, "idempotency_key": "remaining-coupon"}
    refund = api.call("/orders/" + orders[1] + "/refunds", user, {"reason": "联调核销期间冻结"})
    api.call(redeem, "otherstore", remaining, expected=409, code="NO_TICKETS")
    api.call("/refunds/" + refund["id"] + "/decision", "demo_admin", {"approve": False, "note": "联调恢复"})
    assert api.call(redeem, "otherstore", remaining)["total_remaining"] == 0
    assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id IN (%s,%s)", tuple(orders)) == 2
    assert not api.query("SELECT event_key FROM ledgers GROUP BY event_key HAVING SUM(amount_cents)<>0")
    api.passed("Multi-store FIFO, buyer/staff history, receipt recovery after rotation, refund freeze and rejection, ledger reconciliation")


def run(api):
    assert api.scalar("SELECT DATABASE()") == "mall_test" and api.origin.startswith("http://127.0.0.1:")
    ticket_refunds(api)
    tickets(api)
    api.query("INSERT INTO stores (id,name,city_id) VALUES ('second-store','联调分店',%s)", (api.city,))
    api.account("otherstore", role="store")
    api.query("UPDATE users SET store_id='second-store' WHERE id='otherstore'")
    paper(api)
    electronic(api)


if __name__ == "__main__":
    with application() as api:
        run(api)
