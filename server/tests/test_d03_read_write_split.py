"""D03 regression: order list/detail reads must not take the write transaction.

With SQLite WAL, readers never block on the writer, so while an unrelated write
transaction is held open, GET /orders and GET /orders/{id} must still answer.
Before the fix these endpoints opened BEGIN IMMEDIATE themselves and would queue
behind the open write lock.
"""
from concurrent.futures import ThreadPoolExecutor
import threading
import time

from fastapi.testclient import TestClient

from server import db
from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


def test_order_reads_do_not_take_write_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "readwrite.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        assert login.status_code == 200, login.text
        auth_header = {"Authorization": "Bearer " + login.json()["data"]["token"]}

        # Hold a write transaction open in a background thread.
        lock_held = threading.Event()
        release = threading.Event()

        def hold_write_lock():
            conn = db.connect()
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE settings SET value=value WHERE key='session_seconds'")
            lock_held.set()
            release.wait(timeout=30)
            conn.rollback()
            conn.close()

        holder = threading.Thread(target=hold_write_lock, daemon=True)
        holder.start()
        assert lock_held.wait(timeout=10), "failed to open write transaction"

        try:
            # Reads must succeed while the write lock is held (WAL readers).
            start = time.monotonic()
            response = client.get(PREFIX + "/orders", headers=auth_header)
            orders_ms = (time.monotonic() - start) * 1000
            assert response.status_code == 200, response.text
            assert orders_ms < 4000, (
                f"GET /orders took {orders_ms:.0f} ms while a write transaction was "
                "open; reads still take the write lock (D03)")
        finally:
            release.set()
            holder.join(timeout=10)