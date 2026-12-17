"""Run the reference server's complete suite and optional MySQL API pass in isolation."""

import json
import os
import subprocess
import sys

from localdb import ROOT, server


def populate():
    from server import db, seed

    sample = seed.seed()
    with db.transaction() as conn:
        user = next(x["id"] for x in sample["accounts"] if x["username"] == "demo_user")
        products = list(conn.execute("SELECT id,merchant_id,price_cents FROM products WHERE kind='goods'"))
        lines = [json.dumps([{"product_id": p[0], "price_cents": p[2], "quantity": 1}]) for p in products]
        now = db.now()

        def rows():
            for i in range(200000):
                k = i % len(lines)
                stamp = now - i * 20
                yield (
                    str(i),
                    str(i),
                    str(i),
                    user,
                    products[k][1],
                    sample["city_id"],
                    lines[k],
                    products[k][2],
                    products[k][2],
                    "completed" if i % 4 else "paid",
                    stamp,
                    stamp,
                    '{"rating":5}' if i % 117 == 0 else None,
                )

        conn.executemany(
            """INSERT INTO orders
            (id,number,checkout_id,kind,user_id,merchant_id,city_id,address,items,total_cents,
             paid_cents,status,created_at,paid_at,review) VALUES (?,?,?,'goods',?,?,?,'{}',?,?,?,?,?,?,?)""",
            rows(),
        )
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 200000
    db.close_local()


if __name__ == "__main__":
    with server() as (base, config, env):
        os.environ.clear()
        os.environ.update(env)
        sys.path.insert(0, str(ROOT.parent))
        mysql = "--mysql-api" in sys.argv
        if not mysql:
            env["MALL_STRESS_DB"] = str(base / "reports.sqlite3")
            os.environ["MALL_DB"] = env["MALL_STRESS_DB"]
            populate()
            print("Generated 200,000 reference orders", flush=True)
        else:
            env["MALL_TEST_MYSQL"] = "1"
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-ra",
                "--tb=short",
                "server/tests/api" if mysql else "server/tests",
            ],
            cwd=ROOT.parent,
            env=env,
            check=False,
        )
        sys.exit(result.returncode)
