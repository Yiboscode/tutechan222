"""Coverage for admin.py and management.py."""
import io
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from server.main import create_app
from server.seed import seed

PASSWORD = 'Test-password-2026'
PREFIX = '/mall-api'


@pytest.fixture
def mall(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'cov.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seeded = seed()
    with TestClient(create_app()) as client:
        headers, users = {}, {}
        for account in seeded['accounts']:
            r = client.post(PREFIX + '/auth/login', json={'username': account['username'], 'password': PASSWORD, 'client': 'bearer'})
            assert r.status_code == 200, r.text
            headers[account['username']] = {'Authorization': 'Bearer ' + r.json()['data']['token']}
            users[account['username']] = r.json()['data']['user']
        yield client, seeded, headers, users


def req(mall, method, path, actor='demo_admin', body=None, expected=200):
    client, _, headers, _ = mall
    r = client.request(method, PREFIX + path, headers=headers[actor], json=body)
    assert r.status_code == expected, r.text
    return r.json().get('data')


def make_order(mall, quantity=1):
    _, seeded, _, _ = mall
    return req(mall, 'POST', '/orders', 'demo_user', {
        'address_id': seeded['customer_address_id'], 'idempotency_key': uuid.uuid4().hex,
        'items': [{'product_id': seeded['product_ids'][0], 'quantity': quantity}]})['orders'][0]


def upload_proof(mall, actor='demo_admin'):
    image = Image.new('RGB', (10, 10), 'green')
    buf = io.BytesIO()
    image.save(buf, 'PNG')
    response = mall[0].post(PREFIX + '/media', headers=mall[2][actor],
                             files={'file': ('proof.png', buf.getvalue(), 'image/png')}, data={'kind': 'license'})
    assert response.status_code == 200, response.text
    return response.json()['data']['id']


def test_admin_merchants_stores_users_crud(mall):
    _, seeded, _, _ = mall
    city = seeded['city_id']
    community = seeded['community_id']
    m = req(mall, 'POST', '/admin/merchants', body={'username': f'cm_{uuid.uuid4().hex[:6]}', 'password': 'Merchant-Cov-2026', 'name': 'cov-merchant', 'city_id': city, 'phone': '13900000001'})
    assert m['user']['id']
    req(mall, 'PATCH', f"/admin/merchants/{m['id']}", body={'name': 'cov-merchant-2', 'source': 'test'})
    new_com = req(mall, 'POST', '/admin/communities', body={'name': f'cov-com-{uuid.uuid4().hex[:5]}', 'city_id': city, 'latitude': 29.11, 'longitude': 110.41})
    s = req(mall, 'POST', '/admin/stores', body={'username': f'cs_{uuid.uuid4().hex[:6]}', 'password': 'Store-Cov-2026', 'name': 'cov-store', 'city_id': city, 'community_id': new_com['id'], 'owner_name': 'owner', 'phone': '13900000002', 'latitude': 29.1, 'longitude': 110.4})
    req(mall, 'PATCH', f"/admin/stores/{s['id']}", body={'name': 'cov-store-2', 'active': True})
    u = req(mall, 'POST', '/admin/users', body={'username': f'cu_{uuid.uuid4().hex[:6]}', 'password': 'User-Cov-2026', 'name': 'cov-user', 'role': 'user', 'city_id': city})
    req(mall, 'PATCH', f"/admin/users/{u['id']}", body={'name': 'cov-user-2'})
    req(mall, 'POST', f"/admin/users/{u['id']}/reset-password", body={'password': 'Reset-Cov-2026'})
    assert req(mall, 'GET', '/admin/users?q=demo')['total'] >= 1


def test_admin_buyout_and_review_flow(mall):
    _, seeded, _, _ = mall
    store = req(mall, 'GET', '/admin/stores?page=1&page_size=50')['items'][0]
    proof = upload_proof(mall)
    out = req(mall, 'POST', f"/admin/stores/{store['id']}/buyout", body={'confirm': False, 'note': 'registered'})
    assert out['status'] == 'registered'
    r = mall[0].post(PREFIX + f"/admin/stores/{store['id']}/buyout", headers=mall[2]['demo_admin'],
                     json={'confirm': True, 'note': 'x', 'proof_media_id': proof})
    assert r.status_code == 409, r.text
    product = req(mall, 'GET', '/admin/products?page=1&page_size=50')['items'][0]
    req(mall, 'POST', f"/admin/products/{product['id']}/review", body={'approve': True})
    req(mall, 'POST', f"/admin/products/{product['id']}/status", body={'status': 'offline'})
    req(mall, 'POST', f"/admin/products/{product['id']}/status", body={'status': 'approved'})


def test_admin_settings_permissions_reports_export(mall):
    req(mall, 'PATCH', '/admin/settings', body={'video_min_seconds': 20, 'video_max_seconds': 40})
    assert req(mall, 'GET', '/admin/settings')['video_min_seconds'] == 20
    matrix = req(mall, 'GET', '/admin/permissions')
    matrix['0'] = ['marketing.self', 'marketing.team']
    req(mall, 'PATCH', '/admin/permissions', body=matrix)
    assert req(mall, 'GET', '/admin/reports')['summary']
    assert req(mall, 'GET', '/admin/overview')['pending_products'] >= 0
    assert req(mall, 'GET', '/admin/finance')['ledger_balance_cents'] == 0
    for module in ('reports', 'sales', 'users-report', 'products', 'orders', 'finance', 'users'):
        r = mall[0].get(PREFIX + f'/admin/export/{module}.csv', headers=mall[2]['demo_admin'])
        assert r.status_code == 200 and r.text.startswith('\ufeff')
    for module in ('merchants', 'stores', 'users', 'cities', 'communities', 'products', 'orders', 'licenses',
                   'settlements', 'withdrawals', 'audit', 'outbox', 'refunds', 'ledgers'):
        assert req(mall, 'GET', f'/admin/{module}?page=1&page_size=5')['total'] >= 0
    assert mall[0].get(PREFIX + '/admin/unknown', headers=mall[2]['demo_admin']).status_code == 404


def test_admin_cities_communities(mall):
    city = req(mall, 'POST', '/admin/cities', body={'name': f'cov-city-{uuid.uuid4().hex[:5]}'})
    community = req(mall, 'POST', '/admin/communities', body={'name': f'cov-com-{uuid.uuid4().hex[:5]}', 'city_id': city['id'], 'latitude': 29.1, 'longitude': 110.4})
    req(mall, 'PATCH', f"/admin/communities/{community['id']}", body={'name': 'cov-com-2', 'active': True})
    req(mall, 'PATCH', f"/admin/cities/{city['id']}", body={'name': 'cov-city-2', 'active': False})


def test_store_flow_profile_orders_followups_dispatch(mall):
    seeded = mall[1]
    req(mall, 'PATCH', '/store/profile', 'demo_store', {'description': 'cov-desc', 'note': 'n', 'service': 's'})
    assert req(mall, 'GET', '/store/overview', 'demo_store')['order_count'] >= 0
    assert req(mall, 'GET', '/store/orders?page=1&page_size=50', 'demo_store')['total'] >= 0
    assert req(mall, 'GET', '/store/customers', 'demo_store')['total'] >= 0
    water = req(mall, 'GET', '/water', 'demo_user')['products'][0]
    wo = req(mall, 'POST', '/water/orders', 'demo_user', {'product_id': water['id'], 'quantity': 1, 'address_id': seeded['customer_address_id'], 'idempotency_key': uuid.uuid4().hex})['orders'][0]
    req(mall, 'POST', f"/orders/{wo['id']}/sandbox-pay", 'demo_user')
    req(mall, 'POST', f"/store/orders/{wo['id']}/dispatch", 'demo_store', {})
    req(mall, 'POST', f"/store/orders/{wo['id']}/followups", 'demo_store', {'note': 'cov-note'})
    assert req(mall, 'GET', '/store/earnings', 'demo_store')['balance_cents'] >= 0


def test_delivery_flow_accept_complete_stats(mall):
    order = make_order(mall)
    req(mall, 'POST', f"/orders/{order['id']}/sandbox-pay", 'demo_user')
    req(mall, 'POST', f"/merchant/orders/{order['id']}/ship", 'demo_merchant',
        {'carrier_code': 'community', 'tracking_no': ''})
    stats = req(mall, 'GET', '/delivery/stats', 'demo_rider')
    assert 'available_count' in stats
    tasks = req(mall, 'GET', '/delivery/tasks?page_size=50', 'demo_rider')
    target = next((t for t in tasks['items'] if t['id'] == order['id']), None)
    if target:
        req(mall, 'POST', f"/delivery/tasks/{order['id']}/accept", 'demo_rider', {})
        req(mall, 'POST', f"/delivery/tasks/{order['id']}/complete", 'demo_rider', {})
        assert req(mall, 'GET', '/delivery/records?page_size=50', 'demo_rider')['total'] >= 1


def test_marketing_join_team_report_licenses(mall):
    _, seeded, _, _ = mall
    me = req(mall, 'GET', '/marketing/me', 'demo_user')
    if me['tier'] is None:
        req(mall, 'POST', '/marketing/join', 'demo_user', {})
    proof = upload_proof(mall, 'demo_referrer')
    lic = req(mall, 'POST', '/marketing/licenses', 'demo_referrer',
              {'kind': 'individual', 'media_id': proof, 'number': f'LIC-{uuid.uuid4().hex[:6]}'})
    req(mall, 'POST', f"/admin/licenses/{lic['id']}/review", body={'approve': True, 'note': 'ok'})
    assert mall[0].get(PREFIX + '/marketing/team', headers=mall[2]['demo_referrer']).status_code in (200, 403)
    assert mall[0].get(PREFIX + '/marketing/report', headers=mall[2]['demo_referrer']).status_code in (200, 403)


def test_withdrawal_decision_and_manual_payment(mall):
    order = make_order(mall, 1)
    req(mall, 'POST', f"/orders/{order['id']}/sandbox-pay", 'demo_user')
    req(mall, 'POST', f"/merchant/orders/{order['id']}/ship", 'demo_merchant', {'carrier_code': 'TEST', 'tracking_no': 'TEST123456'})
    req(mall, 'POST', f"/orders/{order['id']}/receive", 'demo_user')
    summary = req(mall, 'GET', '/finance/summary', 'demo_merchant')
    if summary['available_cents'] > 0:
        w = req(mall, 'POST', '/finance/withdrawals', 'demo_merchant', {'amount_cents': summary['available_cents'], 'idempotency_key': uuid.uuid4().hex})
        req(mall, 'POST', f"/admin/withdrawals/{w['id']}/decision", body={'approve': True, 'note': 'ok'})
        proof = upload_proof(mall)
        out = req(mall, 'POST', f"/admin/withdrawals/{w['id']}/manual-payment",
                  body={'confirm_manual': True, 'reference': f'REF-{uuid.uuid4().hex[:10]}', 'proof_media_id': proof, 'note': 'verified'})
        assert out['status'] == 'paid'


def test_compensation_list_and_manual_payment(mall):
    order = make_order(mall, 1)
    req(mall, 'POST', f"/orders/{order['id']}/sandbox-pay", 'demo_user')
    req(mall, 'POST', f"/orders/{order['id']}/refunds", 'demo_user', {'reason': 'fake', 'type': 'counterfeit'})
    refunds = req(mall, 'GET', '/refunds?page_size=100', 'demo_admin')
    target = next(r for r in refunds['items'] if r['order_id'] == order['id'])
    req(mall, 'POST', f"/refunds/{target['id']}/decision", body={'approve': True, 'approved_compensation_cents': 100, 'note': 'ok'})
    comps = req(mall, 'GET', '/admin/compensations')
    if comps['items']:
        proof = upload_proof(mall)
        out = req(mall, 'POST', f"/admin/compensations/{comps['items'][0]['id']}/manual-payment",
                  body={'confirm_manual': True, 'reference': f'CMP-{uuid.uuid4().hex[:10]}', 'proof_media_id': proof, 'note': 'paid-ok'})
        assert out['payment_confirmation'] == 'confirmed_manual'


def test_merchant_inventory_products_reviews(mall):
    req(mall, 'PATCH', '/merchant/profile', 'demo_merchant', {'description': 'cov-desc'})
    products = req(mall, 'GET', '/merchant/products?page=1&page_size=50', 'demo_merchant')['items']
    pid = products[0]['id']
    req(mall, 'PATCH', f'/merchant/products/{pid}', 'demo_merchant', {'description': 'changed'})
    req(mall, 'POST', f'/merchant/products/{pid}/inventory', 'demo_merchant', {'delta': 5, 'reason': 'cov', 'idempotency_key': uuid.uuid4().hex})
    assert req(mall, 'GET', '/merchant/inventory?page_size=50', 'demo_merchant')['total'] >= 1
    assert req(mall, 'GET', '/merchant/reviews?page_size=50', 'demo_merchant')['total'] >= 0
    assert req(mall, 'GET', '/merchant/overview', 'demo_merchant')['order_count'] >= 0
    assert req(mall, 'GET', '/merchant/earnings', 'demo_merchant')['balance_cents'] >= 0


def test_license_review_demotion(mall):
    proof = upload_proof(mall, 'demo_referrer')
    lic = req(mall, 'POST', '/marketing/licenses', 'demo_referrer', {'kind': 'individual', 'media_id': proof, 'number': f'LIC-R-{uuid.uuid4().hex[:6]}'})
    req(mall, 'POST', f"/admin/licenses/{lic['id']}/review", body={'approve': True, 'note': 'ok'})
    req(mall, 'POST', f"/admin/licenses/{lic['id']}/review", body={'approve': False, 'note': 'reject'})