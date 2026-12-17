"""D43 regression: product_views batch helper returns identical data to product_view."""
import os
import sys

from server import catalog, db

PASSWORD = 'Test-password-2026'


def test_product_views_batch_equals_single(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd43.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    from server.seed import seed
    seed()
    db.init_db()
    conn = db.connect()
    try:
        rows = conn.execute("SELECT p.* FROM products p JOIN merchants m ON m.id=p.merchant_id WHERE p.status='approved' LIMIT 10").fetchall()
        assert len(rows) >= 2
        single = [catalog.product_view(conn, r) for r in rows]
        batched = catalog.product_views(conn, rows)
        # merchant_name and images/video must match
        for s, b in zip(single, batched):
            assert s['id'] == b['id']
            assert s['merchant_name'] == b['merchant_name'], f"{s['id']} merchant mismatch"
            assert len(s['images']) == len(b['images'])
            assert s['video'] == b['video']
    finally:
        conn.close()