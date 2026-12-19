"""Regression for the daily roll-up and repeated order-line aggregation."""
import json
import sqlite3

from server.admin import report_data


def test_report_basket_multiplicity_city_and_local_day():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript("""
        CREATE TABLE orders (user_id TEXT, created_at INTEGER, paid_at INTEGER, paid_cents INTEGER,
                             status TEXT, city_id TEXT, items TEXT);
        CREATE INDEX orders_user_created ON orders(user_id,created_at);
        CREATE TABLE users (id TEXT, created_at INTEGER, city_id TEXT);
        CREATE TABLE sessions (user_id TEXT, created_at INTEGER);
        CREATE TABLE products (id TEXT, name TEXT, category TEXT, city_id TEXT);
        INSERT INTO products VALUES ('tea','green','local','a'),('honey','amber','local','a'),('oil','seed','local','b');
        """)
        def item(key, price, n=1):
            return {"product_id":key, "price_cents":price, "quantity":n}
        basket = json.dumps([item('tea',100,2),item('tea',50),item('honey',80)])
        conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", [
            ('x',57598,57598,330,'completed','a',basket),
            ('x',57599,57599,330,'completed','a',basket),
            ('x',57599,57599,330,'refunded','a',basket),
            ('y',57600,57600,340,'paid','a',basket),
            ('y',57601,None,0,'cancelled','a',basket),
            ('z',57602,57602,990,'completed','b',json.dumps([item('oil',990)])),
        ])
        report=report_data(conn)
        assert report["daily"]==[
            {"day":"1970-01-01","order_count":3,"revenue_cents":660},
            {"day":"1970-01-02","order_count":3,"revenue_cents":990},
        ]
        assert (report["paid_cents"],report["refunded_cents"],report["revenue_cents"])==(2320,330,1650)
        assert (report["order_count"],report["purchasing_users"],report["sales_count"])==(6,3,9)
        local=report_data(conn,city_id="a",to_date="1970-01-01")
        assert [(r["id"],r["quantity"],r["revenue_cents"]) for r in local["products"]]==[("tea",6,500),("honey",2,160)]
        assert local["order_count"]==3 and local["purchasing_users"]==1 and local["paid_cents"]==990
        empty=report_data(conn,city_id="a",from_date="1970-01-03")
        assert empty["daily"]==[] and all(not n for n in empty["summary"].values())
    finally:
        conn.close()
