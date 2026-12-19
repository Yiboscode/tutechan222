"""Run with python verification/business.py from the Java project. All fixture data is disposable."""

import datetime
import secrets
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from application import application
from materials import verify as verify_materials

N = 16
APPS = "/work/applications"
DEL = "/work/deliveries"
F = {
    "kind": "leave",
    "title": "家庭事务",
    "reason": "已完成当日工作交接",
    "deputy": "林敏",
    "start": "2026-12-20",
    "end": "2026-12-22",
    "leave_type": "事假",
}


def race(n, call):
    gate = threading.Barrier(n)

    def participant(index):
        gate.wait(10)
        status, payload, _ = call(index)
        if status >= 500:
            raise AssertionError((index, status, payload.get("error")))
        return status, payload

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(participant, range(n)))


def exactly(results, successes, failure_code=None):
    """All rejections have to be the expected business conflict, not an incidental error."""
    assert Counter(r[0] for r in results) == Counter({200: successes, 409: len(results) - successes}), [
        (s, d.get("error", {}).get("code")) for s, d in results
    ]
    for status, payload in results:
        if status == 409 and failure_code:
            assert payload["error"]["code"] == failure_code, payload["error"]
    return [payload["data"] for status, payload in results if status == 200]


def goods(api, key, count=1, product=None, address=None):
    return {
        "items": [{"product_id": product or api.goods, "quantity": count}],
        "address_id": address or api.address,
        "idempotency_key": key,
    }


def make_water(api, key, quantity=2, kind="orders"):
    return api.call(
        "/water/" + kind,
        "demo_user",
        {"product_id": api.water, "address_id": api.address, "quantity": quantity, "idempotency_key": key},
    )["orders"][0]["id"]


def permission(api):
    api.call("/work/me", expected=401)
    api.call("/work/summary", expected=401)
    assert api.call("/work/summary", "demo_user") == {}
    api.call(APPS, "demo_user", expected=403, code="NO_STAFF")
    api.call("/work/riders", "employee", expected=403)
    api.call("/work/staff/employee", "employee", {"duties": ["manager"], "department": "运营部"}, "PUT", 403)
    api.call("/work/staff/employee", "demo_admin", {"duties": ["admin"], "department": "运营部"}, "PUT", 400)
    assert api.call("/work/staff?username=employee", "demo_admin")["duties"] == ["employee"]
    api.call(APPS, "employee", {"form": F, "idempotency_key": "test-123", "applicant_id": "manager"}, expected=400)
    api.call(
        APPS,
        "employee",
        {"form": F, "idempotency_key": "test-124"},
        expected=403,
        code="ORIGIN",
        headers={"Origin": "https://invalid.example"},
    )
    _, data, headers = api.raw("/auth/login", body={"username": "employee", "password": api.password})
    cookie = headers["Set-Cookie"].split(";")[0]
    api.call(
        APPS, body={"form": F, "idempotency_key": "test-125"}, headers={"Cookie": cookie}, expected=403, code="CSRF"
    )
    assert data["data"]["csrf_token"]
    api.passed("Server-side duties, bearer, cookie, origin and CSRF checks")


def onboarding(api):
    info = {"role": "rider", "city_id": api.city, "name": "王师傅", "username": "new_rider_check"}
    api.call("/admin/users", "employee", info, expected=403)
    api.call(
        "/admin/users", "demo_admin", {k: v for k, v in info.items() if k != "city_id"}, expected=400, code="CITY"
    )
    account = api.call("/admin/users", "demo_admin", info)
    api.call("/admin/users", "demo_admin", info, expected=409, code="USERNAME_EXISTS")
    login = {"username": info["username"], "password": account["temporary_password"], "client": "bearer"}
    session = api.call("/auth/login", body=login)
    assert session["user"]["must_change_password"] is True
    api.tokens["new"] = session["token"]
    api.call("/work/me", "new", expected=403, code="MUST_CHANGE_PASSWORD")
    password = secrets.token_hex(16) + "Az!"
    api.call("/auth/password", "new", {"old_password": login["password"], "new_password": password})
    relog = api.call("/auth/login", body={**login, "password": password})
    api.tokens["new"] = relog["token"]
    assert api.call("/work/me", "new")["role"] == "rider"
    assert any(r["id"] == account["id"] for r in api.call("/work/riders", "dispatcher"))
    api.call("/admin/users/" + account["id"], "demo_admin", {"active": False}, "PATCH")
    api.call("/work/me", "new", expected=401)
    assert not any(r["id"] == account["id"] for r in api.call("/work/riders", "dispatcher"))
    api.passed("Only admins create city riders, mandatory initial password change, deactivation revokes access")


def approvals(api):
    payload = {"form": F, "idempotency_key": "leave-0001"}
    rows = exactly(race(N, lambda i: api.raw(APPS, "employee", payload)), N)
    assert len({row["id"] for row in rows}) == 1
    key = rows[0]["id"]
    base = APPS + "/" + key
    action = base + "/decision"
    assert [r["id"] for r in api.call(APPS, "manager")] == [key]
    assert api.call(APPS, "othermgr") == api.call(APPS, "outside") == []
    assert api.call(APPS + "?tab=mine", "employee")[0]["title"] == F["title"]
    api.call(
        APPS, "employee", {**payload, "form": {**F, "title": "改动"}}, expected=409, code="IDEMPOTENCY_CONFLICT"
    )
    api.call(base, "othermgr", expected=403)
    for actor in ("employee", "othermgr", "outside", "finance"):
        api.call(action, actor, {"action": "approve", "version": 1}, expected=403)
    api.passed("16 duplicate applications create exactly one form; applicant, department and city separation")
    assert api.call("/work/summary", "manager") == {"pending": 1, "revision": 0}
    for name in ("employee", "othermgr", "outside", "finance"):
        assert api.call("/work/summary", name) == {"pending": 0, "revision": 0}
    chosen = exactly(
        race(N, lambda i: api.raw(action, ("manager", "backupmgr")[i % 2], {"action": "approve", "version": 1})),
        1,
        "STALE",
    )
    assert chosen[0]["stage"] == "hr" and len(chosen[0]["history"]) == 2
    assert api.call(APPS, "hr_staff")[0]["id"] == key
    assert len(api.call(APPS + "?tab=done", "manager")) + len(api.call(APPS + "?tab=done", "backupmgr")) == 1
    updated = api.call(action, "hr_staff", {"action": "return", "version": 2, "note": "请补充交接人"})
    assert updated["stage"] == "revision"
    assert api.call("/work/summary", "employee") == {"pending": 0, "revision": 1}
    assert api.call("/work/summary", "hr_staff") == {"pending": 0, "revision": 0}
    assert [a["id"] for a in api.call(APPS + "?tab=revision", "employee")] == [key]
    assert not api.call(APPS + "?tab=revision", "hr_staff")
    updated = api.call(
        action, "employee", {"action": "resubmit", "version": 3, "form": {**F, "deputy": "陈宇"}, "note": "已修改"}
    )
    assert updated["stage"] == "manager"
    api.call(action, "manager", {"action": "approve", "version": 4})
    final = api.call(action, "hr_staff", {"action": "approve", "version": 5})
    assert final["status"] == 2 and final["stage"] == "" and len(final["history"]) == 6
    assert api.call("/work/summary", "employee") == {"pending": 0, "revision": 0}
    api.passed("Work summary is scoped to city, department and reviewer; revisions appear only for the applicant")
    api.call(action, "employee", {"action": "withdraw", "version": 6, "note": "取消"}, expected=409)
    assert api.scalar("SELECT COUNT(*) FROM work_actions WHERE application_id=%s AND version=2", (key,)) == 1
    api.passed("16 simultaneous decisions, one version increment; HR revision, resubmission and final audit")
    exp = {
        "kind": "expenses",
        "title": "门店物料报销",
        "reason": "门店指引",
        "category": "办公",
        "invoice": "FP0001",
        "payee": "陈悦",
        "date": "2026-12-13",
        "amount_cents": 10000,
    }
    period = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m")
    budget = {"city_id": api.city, "department": "运营部", "period": period, "limit_cents": 10000}
    api.call("/work/budget", "demo_admin", budget, "PUT")
    pair = exactly(
        race(
            2,
            lambda i: api.raw(
                APPS,
                ("employee", "manager")[i],
                {"form": {**exp, "invoice": "FP00" + str(i)}, "idempotency_key": f"expense-test-{i}"},
            ),
        ),
        2,
    )
    first, second = sorted(pair, key=lambda row: row["held_cents"], reverse=True)
    assert first["stage"] == "manager" and second["stage"] == "budget"
    addr = lambda row: APPS + "/" + row["id"] + "/decision"
    api.call(addr(second), "budget", {"action": "approve", "version": 1}, expected=409, code="BUDGET")
    api.call(addr(first), "backupmgr", {"action": "approve", "version": 1})
    exactly(race(N, lambda i: api.raw(addr(first), "finance", {"action": "approve", "version": 2})), 1, "STALE")
    assert api.scalar("SELECT COUNT(*) FROM work_payment_drafts") == 1
    assert api.query("SELECT held_cents,used_cents FROM work_budgets")[0] == (0, 10000)
    api.call("/work/budget", "demo_admin", {**budget, "limit_cents": 20000}, "PUT")
    api.call(addr(second), "budget", {"action": "approve", "version": 1})
    applicant = "employee" if second["applicant_id"] == "employee" else "manager"
    api.call(addr(second), applicant, {"action": "withdraw", "version": 2, "note": "撤回重填"})
    assert api.query("SELECT held_cents,used_cents FROM work_budgets")[0] == (0, 10000)
    rejected = api.call(APPS, "employee", {"form": exp, "idempotency_key": "expense-reject"})
    api.call(addr(rejected), "manager", {"action": "reject", "version": 1, "note": "票据有误"})
    assert api.query("SELECT held_cents,used_cents FROM work_budgets")[0] == (0, 10000)
    api.passed("Contended budget, rejected overdraw, one finance draft, release on rejection/withdrawal")


def office_routes(api):
    dates = {"start": F["start"], "end": F["end"]}
    cases = [
        (
            {
                "kind": "outing",
                "date": F["start"],
                "start_time": "08:00",
                "end_time": "11:00",
                "destination": "门店",
            },
            ["manager"],
        ),
        (
            {
                "kind": "seal",
                "date": F["start"],
                "document": "采购协议",
                "seal": "合同章",
                "copies": 2,
                "direction": "对外送达",
            },
            ["manager", "legal"],
        ),
        (
            {
                "kind": "purchase",
                "date": F["start"],
                "category": "服务",
                "item": "设备保养",
                "quantity": 2,
                "price_cents": 2250,
                "supplier": "长沙维保",
            },
            ["manager", "buyer", "legal", "finance"],
        ),
        (
            {
                "kind": "contracts",
                **dates,
                "category": "合作协议",
                "revision": "v2",
                "amount_cents": 10000000,
                "risk": "低",
                "counterparty": "湖南经销处",
            },
            ["manager", "legal", "risk"],
        ),
        (
            {"kind": "trip", **dates, "amount_cents": 500000, "transport": "高铁", "destination": "长沙"},
            ["manager", "finance"],
        ),
    ]
    for form, route in cases:
        full = {"title": "申请 " + form["kind"], "reason": "门店巡检", **form}
        payload = {"form": full, "idempotency_key": "audit-route-" + form["kind"]}
        row = api.call(APPS, "employee", payload)
        assert row["route"] == route
        detail = APPS + "/" + row["id"]
        for index, role in enumerate(route):
            assert row["stage"] == role
            assert any(it["id"] == row["id"] and it["can_review"] for it in api.call(APPS, role))
            row = api.call(detail + "/decision", role, {"action": "approve", "version": index + 1})
        assert row["status"] == 2 and row["version"] == len(route) + 1
        assert api.call(APPS, "employee", payload)["id"] == row["id"]
        assert len(api.call(detail, "employee")["history"]) == len(route) + 1
        drafts = api.query(
            "SELECT amount_cents,payee FROM work_payment_drafts WHERE application_id=%s", (row["id"],)
        )
        assert drafts == (((4500, "长沙维保"),) if form["kind"] == "purchase" else ())
    assert api.query("SELECT held_cents,used_cents FROM work_budgets")[0] == (0, 14500)
    api.passed(
        "Outing, seal, service procurement, high-value contract and trip routes; purchase amount recomputed by server"
    )


def revocation(api):
    row = api.call(APPS, "employee", {"idempotency_key": "revoke-check", "form": F})
    path = APPS + "/" + row["id"] + "/decision"
    attempt = {"action": "approve", "version": 1}
    api.db.begin()
    try:
        api.scalar("SELECT version FROM work_applications WHERE id=%s FOR UPDATE", (row["id"],))
        holder = api.scalar("SELECT CONNECTION_ID()")
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(api.raw, path, "backupmgr", attempt)
            try:
                for _ in range(100):
                    if api.scalar(
                        """SELECT COUNT(*) FROM performance_schema.data_lock_waits w
                        JOIN performance_schema.threads t ON t.THREAD_ID=w.BLOCKING_THREAD_ID
                        WHERE t.PROCESSLIST_ID=%s""",
                        (holder,),
                    ):
                        break
                    time.sleep(0.03)
                else:
                    raise AssertionError("Reviewer did not enter the row-lock queue")
                api.call("/work/staff/backupmgr", "demo_admin", {"duties": []}, "PUT")
            finally:
                api.db.rollback()
            status, payload, _ = pending.result()
        assert status == 403 and payload["error"]["code"] == "NO_STAFF", (status, payload.get("error"))
        assert api.call(APPS + "/" + row["id"], "employee")["version"] == 1
        api.call(path, "employee", {"action": "withdraw", "version": 1, "note": "撤回"})
        api.call("/work/staff/backupmgr", "demo_admin", {"department": "运营部", "duties": ["manager"]}, "PUT")
    finally:
        api.db.rollback()
    api.passed("A queued approval is denied after revocation, with no state or history mutation")


def settlement(api):
    def snapshot():
        return tuple(api.scalar("SELECT COUNT(*) FROM " + t) for t in ("orders", "inventory", "idempotency")) + (
            api.query("SELECT id,stock FROM products ORDER BY id"),
        )

    user = "demo_user"
    body = goods(api, "settle-retry")
    body["from_cart"] = True
    body["items"] += [{"product_id": api.goods, "quantity": 2}, {"product_id": api.other, "quantity": 1}]
    api.call("/cart/items", user, {"product_id": api.goods, "quantity": 3})
    immediate = api.call("/orders", user, goods(api, "direct-keeps-cart"))
    assert api.call("/cart", user)["items"][0]["quantity"] == 3
    api.call("/orders/" + immediate["orders"][0]["id"] + "/cancel", user, {})
    api.call("/orders", user, {**body, "from_cart": "true"}, expected=400, code="CART_SOURCE")
    api.call("/cart/items", user, {"product_id": api.other, "quantity": 1})
    path = "/orders/settlement?kind=goods"
    initial = snapshot()
    first = api.call(path, user, body)
    assert len(first["groups"]) == 2 and first["quantity"] == 4 and len(first["quote_hash"]) == 64
    assert len(api.call("/cart", user)["items"]) == 2
    api.call(path, "employee", body, expected=403, code="ADDRESS")
    api.call(path, user, {**body, "total_cents": 1}, expected=400, code="UNKNOWN_FIELDS")
    api.call(
        path, user, {**body, "items": [{"product_id": api.water, "quantity": 1}]}, expected=400, code="PRODUCT_KIND"
    )
    assert snapshot() == initial
    api.query("UPDATE products SET price_cents=price_cents+1 WHERE id=%s", (api.goods,))
    try:
        api.call("/orders", user, {**body, "quote_hash": first["quote_hash"]}, expected=409, code="QUOTE_CHANGED")
        assert snapshot() == initial and len(api.call("/cart", user)["items"]) == 2
        refreshed = api.call(path, user, body)
        assert (
            refreshed["total_cents"] == first["total_cents"] + 3 and refreshed["quote_hash"] != first["quote_hash"]
        )
        request = {**body, "quote_hash": refreshed["quote_hash"]}
        api.call("/cart/items/" + api.goods, user, {"quantity": 2}, method="PATCH")
        api.call("/orders", user, request, expected=409, code="CART_CHANGED")
        assert snapshot() == initial
        api.call("/cart/items", user, {"product_id": api.goods, "quantity": 2})
        result = api.call("/orders", user, request)
        assert (
            result["total_cents"]
            == refreshed["total_cents"]
            == sum(group["total_cents"] for group in result["orders"])
        )
        left = api.call("/cart", user)["items"]
        assert len(left) == 1 and left[0]["id"] == api.goods and left[0]["quantity"] == 1
        api.call("/cart/items/" + api.goods, user, method="DELETE")
    finally:
        api.query("UPDATE products SET price_cents=price_cents-1 WHERE id=%s", (api.goods,))
    assert api.call("/orders", user, request)["checkout_id"] == result["checkout_id"]
    for order in result["orders"]:
        api.call("/orders/" + order["id"] + "/cancel", user, {})
    assert snapshot()[-1] == initial[-1]
    api.passed(
        "Yudao settlement with two merchants, merged quantities and cart, stale quote rollback, replay after repricing"
    )
    for kind, endpoint in (("water", "/water/orders"), ("ticket", "/water/tickets")):
        selection = {"product_id": api.water, "quantity": 1, "address_id": api.address}
        estimate = api.call("/orders/settlement?kind=" + kind, user, selection)
        chosen = {**selection, "idempotency_key": "ticket-vs-water-" + kind, "quote_hash": estimate["quote_hash"]}
        wrong = "/water/tickets" if kind == "water" else "/water/orders"
        api.call(wrong, user, chosen, expected=409, code="QUOTE_CHANGED")
        purchased = api.call(endpoint, user, chosen)
        assert purchased["total_cents"] == estimate["total_cents"] and estimate["store_id"] == api.store
        api.call("/orders/" + purchased["orders"][0]["id"] + "/cancel", user, {})
    assert snapshot()[-1] == initial[-1]
    api.passed("Delivery and ticket quotes are not interchangeable; previews leave stock unchanged")


def trade(api):
    stock = lambda p: api.scalar("SELECT stock FROM products WHERE id=%s", (p,))
    start = stock(api.goods)
    result = exactly(race(N, lambda i: api.raw("/orders", "demo_user", goods(api, "same-request", 2))), N)
    ids = {res["orders"][0]["id"] for res in result}
    assert len(ids) == 1 and stock(api.goods) == start - 2
    order = next(iter(ids))
    api.call("/orders", "demo_user", goods(api, "same-request", 3), expected=409, code="IDEMPOTENCY_CONFLICT")
    exactly(race(N, lambda i: api.raw("/orders/" + order + "/cancel", "demo_user", {})), N)
    assert stock(api.goods) == start
    assert api.query("SELECT COUNT(*),SUM(delta) FROM inventory WHERE order_id=%s", (order,))[0] == (2, 0)
    api.passed("16 same-key checkouts and 16 cancellations create one order and one compensating entry")
    for i in range(N):
        api.account(f"shopper{i}")
    api.query("UPDATE products SET stock=5 WHERE id=%s", (api.other,))
    result = exactly(
        race(
            N,
            lambda i: api.raw(
                "/orders", f"shopper{i}", goods(api, "inventory-race-" + str(i), 1, api.other, f"addr_shopper{i}")
            ),
        ),
        5,
        "OUT_OF_STOCK",
    )
    assert stock(api.other) == 0 and len({r["checkout_id"] for r in result}) == 5
    pair = goods(api, "split-rollback")
    pair["items"].append({"product_id": api.other, "quantity": 1})
    before = api.scalar("SELECT COUNT(*) FROM orders")
    api.call("/orders", "demo_user", pair, expected=409, code="OUT_OF_STOCK")
    assert stock(api.goods) == start and api.scalar("SELECT COUNT(*) FROM orders") == before
    api.passed("16 buyers compete for 5 units; five sales, zero oversell, split-order rollback")
    api.query("UPDATE products SET stock=100 WHERE id=%s", (api.other,))
    split = api.call("/orders", "demo_user", pair)
    assert len(split["orders"]) == 2 and split["total_cents"] == 19600
    for part in split["orders"]:
        api.call("/orders/" + part["id"] + "/cancel", "demo_user", {})
    assert stock(api.goods) == start and stock(api.other) == 100
    api.passed("Two merchants split by seller; retry after rollback and complete stock restoration")


def independent_writes(api):
    # Deliberately occupy the legacy database-wide lock on this isolated fixture. Unrelated
    # checkout and cancellation must still commit, even when a maintenance job owns it.
    name = api.scalar("SELECT CONCAT('mall-java-write:',LEFT(SHA2(DATABASE(),256),40))")
    assert api.scalar("SELECT GET_LOCK(%s,0)", (name,)) == 1
    try:
        key = api.call("/orders", "demo_user", goods(api, "independent-lock"))["orders"][0]["id"]
        api.call("/orders/" + key + "/cancel", "demo_user", {})
    finally:
        assert api.scalar("SELECT RELEASE_LOCK(%s)", (name,)) == 1
    # Hold one SKU row in a second connection while an unrelated order checks out.
    api.db.begin()
    try:
        api.scalar("SELECT stock FROM products WHERE id=%s FOR UPDATE", (api.goods,))
        key = api.call("/orders", "demo_user", goods(api, "unrelated-sku", product=api.other))["orders"][0]["id"]
        api.call("/orders/" + key + "/cancel", "demo_user", {})
    finally:
        api.db.rollback()
    before = api.query("SELECT id,stock FROM products WHERE kind='goods' ORDER BY id")

    def basket(i):
        payload = goods(api, "basket-" + str(i))
        payload["items"].append({"product_id": api.other, "quantity": 1})
        if i % 2:
            payload["items"].reverse()
        return api.raw("/orders", "demo_user", payload)

    checkouts = exactly(race(N, basket), N)
    assert all(len(result["orders"]) == 2 for result in checkouts)
    assert api.query("SELECT id,stock FROM products WHERE kind='goods' ORDER BY id") == tuple(
        (k, v - N) for k, v in before
    )
    for idx in range(2):
        exactly(
            race(
                N,
                lambda i, idx=idx: api.raw(
                    "/orders/" + checkouts[i]["orders"][idx]["id"] + "/cancel", "demo_user", {}
                ),
            ),
            N,
        )
    assert api.query("SELECT id,stock FROM products WHERE kind='goods' ORDER BY id") == before
    assert api.scalar("SELECT COUNT(*) FROM idempotency WHERE response=''") == 0
    api.passed("Unrelated SKU independent of legacy lock; 16 reversed two-merchant baskets and 32 cancellations")


def concurrent_expiry(api):
    before = api.query("SELECT id,stock FROM products WHERE kind='goods' ORDER BY id")
    ids = []
    for index in range(3):
        cart = goods(api, "timed-order-" + str(index))
        cart["items"].append({"product_id": api.other, "quantity": 2})
        if index % 2:
            cart["items"].reverse()
        new = api.call("/orders", "demo_user", cart)
        ids.extend(o["id"] for o in new["orders"])
    marks = ",".join(["%s"] * len(ids))
    api.query(f"UPDATE orders SET expires_at=UNIX_TIMESTAMP()-60 WHERE id IN ({marks})", tuple(ids))
    submitted = exactly(race(N, lambda i: api.raw("/orders", "demo_user", goods(api, f"expiry-create-{i}"))), N)
    assert api.scalar(f"SELECT COUNT(*) FROM orders WHERE status='cancelled' AND id IN ({marks})", tuple(ids)) == 6
    assert api.query(f"SELECT COUNT(*),SUM(delta) FROM inventory WHERE order_id IN ({marks})", tuple(ids))[0] == (
        12,
        0,
    )
    exactly(
        race(N, lambda i: api.raw("/orders/" + submitted[i]["orders"][0]["id"] + "/cancel", "demo_user", {})), N
    )
    assert api.query("SELECT id,stock FROM products WHERE kind='goods' ORDER BY id") == before
    api.passed("Six expired suborders restored exactly once during 16 fresh simultaneous checkouts")
    paid = 0
    for i in range(8):
        order = api.call("/orders", "demo_user", goods(api, f"pay-vs-cancel-{i}"))["orders"][0]
        pid = order["id"]
        result = race(
            2, lambda j, pid=pid: api.raw("/orders/" + pid + ("/cancel" if j else "/sandbox-pay"), "demo_user", {})
        )
        exactly(result, 1, "ORDER_STATE")
        won = result[0][0] == 200
        paid += int(won)
        assert api.scalar("SELECT status FROM orders WHERE id=%s", (pid,)) == ("paid" if won else "cancelled")
        assert api.scalar("SELECT SUM(delta) FROM inventory WHERE order_id=%s", (pid,)) == (-1 if won else 0)
        assert api.scalar("SELECT COUNT(*) FROM ledgers WHERE order_id=%s", (pid,)) == (2 if won else 0)
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,)) == dict(before)[api.goods] - paid
    api.passed(
        "Eight payment/cancellation races, exactly one terminal action per order with matching inventory and ledger"
    )


def delivery(api):
    key = make_water(api, "community-flow")
    pay = f"/orders/{key}/sandbox-pay"
    exactly(race(N, lambda i: api.raw(pay, "demo_user", {})), 1, "ORDER_STATE")
    assert api.scalar("SELECT COUNT(*) FROM ledgers WHERE event_key=%s", ("payment:" + key,)) == 2
    api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
    row = api.call(DEL + "?tab=pool", "rider2")[0]
    assert row["id"] == key and "address" not in row and row["units"] == 2
    assert api.call(DEL + "?tab=pool", "rider3") == []
    assert api.call("/work/summary", "rider3") == {"pool": 0, "mine": 0}
    assert api.call("/work/summary", "demo_rider") == {"pool": 1, "mine": 0}
    assert api.call("/work/summary", "dispatcher") == {"pending": 0, "revision": 0, "assign": 1, "paused": 0}
    api.call(DEL + "?tab=pool&filter=paused", "demo_rider", expected=400)
    api.call(DEL + "?tab=station&filter=unknown", "dispatcher", expected=400)
    act = DEL + "/" + key
    api.call(act, "rider3", {"action": "accept"}, expected=403, code="CITY_SCOPE")
    api.call(act, "employee", {"action": "accept"}, expected=403)
    attempts = race(N, lambda i: api.raw(act, ("demo_rider", "rider2")[i % 2], {"action": "accept"}))
    exactly(attempts, 1, "TASK_TAKEN")
    owner = ("demo_rider", "rider2")[next(i for i, (s, _) in enumerate(attempts) if s == 200) % 2]
    other = "rider2" if owner == "demo_rider" else "demo_rider"
    assert api.call(DEL + "?tab=mine", other) == []
    assert api.call("/work/summary", owner) == {"pool": 0, "mine": 1}
    assert api.call("/work/summary", other) == {"pool": 0, "mine": 0}
    assert api.call("/work/summary", "warehouse") == {"pending": 0, "revision": 0, "load": 1}
    assert api.call(DEL + "?tab=station&filter=accepted", "warehouse")[0]["id"] == key
    assert not api.call(DEL + "?tab=station&filter=pool", "dispatcher")
    assert api.call(DEL + "?tab=mine", owner)[0]["address"]["detail"]
    selected = DEL + "?tab=mine&order_id=" + key
    assert [x["id"] for x in api.call(selected, owner)] == [key]
    assert not api.call(selected, other) and not api.call(selected, "rider3")
    assert not api.call(selected + "-stale", owner)
    api.call(DEL + "?tab=pool&order_id=" + key, owner, expected=400, code="FILTER")
    api.call(DEL + "?tab=station&order_id=" + key, "dispatcher", expected=400, code="FILTER")
    api.passed("Route stop opens a single live task, subject to assignment, city and task state")
    api.call(act, other, {"action": "load", "version": 1, "units": 2}, expected=403)
    api.call(act, owner, {"action": "load", "version": 1, "units": 1}, expected=409, code="COUNT")
    api.call("/delivery/tasks/" + key + "/complete", owner, {}, expected=409, code="PROOF_REQUIRED")
    api.call(act, "warehouse", {"action": "load", "version": 1, "units": 2})
    api.call(act, owner, {"action": "depart", "version": 2})
    check = {"action": "checkin", "version": 3, "coord_system": "gcj02", "latitude": 28.1, "longitude": 110.479}
    api.call(act, owner, check, expected=409, code="DISTANCE")
    api.call(act, owner, {"action": "issue", "version": 3, "note": "收货人暂不在家"})
    assert api.call(DEL + "?tab=station", "dispatcher")[0]["exception_note"] == "收货人暂不在家"
    assert api.call("/work/summary", "dispatcher")["paused"] == 1
    assert api.call("/work/summary", "warehouse")["load"] == 0
    assert api.call(DEL + "?tab=station&filter=paused", "dispatcher")[0]["id"] == key
    api.passed(
        "Station filters applied before pagination; pool, assigned, loading and paused counts follow the actual queue"
    )
    api.call(act, owner, {**check, "version": 4}, expected=409, code="PAUSED")
    api.call(act, "dispatcher", {"action": "resume", "version": 4})
    api.call(act, owner, {**check, "version": 5, "latitude": 29.117})
    exactly(
        race(
            N,
            lambda i: api.raw(
                act, owner, {"action": "sign", "version": 6, "receipt": "本人签收", "returned_buckets": 2}
            ),
        ),
        1,
        "ORDER_STATE",
    )
    assert api.query(
        "SELECT phase,returned_buckets,distance_m,coord_system FROM delivery_proofs WHERE order_id=%s", (key,)
    )[0] == ("signed", 2, 0, "gcj02")
    assert api.scalar("SELECT COUNT(*) FROM delivery_events WHERE event='delivered' AND order_id=%s", (key,)) == 1
    assert "address" not in api.call(DEL + "?tab=done", owner)[0]
    exactly(race(N, lambda i: api.raw("/orders/" + key + "/receive", "demo_user", {})), N)
    assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (key,)) == 1
    assert api.scalar("SELECT SUM(amount_cents) FROM ledgers WHERE order_id=%s", (key,)) == 0
    api.passed(
        "Concurrent payment, two riders contending, load count, GPS check, incident, 16 receipts, one balanced settlement"
    )
    new = make_water(api, "dispatch-scenario")
    api.call("/orders/" + new + "/sandbox-pay", "demo_user", {})
    api.call("/store/orders/" + new + "/dispatch", "demo_store", {})
    next_act = DEL + "/" + new
    assert len(api.call("/work/riders", "dispatcher")) >= 2
    api.call(next_act, "dispatcher", {"action": "assign", "rider_id": "rider3"}, expected=403)
    api.call(next_act, "dispatcher", {"action": "assign", "rider_id": "rider2"})
    api.call(next_act, "rider2", {"action": "release", "version": 1, "note": "临时调班"})
    api.call(next_act, "demo_rider", {"action": "accept"})
    api.call(next_act, "rider2", {"action": "load", "version": 1, "units": 2}, expected=403)
    assert api.call(DEL + "?tab=mine", "demo_rider")[0]["id"] == new
    api.passed("City-restricted assignment, return to pool, reassignment and former rider exclusion")
    row = api.call(DEL + "?tab=mine", "demo_rider")[0]
    version = row["version"]
    for extra in (
        {"action": "load", "units": 2},
        {"action": "depart"},
        {**check, "latitude": 29.117},
        {"action": "issue", "note": "临时改约"},
        {"action": "release", "note": "换班"},
    ):
        user = "dispatcher" if extra["action"] == "release" else "demo_rider"
        version = api.call(next_act, user, {**extra, "version": version})["version"]
    api.call("/delivery/tasks/" + new + "/accept", "demo_rider", {})
    row = api.call(DEL + "?tab=mine", "demo_rider")[0]
    assert row["phase"] == "accepted" and row["version"] > version, (row["phase"], row["version"])
    assert all(
        row.get(k) is None for k in ["loaded_units", "departed_at", "checked_at", "distance_m", "exception_note"]
    )
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM delivery_proofs WHERE order_id=%s AND latitude IS NULL AND longitude IS NULL AND coord_system IS NULL",
            (new,),
        )
        == 1
    )
    api.call("/delivery/tasks/" + new + "/complete", "demo_rider", {}, expected=409, code="PROOF_REQUIRED")
    api.call(
        next_act, "demo_rider", {"action": "load", "version": version - 1, "units": 2}, expected=409, code="STALE"
    )
    api.call(next_act, "warehouse", {"action": "load", "version": row["version"], "units": 2})
    api.passed(
        "Reacceptance via an older client clears previous GPS and load records; stale actions cannot advance the new job"
    )


def tickets(api):
    batches = "/admin/paper-tickets/batches"
    issue = {"store_id": api.store, "product_id": api.water, "quantity": 2, "idempotency_key": "feb-mountain-01"}
    api.call(batches, "demo_rider", issue, expected=403)
    issued = exactly(race(N, lambda i: api.raw(batches, "demo_admin", issue)), N)
    assert len({batch["id"] for batch in issued}) == 1
    batch = issued[0]
    assert api.scalar("SELECT COUNT(*) FROM paper_tickets WHERE batch_id=%s", (batch["id"],)) == 2
    api.call(batches, "demo_admin", {**issue, "quantity": 3}, expected=409, code="IDEMPOTENCY_CONFLICT")
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM audit WHERE action='paper_ticket.batch_create' AND entity_id=%s", (batch["id"],)
        )
        == 1
    )
    api.passed("16 retries for paper issuance create one batch with two tickets, changing quantity is rejected")
    ticket, code = api.query("SELECT id,code FROM paper_tickets WHERE batch_id=%s ORDER BY seq", (batch["id"],))[0]
    path = "/paper-tickets/redeem"
    api.call(path, "rider3", {"code": code}, expected=403, code="PAPER_TICKET_CITY")
    assert api.call("/paper-tickets/lookup?code=" + code, "demo_rider")["can_redeem"]
    results = race(N, lambda i: api.raw(path, ("demo_store", "demo_rider")[i % 2], {"code": code}))
    valid = exactly(results, N // 2, "PAPER_TICKET_USED")
    assert sum(not item["already"] for item in valid) == 1
    assert (
        api.scalar("SELECT COUNT(*) FROM audit WHERE action='paper_ticket.redeem' AND entity_id=%s", (ticket,)) == 1
    )
    api.call(
        "/admin/paper-tickets/" + ticket + "/void",
        "demo_admin",
        {"reason": "退回检查"},
        expected=409,
        code="PAPER_TICKET_USED",
    )
    voided = api.call(batches + "/" + batch["id"] + "/void", "demo_admin", {"reason": "未发放部分已收回"})
    assert voided["voided"] == 1 and voided["redeemed_count"] == 1
    assert api.call(batches, "demo_admin", issue)["issued_count"] == 0
    api.passed("One paper coupon redemption across rider and store, idempotent owner replay and city scope")
    order = make_water(api, "ticket-issue", 3, "tickets")
    api.call("/orders/" + order + "/sandbox-pay", "demo_user", {})
    holder = api.call("/water/tickets/holder-code", "demo_user")["code"]
    for prefix, actor in [("/merchant", "demo_merchant"), ("/store", "demo_store")]:
        path = prefix + "/orders?status=paid"
        assert order in [r["id"] for r in api.call(path, actor)["items"]]
        assert order not in [r["id"] for r in api.call(path + "&fulfillment_only=true", actor)["items"]]
    path = "/staff/water-tickets/redeem"
    payload = {"code": holder, "quantity": 1, "idempotency_key": "replay-ticket"}
    same = exactly(race(N, lambda i: api.raw(path, "demo_store", payload)), N)
    assert len({r["batch_id"] for r in same}) == 1
    exactly(
        race(
            N,
            lambda i: api.raw(
                path, ("demo_store", "demo_rider")[i % 2], {**payload, "idempotency_key": "ticket-race-" + str(i)}
            ),
        ),
        2,
        "NO_TICKETS",
    )
    assert api.scalar("SELECT SUM(quantity) FROM ticket_redemptions WHERE order_id=%s", (order,)) == 3
    assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (order,)) == 1
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM (SELECT event_key FROM ledgers GROUP BY event_key HAVING SUM(amount_cents)<>0) z"
        )
        == 0
    )
    api.passed(
        "Three electronic coupons, 16 retries plus 16 independent redemptions, no overdraft, balanced journals"
    )


def search_applications(api):
    from urllib.parse import quote

    def query(actor, term, page=1, tab="pending"):
        return api.call(f"{APPS}?tab={tab}&q={quote(term)}&page={page}", actor)

    for n in range(34):
        title = f"值班调整方案 #{n:02d}"
        key = f"keyword-{n:02d}-qa"
        api.call(APPS, "employee", {"form": {**F, "title": title}, "idempotency_key": key})
    expected = api.call(
        APPS, "employee", {"form": {**F, "title": "冷库年检 · 50%_甲"}, "idempotency_key": "keyword-archive-qa"}
    )
    api.query("UPDATE work_applications SET updated_at=UNIX_TIMESTAMP()-86400 WHERE id=%s", (expected["id"],))
    assert not any(x["id"] == expected["id"] for x in query("manager", ""))
    assert len(query("manager", "值班调整方案", 2)) == 4
    for term in ("冷库", "  50%_  ", "_甲"):
        assert [x["id"] for x in query("manager", term)] == [expected["id"]]
        assert query("manager", term, 2) == []
        for person in ("othermgr", "outside", "employee", "hr_staff"):
            assert query(person, term) == []
        assert query("manager", term, tab="done") == []
        assert [x["id"] for x in query("employee", term, tab="mine")] == [expected["id"]]
    for term in ("运营部", "请假", "陈悦"):
        assert any(x["id"] == expected["id"] for x in query("manager", term, 2))
    assert not query("manager", "无此标题")
    api.call(APPS + "?q=" + "a" * 101, "manager", expected=400, code="SEARCH")
    api.passed(
        "Full inbox search before pagination, title, author, department, category, literal symbols and organizational boundaries"
    )


def mobile_jobs(api):
    summary = "/work/summary?dashboard=true"
    sample = {"idempotency_key": "scope-activity-001", "form": {**F, "title": "区域职责任务"}}
    row = api.call(APPS, "employee", sample)
    key = row["id"]
    route = APPS + "/" + key
    action = {"action": "approve", "version": 1, "note": "已核对交接安排"}
    board = api.call(summary, "observer")
    assert set(board) == {"department_report"}
    report = board["department_report"]
    assert set(report) == {"period", "department", "rows"} and report["department"] == "运营部"
    for group in report["rows"]:
        assert set(group) == {"kind", "total", "running", "revision", "approved", "rejected", "withdrawn"}
        assert group["total"] == sum(group[k] for k in ("running", "revision", "approved", "rejected", "withdrawn"))
    expected = api.scalar(
        "SELECT COUNT(*) FROM work_applications WHERE city_id=%s AND department=%s AND created_at>=%s",
        (
            api.city,
            "运营部",
            int(
                datetime.datetime.strptime(report["period"], "%Y-%m")
                .replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8)))
                .timestamp()
            ),
        ),
    )
    assert sum(x["total"] for x in report["rows"]) == expected
    assert "department_report" not in api.call(summary, "manager")
    for target in [APPS, APPS + "?tab=mine", route]:
        api.call(target, "observer", expected=403, code="NO_STAFF")
    api.call(APPS, "observer", sample, expected=403, code="NO_STAFF")
    api.call(route + "/decision", "observer", action, expected=403)
    api.passed("Read-only department dashboard is a scoped count, without individual forms or write operations")
    assert api.call(summary, "city_lead")["department_report"] == report
    query = APPS + "?tab=pending&kind=leave&q=区域职责任务"
    from urllib.parse import quote

    query = quote(query, safe="/?=&")
    assert [x["id"] for x in api.call(query, "city_lead")] == [key]
    assert api.call(query.replace("leave", "expenses"), "city_lead") == []
    api.call(APPS + "?kind=unknown", "city_lead", expected=400, code="KIND")
    assert api.call(summary, "city_lead")["pending"] == api.call(summary, "manager")["pending"]
    for dept, duties in [("仓储部", ["city_lead"]), ("运营部", ["observer"])]:
        api.call("/work/staff/city_lead", "demo_admin", {"duties": duties, "department": dept}, "PUT")
        api.call(route + "/decision", "city_lead", action, expected=403)
        api.call(route, "city_lead", expected=403)
    api.call("/work/staff/city_lead", "demo_admin", {"duties": ["city_lead"], "department": "运营部"}, "PUT")
    approved = api.call(route + "/decision", "city_lead", action)
    assert approved["stage"] == "hr" and approved["version"] == 2
    assert not api.call(query, "manager")
    api.call(route + "/decision", "city_lead", {**action, "version": 2}, expected=403)
    assert api.call(route + "/decision", "hr_staff", {**action, "version": 2})["status"] == 2
    api.passed("City lead shares a single scoped approval with the department manager; type filter and revocation")
    rider = api.call(summary, "demo_rider")
    assert {"delivered_today", "returned_today", "pool", "mine"} <= rider.keys()
    delivered, returned = api.query("""SELECT COUNT(*),COALESCE(SUM(returned_buckets),0)
       FROM delivery_proofs WHERE rider_id=(SELECT id FROM users WHERE username='demo_rider')
         AND phase='signed' AND updated_at >= FLOOR((UNIX_TIMESTAMP()+28800)/86400)*86400-28800""")[0]
    assert (rider["delivered_today"], rider["returned_today"]) == (delivered, returned)
    assert "delivered_today" not in api.call(summary, "dispatcher") and "mine" not in api.call(summary, "demo_user")
    api.passed(
        "Rider dashboard signed orders and recovered buckets are limited to the signed-in rider and local day"
    )


def shared_decision(api):
    # Both mobile and desktop may still show the same old version. Competing responses
    # must not combine an opinion from one reviewer with somebody else's decision.
    form = {**F, "title": "同一部门审批确认"}
    original = api.call(APPS, "employee", {"form": form, "idempotency_key": "shared-node-v2"})
    key = original["id"]
    path = APPS + "/" + key
    people = ("manager", "city_lead")
    for person in people:
        assert api.call(path, person)["can_review"]
    actions = ("approve", "reject", "return")
    bodies = [{"note": f"复核意见 {i + 1}", "action": actions[i % 3], "version": 1} for i in range(N)]
    results = race(N, lambda i: api.raw(path + "/decision", people[i % 2], bodies[i]))
    [response] = exactly(results, 1, "STALE")
    winner = next(i for i, (code, _) in enumerate(results) if code == 200)
    operation = bodies[winner]
    expected_action = operation["action"]
    expected_stage = {"approve": "hr", "reject": "", "return": "revision"}[expected_action]
    assert response["version"] == 2 and response["stage"] == expected_stage
    final = api.call(path, "employee")
    assert final["stage"] == expected_stage and final["version"] == 2
    assert final["status"] == (3 if expected_action == "reject" else 1)
    assert len(final["history"]) == 2 and final["history"][-1]["note"] == operation["note"]
    assert api.query(
        "SELECT actor_id,action,note FROM work_actions WHERE application_id=%s AND version=2", (key,)
    ) == ((people[winner % 2], expected_action, operation["note"]),)
    for person in people:
        assert all(item["id"] != key for item in api.call(APPS + "?tab=pending&kind=leave", person))
    api.passed(
        "16 mixed decisions by city lead and manager produce one matching opinion and a single version increment"
    )


def run(api):
    for test in (
        permission,
        onboarding,
        approvals,
        office_routes,
        revocation,
        settlement,
        trade,
        independent_writes,
        concurrent_expiry,
        delivery,
        tickets,
        verify_materials,
        search_applications,
        mobile_jobs,
        shared_decision,
    ):
        test(api)
    print(f"{len(api.assertions)} integration groups passed", flush=True)


if __name__ == "__main__":
    with application(upgrade=True) as api:
        run(api)
        if "--load" in sys.argv:
            from load import run_load

            run_load(api)
