"""Isolated MySQL contract checks with synthetic applicants, uploads, orders and payments."""
import argparse
import json
import subprocess

from application import application
from business import exactly, make_water, race
from materials import read_image, upload


def merchants(api):
    url = "/merchant-applications"
    user, admin = "demo_user", "demo_admin"
    proof = upload(api, user, "license")
    data = {
        "name": "联调测试商户", "registration_no": "01TEST000000000001", "legal_name": "测试人",
        "phone": "10000000001", "address": "合成数据示例路一号", "city_id": api.city,
        "license_id": proof, "idempotency_key": "sample-apply-1",
    }
    read_image(api, user, proof, 200)
    read_image(api, admin, proof, 200)
    read_image(api, "employee", proof, 403)
    read_image(api, None, proof, 401)
    api.call(url, "employee", data, expected=403, code="LICENSE_MEDIA")
    api.call(url, user, {**data, "registration_no": "bad"}, expected=400)
    created = exactly(race(6, lambda i: api.raw(url, user, data)), 6)
    assert len({item["id"] for item in created}) == 1
    first = created[0]
    assert first["version"] == 1 and first["registration_no"] == data["registration_no"]
    api.call(url, user, {**data, "name": "变更名"}, expected=409, code="IDEMPOTENCY_CONFLICT")
    api.call(url, user, {**data, "idempotency_key": "sample-apply-2"}, expected=409, code="REGISTRATION_DUPLICATE")
    detail = url + "/" + first["id"]
    api.call(detail, "employee", expected=403)
    api.call("/admin" + url, user, expected=403)
    queue = api.call("/admin" + url + "?status=pending", admin)
    assert queue["total"] == 1 and queue["items"][0]["id"] == first["id"]
    decision = "/admin" + detail + "/decision"
    api.call(decision, admin, {"version": 1, "action": "return", "note": "补全地址"})
    waiting = api.call(url + "/mine", user)[0]
    assert waiting["status"] == "revision" and waiting["history"][-1]["note"] == "补全地址"
    corrected = {**data, "address": "合成数据示例路一号一层", "version": 2}
    del corrected["idempotency_key"]
    submitted = api.call(detail + "/resubmit", user, corrected)
    assert submitted["status"] == "pending" and submitted["version"] == 3
    api.call(detail + "/resubmit", user, corrected, expected=409, code="STALE")
    command = {"version": 3, "action": "approve", "username": "test_application_1"}
    api.call(decision, admin, {**command, "username": "demo_user"}, expected=409)
    assert api.call(detail, user)["status"] == "pending"
    [result] = exactly(race(4, lambda i: api.raw(decision, admin, command)), 1, "STALE")
    account = result["account"]
    assert account["user"]["must_change_password"] and account["temporary_password"]
    final = api.call(detail, user)
    assert final["status"] == "approved" and final["merchant_id"] == account["id"]
    assert [item["action"] for item in final["history"]] == ["submit", "return", "resubmit", "approve"]
    assert api.scalar("SELECT COUNT(*) FROM users WHERE merchant_id=%s", (final["merchant_id"],)) == 1
    rejected = api.call(url, user, {**data, "idempotency_key": "sample-apply-3", "registration_no": "01TEST000000000003"})
    api.call("/admin" + url + "/" + rejected["id"] + "/decision", admin,
             {"version": 1, "action": "reject", "note": "测试驳回"})
    assert api.call(url + "/" + rejected["id"], user)["status"] == "rejected"
    api.passed("Merchant registration, private evidence, idempotency, revision, rollback, concurrent approval and rejection")


def ticket_refunds(api):
    user, admin = "demo_user", "demo_admin"
    api.call("/admin/paper-tickets/batches", admin,
             {"store_id": api.store, "product_id": api.water, "quantity": 1}, expected=400)
    assert api.scalar("SELECT COUNT(*) FROM paper_ticket_batches") == 0
    start = api.scalar("SELECT stock FROM products WHERE id=%s", (api.water,))
    unit = api.scalar("SELECT price_cents FROM products WHERE id=%s", (api.water,))
    key = make_water(api, "test-partial-refund", 10, "tickets")
    order = "/orders/" + key
    api.call(order + "/sandbox-pay", user, {})
    api.query("UPDATE stores SET active=0 WHERE id=%s", (api.store,))
    frozen = api.call("/water", user)["tickets"]
    assert frozen["total"] == 0 and frozen["frozen_total"] == 10
    assert frozen["orders"][0]["remaining"] == 0 and frozen["stores"][0]["frozen"] == 10
    assert api.call(order, user)["ticket"]["frozen"] == 10
    api.call("/water/tickets/holder-code", user, expected=409, code="NO_TICKETS")
    api.query("UPDATE stores SET active=1 WHERE id=%s", (api.store,))
    holder = api.call("/water/tickets/holder-code", user)["code"]
    api.call("/staff/water-tickets/redeem", "demo_store",
             {"code": holder, "quantity": 3, "idempotency_key": "test-use-three"})
    refund = api.call(order + "/refunds", user, {"reason": "剩余七张"})
    assert refund["amount_cents"] == unit * 7
    assert api.call("/refunds", admin)["items"][0]["amount_cents"] == unit * 7
    assert api.call("/orders", user)["items"][0]["refund"]["amount_cents"] == unit * 7
    approve = "/refunds/" + refund["id"] + "/decision"
    for _ in range(2):
        approved = api.call(approve, admin, {"approve": True})
        assert approved["amount_cents"] == unit * 7
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.water,)) == start - 3
    assert api.scalar("SELECT total_cents FROM settlements WHERE order_id=%s", (key,)) == unit * 3
    assert api.scalar("SELECT SUM(amount_cents) FROM ledgers WHERE order_id=%s", (key,)) == 0
    assert api.call("/admin/finance", admin)["total_refunded_cents"] == unit * 7
    reports = api.call("/admin/reports", admin)
    assert reports["revenue_cents"] == unit * 3 and reports["refunded_cents"] == unit * 7
    assert reports["sales_count"] == 3
    board = api.call("/admin/dashboard", admin)
    assert board["summary"]["refunded_cents"] == unit * 7
    assert board["summary"]["completed_cents"] == unit * 3
    assert board["top_products"][0]["quantity"] == 3
    assert api.call("/merchant/overview", "demo_merchant")["revenue_cents"] == unit * 3
    api.passed("Paper batch requires key, inactive store freezes tickets, refund estimate and actual match all reports")


def shipment(api):
    user = "demo_user"
    key = make_water(api, "courier-water", 10)
    api.call("/orders/" + key + "/sandbox-pay", user, {})

    def express(oid):
        api.call("/merchant/orders/" + oid + "/ship", "demo_merchant",
                 {"carrier_code": "sf", "tracking_no": "TEST00001"})
        completed = api.call("/orders/" + oid + "/receive", user, {})
        assert completed["status"] == "completed"
        api.call("/orders/" + oid + "/receive", user, {})
        assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (oid,)) == 1

    express(key)
    gift = api.call("/water/redeem", user, {"address_id": api.address, "idempotency_key": "courier-gift"})
    express(gift["id"])
    summary = api.call("/admin/dashboard", "demo_admin")["summary"]
    assert summary["order_count"] == 3 and summary["paid_orders"] == 2 and summary["pay_rate"] == 1
    assert api.call("/admin/reports", "demo_admin")["purchasing_users"] == 1
    api.passed("Express water and zero-price gift settle once, gift excluded from payment statistics")
    key = make_water(api, "legacy-delivery", 1)
    api.call("/orders/" + key + "/sandbox-pay", user, {})
    api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
    task = "/delivery/tasks/" + key
    api.call(task + "/accept", "demo_rider", {})
    assert api.scalar("SELECT phase FROM delivery_proofs WHERE order_id=%s", (key,)) == "accepted"
    api.call(task + "/complete", "demo_rider", {}, expected=409, code="PROOF_REQUIRED")
    api.query("DELETE FROM delivery_proofs WHERE order_id=%s", (key,))
    api.call(task + "/complete", "demo_rider", {}, expected=409, code="PROOF_REQUIRED")
    api.call("/orders/" + key + "/receive", user, {}, expected=409, code="ORDER_STATE")
    api.passed("Legacy delivery creates a proof and refuses completion with missing or unsigned proof")


def pagination(api):
    # Different orders can be filed in the same second. Force a tie independent of machine speed.
    keys = []
    for index in range(3):
        oid = make_water(api, "refund-page-" + str(index), 1)
        api.call("/orders/" + oid + "/sandbox-pay", "demo_user", {})
        api.call("/orders/" + oid + "/refunds", "demo_user", {"reason": "测试分页"})
        keys.append(oid)
    api.query("UPDATE refunds SET created_at=1700000000 WHERE status='requested'")
    path = "/refunds?status=requested"
    pages = [api.call(path + "&page_size=1&page=" + str(page), "demo_admin") for page in range(1, 4)]
    assert [p["total"] for p in pages] == [3, 3, 3]
    assert [p["items"][0]["order_id"] for p in pages] == sorted(keys, reverse=True)
    assert api.call(path + "&page_size=1&page=4", "demo_admin")["items"] == []
    combined = api.call(path, "demo_admin")["items"]
    assert combined == [p["items"][0] for p in pages]
    api.passed("Same-second refund requests have stable page boundaries and consistent details")


def reversal(api):
    oid = make_water(api, "reverse-paid-water", 1)
    path = "/orders/" + oid
    api.call(path + "/sandbox-pay", "demo_user", {})
    api.call("/merchant/orders/" + oid + "/ship", "demo_merchant", {"carrier_code": "sf", "tracking_no": "TEST00002"})
    api.call(path + "/receive", "demo_user", {})
    requested = api.call(path + "/refunds", "demo_user", {"reason": "退款冲正联调"})
    decision = "/refunds/" + requested["id"] + "/decision"
    api.call(decision, "demo_admin", {"approve": False, "note": "需要补充说明"})
    assert api.call(path, "demo_user")["status"] == "completed"
    resubmitted = api.call(path + "/refunds", "demo_user", {"reason": "退款冲正联调补充说明"})
    assert resubmitted["id"] == requested["id"]
    assert api.call(decision, "demo_admin", {"approve": True})["status"] == "refunded"
    assert api.scalar("SELECT reversed FROM settlements WHERE order_id=%s", (oid,)) == 1
    assert api.scalar("SELECT COUNT(*) FROM ledgers WHERE order_id=%s AND kind='refund' AND owner_type='merchant'", (oid,)) == 1
    api.passed("Rejection restores completed status and full refund reverses the original allocations")


def ledger(api):
    def check(expected_exit):
        process = subprocess.run(
            ["java", "-XX:TieredStopAtLevel=1", "-Xmx512m", "-jar", str(api.base / "mall.jar"), "check-ledger"],
            cwd=api.base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=api.env, timeout=240,
        )
        assert process.returncode == expected_exit, "check-ledger returned " + str(process.returncode)
        return next(json.loads(line) for line in process.stdout.splitlines()
                    if line.startswith(b"{") and b"ledger_balance_cents" in line)

    assert check(0) == {"ledger_balance_cents": 0, "unbalanced_events": 0, "unbalanced_orders": 0,
                         "payment_mismatches": 0, "settlement_mismatches": 0, "refund_mismatches": 0}
    # Introduce offsetting errors on two different orders in this disposable schema only.
    refund_id, oid = api.query("SELECT id,order_id FROM ledgers WHERE owner_type='external' AND kind='refund'")[0]
    other = api.scalar("SELECT id FROM ledgers WHERE order_id<>%s AND kind='payment' AND owner_type='external' LIMIT 1", (oid,))
    # Shift one cent between beneficiaries on the same settlement, leaving its total unchanged.
    affected = [refund_id, other, *(api.scalar("SELECT id FROM ledgers WHERE order_id=%s AND kind='settlement' AND owner_type=%s",
                                             (oid, role)) for role in ("merchant", "platform"))]

    def shift(delta):
        api.query("UPDATE ledgers SET amount_cents=amount_cents+IF(id IN (%s,%s),%s,%s) WHERE id IN (%s,%s,%s,%s)",
                  (affected[0], affected[2], delta, -delta, *affected))

    shift(1)
    try:
        assert check(1) == {"ledger_balance_cents": 0, "unbalanced_events": 2, "unbalanced_orders": 2,
                            "payment_mismatches": 1, "settlement_mismatches": 1, "refund_mismatches": 1}
    finally:
        shift(-1)
    api.passed("Ledger CLI detects event, order, payment, beneficiary and refund discrepancies even when global balance is zero")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="Install the packaged schema on a fresh disposable database")
    parser.add_argument("--ledger", action="store_true", help="Also verify the packaged check-ledger CLI twice")
    options = parser.parse_args()
    with application(upgrade=not options.fresh) as api:
        assert api.scalar("""SELECT COUNT(*) FROM information_schema.tables
                             WHERE table_schema=DATABASE() AND table_name IN
                               ('merchant_applications','merchant_application_actions')""") == 2
        api.passed("Merchant tables ready on " + ("new database" if options.fresh else "existing schema"))
        merchants(api)
        ticket_refunds(api)
        shipment(api)
        pagination(api)
        reversal(api)
        if options.ledger:
            ledger(api)
