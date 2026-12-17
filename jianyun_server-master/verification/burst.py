"""Synchronized, single-record contention cases on the disposable loopback fixture.

This verifies exact business rejections and database state, separately from the
normal-traffic k6 scenarios. Do not classify expected 403 / 409 as 2xx successes.
"""

import datetime
import json
import math
import time
from collections import Counter

from application import ROOT, application
from business import APPS, DEL, goods, make_water, race

N = 100


def group(api, role):
    people = []
    for i in range(N):
        name = f"burst_{role}_{i:03d}"
        api.account(name, "rider" if role == "rider" else "user")
        if role in ("manager", "finance"):
            department = "运营部" if role == "manager" else "财务部"
            api.call("/work/staff/" + name, "demo_admin", {"duties": [role], "department": department}, "PUT")
        people.append(name)
    assert len({api.tokens[p] for p in people}) == N
    return people


def compete(results, name, people, request, count, expected, code):
    assert len(people) == len(set(people)) == N
    started = [0] * N
    finished = [0] * N

    def attempt(index):
        started[index] = time.perf_counter_ns()
        try:
            return request(people[index])
        finally:
            finished[index] = time.perf_counter_ns()

    responses = race(N, attempt)
    states = Counter((status, body.get("error", {}).get("code")) for status, body in responses)
    assert states == Counter({(200, None): count, (expected, code): N - count}), (name, states)
    # This is client-side overlap, not a measurement of simultaneous database transactions.
    timeline = sorted([(v, 1) for v in started] + [(v, -1) for v in finished])
    peak = active = 0
    for _, delta in timeline:
        active += delta
        peak = max(active, peak)
    assert active == 0 and peak > 1
    latencies = sorted((end - start) / 1e6 for start, end in zip(started, finished, strict=True))
    stats = {
        "case": name,
        "actors": N,
        "accepted": count,
        "refused": N - count,
        "http": expected,
        "reason": code,
        "peak": peak,
        "window_ms": round((max(started) - min(started)) / 1e6, 2),
        "p95_ms": round(latencies[math.ceil(0.95 * N) - 1], 2),
    }
    print("Burst", json.dumps(stats), flush=True)
    results.append(stats)
    return [(actor, body["data"]) for actor, (status, body) in zip(people, responses, strict=True) if status == 200]


def delivery(api, results):
    riders = group(api, "rider")
    key = make_water(api, "burst-delivery", 2)
    api.call("/orders/" + key + "/sandbox-pay", "demo_user", {})
    api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
    path = DEL + "/" + key
    [(owner, response)] = compete(
        results, "accept", riders, lambda a: api.raw(path, a, {"action": "accept"}), 1, 409, "TASK_TAKEN"
    )
    assert response["phase"] == "accepted" and response["id"] == key
    assert api.query("SELECT status,rider_id FROM orders WHERE id=%s", (key,)) == (("delivering", owner),)
    assert api.query("SELECT actor_id FROM delivery_events WHERE order_id=%s AND event='accepted'", (key,)) == (
        (owner,),
    )
    assert api.query("SELECT rider_id,phase,version FROM delivery_proofs WHERE order_id=%s", (key,)) == (
        (owner, "accepted", 1),
    )
    assert api.call(DEL + "?tab=mine", owner)[0]["id"] == key
    assert not api.call(DEL + "?tab=pool", riders[0])
    [(loader, receipt)] = compete(
        results,
        "load",
        riders,
        lambda a: api.raw(path, a, {"action": "load", "version": 1, "units": 2}),
        1,
        403,
        "FORBIDDEN",
    )
    assert loader == owner and receipt["phase"] == "loaded"
    assert api.query("SELECT rider_id,loaded_units,version FROM delivery_proofs WHERE order_id=%s", (key,)) == (
        (owner, 2, 2),
    )
    api.call(path, owner, {"action": "depart", "version": 2})
    api.call(
        path,
        owner,
        {"action": "checkin", "version": 3, "coord_system": "gcj02", "latitude": 29.117, "longitude": 110.479},
    )
    api.call(path, owner, {"action": "sign", "version": 4, "receipt": "本人签收", "returned_buckets": 2})
    api.call("/orders/" + key + "/receive", "demo_user", {})
    assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (key,)) == 1
    assert api.scalar("SELECT SUM(amount_cents) FROM ledgers WHERE order_id=%s", (key,)) == 0
    api.passed("100 riders, one assignment, only the owner can load, one balanced settlement")
    batch = api.call(
        "/admin/paper-tickets/batches",
        "demo_admin",
        {"store_id": api.store, "product_id": api.water, "quantity": 1, "idempotency_key": "burst-paper-01"},
    )
    ticket, code = api.query("SELECT id,code FROM paper_tickets WHERE batch_id=%s", (batch["id"],))[0]
    redeem = "/paper-tickets/redeem"
    [(cashier, item)] = compete(
        results, "paper", riders, lambda a: api.raw(redeem, a, {"code": code}), 1, 409, "PAPER_TICKET_USED"
    )
    assert not item["already"] and api.call(redeem, cashier, {"code": code})["already"]
    assert (
        api.scalar("SELECT COUNT(*) FROM audit WHERE action='paper_ticket.redeem' AND entity_id=%s", (ticket,)) == 1
    )
    api.passed("100 distinct operators, one redemption, replay acknowledged without repeat debit")


def approvals(api, results):
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    api.call(
        "/work/budget",
        "demo_admin",
        {"department": "运营部", "city_id": api.city, "limit_cents": 16850, "period": today.strftime("%Y-%m")},
        "PUT",
    )
    submitted = api.call(
        APPS,
        "employee",
        {
            "idempotency_key": "synced-expense-01",
            "form": {
                "kind": "expenses",
                "title": "门店价签报销",
                "reason": "更新价签",
                "category": "办公",
                "date": str(today),
                "invoice": "BURST-INVOICE-01",
                "payee": "陈悦",
                "amount_cents": 16850,
            },
        },
    )
    assert submitted["held_cents"] == 16850
    key = submitted["id"]
    path = APPS + "/" + key
    for version, role in enumerate(("manager", "finance"), 1):
        people = group(api, role)
        decision = {"action": "approve", "version": version, "note": "审核通过"}
        [(actor, row)] = compete(
            results, role, people, lambda a, body=decision: api.raw(path + "/decision", a, body), 1, 409, "STALE"
        )
        assert row["version"] == version + 1 and row["stage"] == ("finance" if version == 1 else "")
        assert api.query(
            "SELECT actor_id FROM work_actions WHERE application_id=%s AND version=%s", (key, version + 1)
        ) == ((actor,),)
    assert api.call(path, "employee")["status"] == 2
    assert api.scalar("SELECT COUNT(*) FROM work_actions WHERE application_id=%s", (key,)) == 3
    assert api.query("SELECT amount_cents FROM work_payment_drafts WHERE application_id=%s", (key,)) == ((16850,),)
    assert api.query(
        "SELECT held_cents,used_cents FROM work_budgets WHERE department='运营部' AND city_id=%s AND period=%s",
        (api.city, today.strftime("%Y-%m")),
    ) == ((0, 16850),)
    api.passed("100 managers then 100 financial reviewers, one decision at each stage and one payment draft")


def stock(api, results):
    buyers = group(api, "buyer")
    units = 20
    api.query("UPDATE products SET stock=%s WHERE id=%s", (units, api.other))

    def submit(actor):
        return api.raw("/orders", actor, goods(api, "stock-" + actor, 1, api.other, "addr_" + actor))

    orders = compete(results, "stock", buyers, submit, units, 409, "OUT_OF_STOCK")
    assert len({record["checkout_id"] for _, record in orders}) == units
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.other,)) == 0
    assert api.scalar("SELECT COUNT(*) FROM orders WHERE LEFT(user_id,12)='burst_buyer_'") == units
    for actor, checkout in orders:
        [order] = checkout["orders"]
        api.call("/orders/" + order["id"] + "/cancel", actor, {})
        assert api.query("SELECT COUNT(*),SUM(delta) FROM inventory WHERE order_id=%s", (order["id"],)) == ((2, 0),)
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.other,)) == units
    api.passed("100 buyers for 20 items, 20 unique purchases, 20 cancellations and full inventory restoration")


def validate(results):
    expected = [
        ("accept", 1, 409, "TASK_TAKEN"),
        ("load", 1, 403, "FORBIDDEN"),
        ("paper", 1, 409, "PAPER_TICKET_USED"),
        ("manager", 1, 409, "STALE"),
        ("finance", 1, 409, "STALE"),
        ("stock", 20, 409, "OUT_OF_STOCK"),
    ]
    assert len(results) == len(expected)
    for row, (key, count, http, reason) in zip(results, expected, strict=True):
        assert (
            row["case"] == key and row["actors"] == N and row["accepted"] == count and row["refused"] == N - count
        )
        assert row["http"] == http and row["reason"] == reason
        assert 1 < row["peak"] <= N and row["p95_ms"] > 0 and row["window_ms"] > 0


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with application() as mall:
        summary = []
        delivery(mall, summary)
        approvals(mall, summary)
        stock(mall, summary)
        validate(summary)
        (ROOT / "target" / "burst-results.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
