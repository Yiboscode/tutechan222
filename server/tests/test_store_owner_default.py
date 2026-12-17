"""D44 regression: POST /admin/stores without owner_name must succeed and
default the account name to the store name (the web admin form never sends
owner_name). Before the fix, v.text(body,'owner_name',default='') rejected
the empty string with 'owner_name长度须为1至200' (400)."""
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
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'r1.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers = {}
        for account in seeded['accounts']:
            r = client.post(PREFIX + '/auth/login', json={'username': account['username'], 'password': PASSWORD, 'client': 'bearer'})
            assert r.status_code == 200, r.text
            headers[account['username']] = {'Authorization': 'Bearer ' + r.json()['data']['token']}
        yield client, headers


def test_r1_store_create_without_owner_name_defaults_to_store_name(mall):
    client, headers = mall
    admin = headers['demo_admin']
    boot = client.get(PREFIX + '/bootstrap', headers=admin).json()['data']
    city = boot['communities'][0]['city_id']
    # create a dedicated community for this probe (seed data may bind all)
    created = client.post(PREFIX + '/admin/communities', headers=admin, json={
        'name': 'r1-community-' + uuid.uuid4().hex[:6],
        'city_id': city, 'latitude': 29.11, 'longitude': 110.41})
    assert created.status_code == 200, created.text
    community = created.json()['data']
    free = [community]
    name = 'r3-store-' + uuid.uuid4().hex[:6]
    out = client.post(PREFIX + '/admin/stores', headers=admin, json={
        'username': 'r1s_' + uuid.uuid4().hex[:6],
        'password': 'Store-R1-2026',
        'name': name,
        'city_id': city,
        'community_id': community['id'],
    })
    assert out.status_code == 200, out.text
    assert out.json()['data']['user']['name'] == name, out.json()['data']['user']