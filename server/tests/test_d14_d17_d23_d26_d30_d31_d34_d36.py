"""Regression tests for D14/D17/D23/D26/D30/D31/D34/D36."""
import uuid

import pytest
from fastapi.testclient import TestClient

from server import db
from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "misc.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers, users = {}, {}
        for account in seeded["accounts"]:
            response = client.post(PREFIX + "/auth/login",
                                   json={"username": account["username"], "password": PASSWORD, "client": "bearer"})
            assert response.status_code == 200, response.text
            value = response.json()["data"]
            headers[account["username"]] = {"Authorization": "Bearer " + value["token"]}
            users[account["username"]] = value["user"]
        yield client, seeded, headers, users


def test_d26_token_only_for_bearer_client(mall):
    client, seeded, headers, users = mall
    # Default (web) login: no token in body, cookie set.
    response = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()["data"]
    assert "token" not in body, "web login must not expose a bearer token"
    assert "HttpOnly" in response.headers["set-cookie"]
    # Bearer client (mini program): token present.
    response = client.post(PREFIX + "/auth/login",
                           json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
    assert response.status_code == 200
    assert response.json()["data"]["token"], "bearer client must receive a token"


def test_d36_reset_password_forces_change(mall):
    client, seeded, headers, users = mall
    reset = client.post(PREFIX + "/admin/users/" + users["demo_user"]["id"] + "/reset-password", headers=headers["demo_admin"],
                        json={"password": "Temp-reset-2026"})
    assert reset.status_code == 200, reset.text
    login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": "Temp-reset-2026", "client": "bearer"})
    assert login.status_code == 200
    assert login.json()["data"]["user"]["must_change_password"] is True, \
        "admin-reset accounts must be flagged to change password"
    # Old sessions revoked.
    me = client.get(PREFIX + "/auth/me", headers=headers["demo_user"])
    assert me.status_code == 401
    # After changing the password the flag clears.
    h = {"Authorization": "Bearer " + login.json()["data"]["token"]}
    changed = client.post(PREFIX + "/auth/password", headers=h,
                          json={"old_password": "Temp-reset-2026", "new_password": "Brand-new-2026"})
    assert changed.status_code == 200, changed.text
    relogin = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": "Brand-new-2026"})
    assert relogin.json()["data"]["user"]["must_change_password"] is False


def test_d17_edit_cityless_user(mall):
    client, seeded, headers, users = mall
    # demo_user (self-registered) has no city; editing name with city_id null works.
    response = client.patch(PREFIX + "/admin/users/" + users["demo_user"]["id"], headers=headers["demo_admin"],
                            json={"name": "新名字", "city_id": None})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["name"] == "新名字"
    # And can set a real city too.
    response = client.patch(PREFIX + "/admin/users/" + users["demo_user"]["id"], headers=headers["demo_admin"],
                            json={"city_id": seeded["city_id"]})
    assert response.status_code == 200, response.text
    assert response.json()["data"]["city_id"] == seeded["city_id"]


def test_d23_user_sees_own_withdrawals(mall):
    client, seeded, headers, users = mall
    # Give the merchant some balance via a referral-style ledger and withdraw.
    merchant = users["demo_merchant"]
    with db.transaction() as conn:
        from server import commerce
        commerce.entries(conn, "test:d23-balance", None,
                         [("merchant", merchant["merchant_id"], 10000), ("platform", "platform", -10000)],
                         "test", "fixture")
    withdrawal = client.post(PREFIX + "/finance/withdrawals", headers=headers["demo_merchant"],
                             json={"amount_cents": 10000, "idempotency_key": str(uuid.uuid4())})
    assert withdrawal.status_code == 200, withdrawal.text
    # Reject it to produce a note the user can see.
    decision = client.post(PREFIX + f"/admin/withdrawals/{withdrawal.json()['data']['id']}/decision",
                           headers=headers["demo_admin"], json={"approve": False, "note": "资料不全，请补充"})
    assert decision.status_code == 200, decision.text
    listing = client.get(PREFIX + "/finance/withdrawals", headers=headers["demo_merchant"])
    assert listing.status_code == 200, listing.text
    items = listing.json()["data"]
    assert items and items[0]["status"] == "rejected"
    assert items[0]["note"] == "资料不全，请补充"


def test_d30_inactive_referrer_does_not_block_orders(mall):
    client, seeded, headers, users = mall
    referrer_id = users["demo_referrer"]["id"]
    # Deactivate the referrer directly.
    with db.transaction() as conn:
        conn.execute("UPDATE users SET active=0 WHERE id=?", (referrer_id,))
    created = client.post(PREFIX + "/orders", headers=headers["demo_user"], json={
        "address_id": seeded["customer_address_id"],
        "idempotency_key": str(uuid.uuid4()),
        "items": [{"product_id": seeded["product_ids"][0], "quantity": 1}]})
    assert created.status_code == 200, created.text


def test_d31_session_sliding_renewal(mall):
    client, seeded, headers, users = mall
    # Force the session into its last hour.
    token = headers["demo_user"]["Authorization"].split(" ", 1)[1]
    import hashlib
    with db.transaction() as conn:
        conn.execute("UPDATE sessions SET expires_at=? WHERE token_hash=?",
                     (db.now() + 600, hashlib.sha256(token.encode()).hexdigest()))
    response = client.get(PREFIX + "/auth/me", headers=headers["demo_user"])
    assert response.status_code == 200
    with db.reading() as conn:
        remaining = conn.execute("SELECT expires_at FROM sessions WHERE token_hash=?",
                                 (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()[0]
    assert remaining > db.now() + 3000, "session must be renewed when close to expiry"


def test_d34_register_rate_limit(mall):
    client, seeded, headers, users = mall
    # 35 registration attempts from one IP within the hour -> 30th blocked.
    codes = []
    for i in range(31):
        response = client.post(PREFIX + "/auth/register", json={
            "username": f"rl_user_{i}", "password": PASSWORD, "name": "限流", "phone": "13800000000"})
        codes.append(response.status_code)
        if response.status_code == 429:
            break
    assert 429 in codes, f"registration must throttle per IP; codes={codes[-5:]}"


def test_d14_login_throttle_separate_dimensions(mall):
    client, seeded, headers, users = mall
    # 11 failed attempts against one username -> that account is throttled.
    codes = []
    for i in range(11):
        response = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": "wrong-pass"})
        codes.append(response.status_code)
        if response.status_code == 429:
            break
    assert 429 in codes, f"per-account throttle must kick in; codes={codes[-3:]}"
    # A different account still works (no global IP lockout at 11 attempts).
    ok = client.post(PREFIX + "/auth/login", json={"username": "demo_admin", "password": PASSWORD})
    assert ok.status_code == 200, "throttle must be per-account, not global"