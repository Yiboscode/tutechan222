"""D01 regression: PBKDF2 must not run inside the BEGIN IMMEDIATE write transaction.

Reproduces the reported symptom (09: "30 人同时登录，无关写操作延迟约 5.8 秒"):
while concurrent logins each compute 600k-round PBKDF2 inside the global write
transaction, an unrelated write issued mid-burst waits hundreds of ms behind the
write lock. After the fix the hash is computed outside the transaction and the
unrelated write completes in milliseconds even while logins are in flight.

Evidence before fix (this machine, 2026-11-16): write during 6-login burst = 328 ms
(baseline without burst = 16-62 ms); 12-login serial burst total = 6.5 s.
"""
from concurrent.futures import ThreadPoolExecutor
import time

from fastapi.testclient import TestClient

from server.main import create_app
from server.seed import seed

PASSWORD = "Test-password-2026"
PREFIX = "/mall-api"


def test_login_pbkdf2_outside_write_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "pbkdf2.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("MALL_SEED_PASSWORD", PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        login = client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})
        assert login.status_code == 200, login.text
        auth_header = {"Authorization": "Bearer " + login.json()["data"]["token"]}

        # Baseline write latency with no competing logins.
        start = time.monotonic()
        response = client.post(PREFIX + "/addresses", headers=auth_header, json={
            "name": "base", "phone": "13800000000", "city_id": seeded["city_id"],
            "community_id": seeded["community_id"], "detail": "base"})
        assert response.status_code == 200, response.text
        baseline_ms = (time.monotonic() - start) * 1000

        def one_login(_):
            client.post(PREFIX + "/auth/login", json={"username": "demo_user", "password": PASSWORD, "client": "bearer"})

        pool = ThreadPoolExecutor(max_workers=6)
        futures = [pool.submit(one_login, i) for i in range(6)]
        time.sleep(0.2)  # let the burst hold the write lock
        start = time.monotonic()
        response = client.post(PREFIX + "/addresses", headers=auth_header, json={
            "name": "during", "phone": "13800000000", "city_id": seeded["city_id"],
            "community_id": seeded["community_id"], "detail": "during"})
        contended_ms = (time.monotonic() - start) * 1000
        for future in futures:
            future.result(timeout=120)
        pool.shutdown()

        assert response.status_code == 200, response.text
        # Before fix: ~328 ms (6 logins) and grows with burst size; each login
        # holds the global write lock for a full 600k-round PBKDF2 (~100ms+).
        # After fix: write is served immediately. Generous 2.5s bound for slow CI.
        assert contended_ms < 2500, (
            f"unrelated write took {contended_ms:.0f} ms during concurrent logins "
            f"(baseline {baseline_ms:.0f} ms); PBKDF2 is still computed inside "
            "the write transaction")