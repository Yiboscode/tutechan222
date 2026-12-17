"""Account state changes and limits at the HTTP boundary."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from server import auth, db


def test_password_change_during_login_invalidates_old_verification(env, monkeypatch):
    from conftest import PASSWORD

    verify = auth.password_matches
    replacement = auth.password_hash("New-regression-password-2026")
    target = env["consumers"]["a"]["user"]["id"]

    def change_after_verification(password, stored):
        accepted = verify(password, stored)
        if accepted:
            with db.transaction() as conn:
                conn.execute("UPDATE users SET password_hash=? WHERE id=?", (replacement, target))
                conn.execute("DELETE FROM sessions WHERE user_id=?", (target,))
        return accepted

    monkeypatch.setattr(auth, "password_matches", change_after_verification)
    response = env["anon_client"].post("/mall-api/auth/login",
                                      json={"username": "user_a", "password": PASSWORD, "client": "bearer"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "CREDENTIALS"
    with db.reading() as conn:
        assert conn.execute("SELECT count(*) FROM sessions WHERE user_id=?", (target,)).fetchone()[0] == 0


def test_only_one_request_can_claim_last_registration_slot(env, monkeypatch):
    from conftest import PASSWORD

    instant = db.now()
    with db.transaction() as conn:
        conn.executemany("INSERT INTO login_attempts(ip,username,created_at) VALUES(?,?,?)",
                         [("testclient", "register:", instant)] * 29)

    barrier = Barrier(2)
    password_hash = auth.password_hash(PASSWORD)
    monkeypatch.setattr(auth, "password_hash", lambda password: password_hash)

    def register(index):
        barrier.wait(timeout=10)
        return env["anon_client"].post("/mall-api/auth/register", json={
            "username": f"rate-regression-{index}", "password": PASSWORD, "name": "Registration Test",
            "phone": "13800000000",
        }).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(register, (1, 2))) == [200, 429]
