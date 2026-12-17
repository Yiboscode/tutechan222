"""D12 regression: sandbox-pay must reject non-pending orders (esp. cancelled).

Before the fix, paying a cancelled order via sandbox-pay marked it paid and
created a refund the worker could never complete, so `python -m server.worker`
exited non-zero forever.
"""
import uuid

from fastapi.testclient import TestClient

from server import db
from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


def test_sandbox_pay_rejects_cancelled_order(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "sandbox.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        assert login.status_code == 200, login.text
        token = login.json()["data"]["token"]
        h = {"Authorization": "Bearer " + token}

        created = client.post(PREFIX + "/orders", headers=h, json={
            "address_id": seeded["customer_address_id"],
            "idempotency_key": str(uuid.uuid4()),
            "items": [{"product_id": seeded["product_ids"][0], "quantity": 1}]}).json()["data"]["orders"][0]
        assert client.post(PREFIX + f"/orders/{created['id']}/cancel", headers=h).status_code == 200

        # Paying a cancelled order must fail with 409, not mark it paid.
        response = client.post(PREFIX + f"/orders/{created['id']}/sandbox-pay", headers=h)
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "ORDER_STATE"

        detail = client.get(PREFIX + f"/orders/{created['id']}", headers=h).json()["data"]
        assert detail["status"] == "cancelled"
        assert detail["paid_at"] is None

        # Paying a pending order still works.
        fresh = client.post(PREFIX + "/orders", headers=h, json={
            "address_id": seeded["customer_address_id"],
            "idempotency_key": str(uuid.uuid4()),
            "items": [{"product_id": seeded["product_ids"][1], "quantity": 1}]}).json()["data"]["orders"][0]
        assert client.post(PREFIX + f"/orders/{fresh['id']}/sandbox-pay", headers=h).status_code == 200


def test_sandbox_pay_rejects_pending_on_expired_order(tmp_path, monkeypatch):
    """An expired-but-not-yet-swept order also cannot be sandbox-paid."""
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "sandbox2.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        h = {"Authorization": "Bearer " + login.json()["data"]["token"]}
        created = client.post(PREFIX + "/orders", headers=h, json={
            "address_id": seeded["customer_address_id"],
            "idempotency_key": str(uuid.uuid4()),
            "items": [{"product_id": seeded["product_ids"][0], "quantity": 1}],
        })
        assert created.status_code == 200, created.text
        order_id = created.json()["data"]["orders"][0]["id"]
        with db.transaction() as conn:
            conn.execute("UPDATE orders SET expires_at=? WHERE id=?", (db.now() - 1, order_id))

        response = client.post(PREFIX + f"/orders/{order_id}/sandbox-pay", headers=h)
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "ORDER_STATE"
        with db.reading() as conn:
            assert conn.execute("SELECT paid_at FROM orders WHERE id=?", (order_id,)).fetchone()[0] is None
            assert conn.execute("SELECT COUNT(*) FROM refunds WHERE order_id=?", (order_id,)).fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM ledgers WHERE order_id=?", (order_id,)).fetchone()[0] == 0
