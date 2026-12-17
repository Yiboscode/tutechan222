"""D01: change_password must verify PBKDF2 exactly once, outside the write transaction."""
import pytest
from fastapi.testclient import TestClient

from server import auth
from server.main import create_app
from server.seed import seed

PASSWORD = 'Test-password-2026'
PREFIX = '/mall-api'


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd01b.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    with TestClient(create_app()) as client:
        r = client.post(PREFIX + '/auth/login', json={'username': 'demo_user', 'password': PASSWORD, 'client': 'bearer'})
        assert r.status_code == 200, r.text
        yield client, {'Authorization': 'Bearer ' + r.json()['data']['token']}


def test_change_password_verifies_once(mall, monkeypatch):
    client, headers = mall
    calls = {'matches': 0, 'hash': 0}
    real_matches, real_hash = auth.password_matches, auth.password_hash

    def counting_matches(pw, value):
        calls['matches'] += 1
        return real_matches(pw, value)

    def counting_hash(pw):
        calls['hash'] += 1
        return real_hash(pw)

    monkeypatch.setattr(auth, 'password_matches', counting_matches)
    monkeypatch.setattr(auth, 'password_hash', counting_hash)
    r = client.post(PREFIX + '/auth/password', headers=headers,
                    json={'old_password': PASSWORD, 'new_password': 'Brand-new-2026'})
    assert r.status_code == 200, r.text
    assert calls['matches'] == 1, f'old password verified {calls["matches"]} times (must be 1, outside txn)'
    assert calls['hash'] == 1