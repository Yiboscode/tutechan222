"""Registration throttle must survive intervening successful logins."""
import uuid

import pytest
from fastapi.testclient import TestClient

from server.main import create_app
from server.seed import seed

PASSWORD = 'Test-password-2026'
PREFIX = '/mall-api'


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'reg.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    with TestClient(create_app()) as client:
        yield client


def test_register_hourly_limit_not_reset_by_login(mall):
    client = mall
    for i in range(30):
        r = client.post(PREFIX + '/auth/register', json={
            'username': f'rl_{uuid.uuid4().hex[:8]}', 'password': PASSWORD,
            'name': f'限流{i}', 'phone': '13800000001'})
        assert r.status_code == 200, r.text
        login = client.post(PREFIX + '/auth/login', json={
            'username': 'demo_user', 'password': PASSWORD, 'client': 'bearer'})
        assert login.status_code == 200, login.text
    blocked = client.post(PREFIX + '/auth/register', json={
        'username': f'rl_{uuid.uuid4().hex[:8]}', 'password': PASSWORD,
        'name': '超限', 'phone': '13800000001'})
    assert blocked.status_code == 429, f'31st registration must be throttled, got {blocked.status_code}'
    assert blocked.json()['error']['code'] == 'RATE_LIMIT'