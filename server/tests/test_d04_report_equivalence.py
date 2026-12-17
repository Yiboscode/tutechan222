"""D04: products aggregation must equal legacy semantics; fast on 200k orders."""
import os
import time

import pytest

from server import db
from server.admin import report_data
from server.seed import seed

PASSWORD = 'Test-password-2026'


def _old_products(conn, lower=0, upper=10 ** 12, city_id=""):
    return db.rows(conn, "SELECT p.id,p.name,p.category,COALESCE(SUM(CASE WHEN o.status='completed' THEN json_extract(j.value,'$.quantity') ELSE 0 END),0) AS quantity,COALESCE(SUM(CASE WHEN o.status='completed' THEN json_extract(j.value,'$.quantity')*json_extract(j.value,'$.price_cents') ELSE 0 END),0) AS revenue_cents FROM products p LEFT JOIN orders o ON o.created_at>=? AND o.created_at<? AND (?='' OR o.city_id=?) LEFT JOIN json_each(o.items) j ON json_extract(j.value,'$.product_id')=p.id WHERE (?='' OR p.city_id=?) GROUP BY p.id", (lower, upper, city_id, city_id, city_id, city_id))


def test_report_products_semantics(tmp_path, monkeypatch):
    monkeypatch.setenv('MALL_ENV', 'development')
    monkeypatch.setenv('MALL_DB', str(tmp_path / 'd04.sqlite3'))
    monkeypatch.setenv('MALL_MEDIA_ROOT', str(tmp_path / 'media'))
    monkeypatch.setenv('MALL_SEED_PASSWORD', PASSWORD)
    seed()
    db.init_db()
    conn = db.connect()
    try:
        new = report_data(conn)
        old = _old_products(conn)
        by_id = lambda rows: {r['id']: (r['quantity'], r['revenue_cents']) for r in rows}
        assert by_id(new['products']) == by_id(old), 'aggregation must match legacy semantics'
        assert new['summary']['sales_count'] == sum(x['quantity'] for x in new['products'])
    finally:
        conn.close()


STRESS_DB = os.environ.get('MALL_STRESS_DB', '')


@pytest.mark.skipif(not (STRESS_DB and os.path.exists(STRESS_DB)),
                    reason='set MALL_STRESS_DB to a generated 200k-order database to run')
def test_report_fast_on_200k():
    os.environ['MALL_ENV'] = 'development'
    os.environ['MALL_DB'] = STRESS_DB
    os.environ['MALL_MEDIA_ROOT'] = os.path.join(os.path.dirname(STRESS_DB), 'media')
    db.init_db()
    conn = db.connect()
    try:
        t0 = time.monotonic()
        report_data(conn)
        ms = (time.monotonic() - t0) * 1000
        assert ms < 1500, f'report took {ms:.0f} ms on 200k orders'
        pid = conn.execute("SELECT id FROM products WHERE status='approved' LIMIT 1").fetchone()[0]
        t0 = time.monotonic()
        conn.execute("SELECT review FROM orders WHERE review IS NOT NULL AND EXISTS(SELECT 1 FROM json_each(items) j WHERE json_extract(j.value,'$.product_id')=?) ORDER BY created_at DESC LIMIT 100", (pid,)).fetchall()
        rms = (time.monotonic() - t0) * 1000
        assert rms < 50, f'review query took {rms:.0f} ms'
    finally:
        conn.close()