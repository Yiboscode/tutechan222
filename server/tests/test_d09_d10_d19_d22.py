"""D09/D10/D12/D19/D22 regression tests.

D09: merchant/store cannot re-assign city via marketing/join; their referral
     commission shows in finance summary and can be withdrawn.
D10: rejecting one license does not demote a user who still holds a valid
     license for their tier.
D19: /refunds paginates and filters by status (no 100-row cap).
D22: /water only returns water products of the user's city.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from server import commerce, db
from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "d09.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers, users = {}, {}
        for account in seeded["accounts"]:
            response = client.post(PREFIX + "/auth/login", json={"username": account["username"], "password": PASSWORD, "client": "bearer"})
            assert response.status_code == 200, response.text
            value = response.json()["data"]
            headers[account["username"]] = {"Authorization": "Bearer " + value["token"]}
            users[account["username"]] = value["user"]
        yield client, seeded, headers, users


def test_d09_subject_cannot_change_city_and_earns_visible(mall):
    client, seeded, headers, users = mall
    merchant = users["demo_merchant"]
    # Try to join marketing with a foreign city id.
    other_city = client.get(PREFIX + "/cities").json()["data"]["items"]
    response = client.post(PREFIX + "/marketing/join", headers=headers["demo_merchant"],
                           json={"city_id": "city_other"})
    assert response.status_code == 200, response.text
    # Merchant keeps its subject city (join succeeded without re-assignment).
    me = client.get(PREFIX + "/auth/me", headers=headers["demo_merchant"]).json()["data"]["user"]
    assert me["city_id"] == merchant["city_id"], "merchant city must not be re-assignable"

    # Referral commission visibility: simulate a referral ledger entry for the merchant user.
    with db.transaction() as conn:
        commerce.entries(conn, "test:merchant-referral", None,
                         [("referral", merchant["id"], 5000), ("platform", "platform", -5000)],
                         "test", "fixture commission")
    summary = client.get(PREFIX + "/merchant/earnings", headers=headers["demo_merchant"]).json()["data"]
    assert summary["balance_cents"] == 5000, "merchant must see referral commission balance"

    # And can withdraw it.
    withdrawal = client.post(PREFIX + "/finance/withdrawals", headers=headers["demo_merchant"],
                             json={"amount_cents": 5000, "idempotency_key": str(uuid.uuid4())})
    assert withdrawal.status_code == 200, withdrawal.text


def test_d09_withdrawal_of_referral_commission_settles(mall):
    client, seeded, headers, users = mall
    merchant = users["demo_merchant"]
    with db.transaction() as conn:
        commerce.entries(conn, "test:merchant-referral2", None,
                         [("referral", merchant["id"], 6000), ("platform", "platform", -6000)],
                         "test", "fixture commission")
    withdrawal = client.post(PREFIX + "/finance/withdrawals", headers=headers["demo_merchant"],
                             json={"amount_cents": 6000, "idempotency_key": str(uuid.uuid4())}).json()["data"]
    decision = client.post(PREFIX + f"/admin/withdrawals/{withdrawal['id']}/decision", headers=headers["demo_admin"],
                           json={"approve": True})
    assert decision.status_code == 200, decision.text
    # Settle manually (development, sandbox provider).
    with db.transaction() as conn:
        commerce.mark_withdrawal_paid(conn, withdrawal["id"], "test-ref-settlement")
    # Ledger must balance: referral debited, external credited.
    with db.reading() as conn:
        total = conn.execute("SELECT SUM(amount_cents) FROM ledgers").fetchone()[0]
    assert total == 0, "ledger must balance after referral-funded withdrawal"
    # Referral commission is gone.
    with db.reading() as conn:
        left = conn.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ledgers WHERE owner_type='referral' AND owner_id=?", (merchant["id"],)).fetchone()[0]
    assert left == 0


def test_d10_license_reject_keeps_tier_with_other_valid_license(mall):
    client, seeded, headers, users = mall
    # demo_referrer is tier 1 (business manager). Promote requires recruits; instead
    # directly set tier 2 and issue two individual licenses, then reject one.
    referrer = users["demo_referrer"]
    with db.transaction() as conn:
        conn.execute("INSERT INTO media(id,user_id,kind,mime,path,size_bytes,duration_seconds,created_at) VALUES(?,?,?,?,?,?,?,?)",
                     ("m_a", referrer["id"], "license", "application/pdf", "/tmp/a", 10, None, 1))
        conn.execute("INSERT INTO media(id,user_id,kind,mime,path,size_bytes,duration_seconds,created_at) VALUES(?,?,?,?,?,?,?,?)",
                     ("m_b", referrer["id"], "license", "application/pdf", "/tmp/b", 10, None, 2))
        conn.execute("UPDATE users SET tier=2 WHERE id=?", (referrer["id"],))
        conn.execute("INSERT INTO licenses(id,user_id,kind,media_id,number,status,created_at) VALUES(?,?,?,?,?,?,?)",
                     ("lic_a", referrer["id"], "individual", "m_a", "LIC-A-0001", "approved", 1))
        conn.execute("INSERT INTO licenses(id,user_id,kind,media_id,number,status,created_at) VALUES(?,?,?,?,?,?,?)",
                     ("lic_b", referrer["id"], "individual", "m_b", "LIC-B-0002", "approved", 2))
    # Reject lic_a: referrer still holds lic_b (approved individual) -> stays tier 2.
    response = client.post(PREFIX + "/admin/licenses/lic_a/review", headers=headers["demo_admin"],
                           json={"approve": False, "note": "reject one"})
    assert response.status_code == 200, response.text
    me = client.get(PREFIX + "/auth/me", headers=headers["demo_referrer"]).json()["data"]["user"]
    assert me["tier"] == 2, "tier must hold while another valid individual license exists"
    # Reject lic_b too: no valid individual license left -> demote to 1.
    response = client.post(PREFIX + "/admin/licenses/lic_b/review", headers=headers["demo_admin"],
                           json={"approve": False, "note": "reject rest"})
    assert response.status_code == 200, response.text
    # Demotion revokes sessions (by design); re-login to observe the new tier.
    relogin = client.post(PREFIX + "/auth/login", json={"username": "demo_referrer", "password": PASSWORD, "client": "bearer"})
    assert relogin.status_code == 200, relogin.text
    me = relogin.json()["data"]["user"]
    assert me["tier"] == 1, "tier must demote when no valid license remains"


def test_d19_refunds_pagination_and_status_filter(mall):
    client, seeded, headers, users = mall
    # Create 2 refundable orders (seed ships 2 goods products), request refunds,
    # then check paging with page_size=1 (2 pages) and status filtering.
    for i in range(2):
        created = client.post(PREFIX + "/orders", headers=headers["demo_user"], json={
            "address_id": seeded["customer_address_id"],
            "idempotency_key": str(uuid.uuid4()),
            "items": [{"product_id": seeded["product_ids"][i], "quantity": 1}]}).json()["data"]["orders"][0]
        client.post(PREFIX + f"/orders/{created['id']}/sandbox-pay", headers=headers["demo_user"])
        client.post(PREFIX + f"/orders/{created['id']}/refunds", headers=headers["demo_user"],
                    json={"reason": "test refund", "type": "refund"})
    page1 = client.get(PREFIX + "/refunds?page=1&page_size=1", headers=headers["demo_admin"]).json()["data"]
    assert page1["total"] == 2 and len(page1["items"]) == 1, page1
    page2 = client.get(PREFIX + "/refunds?page=2&page_size=1", headers=headers["demo_admin"]).json()["data"]
    assert len(page2["items"]) == 1
    requested = client.get(PREFIX + "/refunds?status=requested&page_size=50", headers=headers["demo_admin"]).json()["data"]
    assert requested["total"] == 2
    # Approve one, filter again.
    client.post(PREFIX + f"/refunds/{requested['items'][0]['id']}/decision", headers=headers["demo_admin"],
                json={"approve": True})
    still = client.get(PREFIX + "/refunds?status=requested&page_size=50", headers=headers["demo_admin"]).json()["data"]
    assert still["total"] == 1, "status filter must exclude approved refunds"


def test_d22_water_only_own_city(mall):
    client, seeded, headers, users = mall
    response = client.get(PREFIX + "/water", headers=headers["demo_user"])
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    user_city = users["demo_user"]["city_id"]
    for product in data["products"]:
        assert product["city_id"] == user_city, "/water must filter by user city"