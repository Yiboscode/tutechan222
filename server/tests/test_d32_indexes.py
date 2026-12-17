"""D32 regression: hot queries must use indexes, not full table scans."""
import os
import sys

from server import db


def test_hot_queries_use_indexes(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "indexes.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    db.init_db()

    queries = {
        "delivery_events by order": ("SELECT * FROM delivery_events WHERE order_id='x'", "delivery_events_order"),
        "orders by merchant+date": ("SELECT * FROM orders WHERE merchant_id='x' ORDER BY created_at", "orders_merchant_date"),
        "orders by store+date": ("SELECT * FROM orders WHERE store_id='x' ORDER BY created_at", "orders_store_date"),
        "orders by rider": ("SELECT * FROM orders WHERE rider_id='x'", "orders_rider"),
        "orders by status+expiry": ("SELECT * FROM orders WHERE status='pending_payment' AND expires_at<=1", "orders_status_expires"),
        "orders by date": ("SELECT * FROM orders WHERE created_at>=1", "orders_created"),
        "inventory by product": ("SELECT * FROM inventory WHERE product_id='x'", "inventory_product"),
        "followups by order": ("SELECT * FROM followups WHERE order_id='x'", "followups_order"),
        "ledgers by order": ("SELECT * FROM ledgers WHERE order_id='x'", "ledgers_order"),
        "products by merchant+date": ("SELECT * FROM products WHERE merchant_id='x' ORDER BY created_at", "products_merchant_date"),
    }
    conn = db.connect()
    try:
        for name, (sql, index) in queries.items():
            plan = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql).fetchall()]
            detail = " | ".join(plan)
            assert any(index in row for row in plan), f"{name}: plan {detail} does not use {index}"
    finally:
        conn.close()