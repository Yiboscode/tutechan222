"""D31/D36: cookie refreshed on renewal; temporary password enforced."""
import hashlib

import pytest
from fastapi.testclient import TestClient

from server import db
from server.main import create_app
from server.seed import seed

PASSWORD = 'Test-password-2026'
PREFIX = '/mall-api'


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd31.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    with TestClient(create_app()) as client:
        headers = {}
        for name in ('demo_admin', 'demo_user'):
            r = client.post(PREFIX + '/auth/login', json={'username': name, 'password': PASSWORD, 'client': 'bearer'})
            headers[name] = {'Authorization': 'Bearer ' + r.json()['data']['token']}
        yield client, headers


def test_d31_renewal_refreshes_cookie(mall):
    client, headers = mall
    r = client.post(PREFIX + '/auth/login', json={'username': 'demo_user', 'password': PASSWORD})
    assert r.status_code == 200
    cookie = r.cookies.get('mall_session')
    assert cookie
    token_hash = hashlib.sha256(cookie.encode()).hexdigest()
    with db.transaction() as conn:
        conn.execute("UPDATE sessions SET expires_at=? WHERE token_hash=?", (db.now() + 600, token_hash))
    r2 = client.get(PREFIX + '/auth/me')
    assert r2.status_code == 200
    set_cookie = r2.headers.get('set-cookie', '')
    assert 'mall_session=' in set_cookie, 'renewal must refresh the cookie'
    assert 'Max-Age=' in set_cookie
    with db.reading() as conn:
        remaining = conn.execute("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,)).fetchone()[0]
    assert remaining > db.now() + 3000


def test_d36_temp_password_blocks_api_until_changed(mall):
    client, headers = mall
    me = client.get(PREFIX + '/auth/me', headers=headers['demo_user']).json()['data']['user']
    reset = client.post(PREFIX + "/admin/users/" + me['id'] + '/reset-password', headers=headers['demo_admin'],
                        json={'password': 'Temp-reset-2026'})
    assert reset.status_code == 200, reset.text
    assert reset.json()['data']['must_change_password'] is True
    login = client.post(PREFIX + '/auth/login', json={'username': 'demo_user', 'password': 'Temp-reset-2026', 'client': 'bearer'})
    assert login.status_code == 200, login.text
    assert login.json()['data']['user']['must_change_password'] is True
    temp_headers = {'Authorization': 'Bearer ' + login.json()['data']['token']}
    blocked = client.get(PREFIX + '/orders', headers=temp_headers)
    assert blocked.status_code == 403 and blocked.json()['error']['code'] == 'MUST_CHANGE_PASSWORD', blocked.text
    assert client.get(PREFIX + '/auth/me', headers=temp_headers).status_code == 200
    changed = client.post(PREFIX + '/auth/password', headers=temp_headers,
                          json={'old_password': 'Temp-reset-2026', 'new_password': 'Brand-new-2026'})
    assert changed.status_code == 200, changed.text
    relogin = client.post(PREFIX + '/auth/login', json={'username': 'demo_user', 'password': 'Brand-new-2026'})
    assert relogin.json()['data']['user']['must_change_password'] is False