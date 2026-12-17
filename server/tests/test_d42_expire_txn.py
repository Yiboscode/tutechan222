"""D42 regression: create_orders must not expire orders inside the write transaction.

Under load: with 60k expired pending_payment orders, the first create_orders
sweep ran cancel() for every expired order inside one BEGIN IMMEDIATE transaction,
holding the global write lock for tens of seconds (k6: read p95 48.9s, write p95 5.5s).
Fix: expiry sweep runs in its own short transaction (bounded batch) before the
order write transaction; the worker/expire-orders CLI handle the rest.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from server import commerce, db
from server.main import create_app
from server.seed import seed

PASSWORD = 'Test-password-2026'
PREFIX = '/mall-api'


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd42.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    with TestClient(create_app()) as client:
        headers = {}
        for account in ('demo_admin', 'demo_user'):
            r = client.post(PREFIX + '/auth/login',
                            json={'username': account, 'password': PASSWORD, 'client': 'bearer'})
            headers[account] = {'Authorization': 'Bearer ' + r.json()['data']['token']}
        yield client, headers


def test_create_orders_expire_outside_write_txn(mall, monkeypatch):
    client, headers = mall
    # Create an expired pending order directly.
    with db.transaction() as conn:
        user = conn.execute("SELECT * FROM users WHERE username='demo_user'").fetchone()
        merchant = conn.execute("SELECT id FROM merchants WHERE status='approved' LIMIT 1").fetchone()
        conn.execute("INSERT INTO orders(id,number,checkout_id,kind,user_id,merchant_id,city_id,address,items,total_cents,status,created_at,expires_at) "
                     "VALUES('o_exp','MNUM','co_x','goods',?,?,?, '{}', '[]', 100, 'pending_payment', ?, ?)",
                     (user['id'], merchant['id'], user['city_id'], db.now() - 7200, db.now() - 3600))

    stages = []
    expire_pending = commerce.expire_pending
    create_orders = commerce.create_orders

    def observe_expiry(conn=None, limit=50):
        if conn is not None:
            return expire_pending(conn, limit)
        stages.append("expiry-started")
        result = expire_pending(limit=limit)
        stages.append("expiry-finished")
        return result

    def observe_checkout(conn, *args, **kwargs):
        assert conn.in_transaction
        stages.append("checkout-started")
        return create_orders(conn, *args, **kwargs)

    monkeypatch.setattr(commerce, "expire_pending", observe_expiry)
    monkeypatch.setattr(commerce, "create_orders", observe_checkout)
    # order_create via API
    r = client.post(PREFIX + '/orders', headers=headers['demo_user'], json={
        'address_id': client.get(PREFIX + '/addresses', headers=headers['demo_user']).json()['data']['items'][0]['id'],
        'idempotency_key': uuid.uuid4().hex,
        'items': [{'product_id': client.get(PREFIX + '/catalog/products', headers=headers['demo_user']).json()['data']['items'][0]['id'], 'quantity': 1}]})
    assert r.status_code == 200, r.text
    assert stages == ["expiry-started", "expiry-finished", "checkout-started"]
    with db.reading() as conn:
        assert conn.execute("SELECT status FROM orders WHERE id='o_exp'").fetchone()[0] == "cancelled"
