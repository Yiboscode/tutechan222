"""D43: product_views issues a constant number of queries, not one per image."""
from server import catalog, db
from server.seed import seed

PASSWORD = 'Test-password-2026'


def test_product_views_constant_query_count(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd43c.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    db.init_db()
    conn = db.connect()
    try:
        rows = conn.execute("SELECT * FROM products LIMIT 10").fetchall()
        statements = []
        conn.set_trace_callback(lambda sql: statements.append(sql))
        catalog.product_views(conn, rows)
        conn.set_trace_callback(None)
        assert len(statements) <= 2, f'{len(statements)} statements executed: {statements[:6]}'
    finally:
        conn.close()
