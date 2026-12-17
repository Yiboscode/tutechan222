"""Operational entry points: server/cli.py (init-admin, expire-orders, check-ledger) and server/worker.py."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from server import auth, commerce, db


PASSWORD = "Test-password-2026"


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    monkeypatch.setenv("MALL_ENV", "development")
    monkeypatch.setenv("MALL_DB", str(tmp_path / "cli.sqlite3"))
    monkeypatch.setenv("MALL_MEDIA_ROOT", str(tmp_path / "media"))
    db.init_db()
    return tmp_path


def run_cli(cli_env, args, password=None, expect_code=0):
    """运行 python -m server.cli，返回 (returncode, stdout, stderr)。"""
    env = dict(os.environ)
    env["MALL_ENV"] = "development"
    env["MALL_DB"] = str(cli_env / "cli.sqlite3")
    env["MALL_MEDIA_ROOT"] = str(cli_env / "media")
    stdin = (password + "\n") if password else None
    r = subprocess.run(
        [sys.executable, "-m", "server.cli"] + args,
        capture_output=True, text=True, env=env, input=stdin, timeout=60,
        cwd=str(Path(__file__).resolve().parents[3]),
    )
    assert r.returncode == expect_code, f"CLI {args} expected {expect_code} got {r.returncode}: {r.stderr[:300]}"
    return r.stdout


def test_cli_check_ledger_balanced(cli_env):
    """check-ledger：平衡账本退出0。"""
    out = run_cli(cli_env, ["check-ledger"])
    data = json.loads(out.strip().splitlines()[-1])
    assert data["ledger_balance_cents"] == 0


def test_cli_check_ledger_unbalanced(cli_env):
    """check-ledger：破坏平衡后退出1。"""
    with db.transaction() as conn:
        conn.execute("INSERT INTO ledgers VALUES(?,?,?,?,?,?,?,?,?)",
                     (db.uid("le_"), "test-unbalanced", None, "platform", "platform", 100, "test", "不平衡测试", db.now()))
    r = subprocess.run(
        [sys.executable, "-m", "server.cli", "check-ledger"],
        capture_output=True, text=True,
        env={**os.environ, "MALL_ENV": "development", "MALL_DB": str(cli_env / "cli.sqlite3")},
        timeout=60, cwd=str(Path(__file__).resolve().parents[3]),
    )
    assert r.returncode == 1


def test_cli_expire_orders(cli_env):
    """expire-orders：过期订单处理。"""
    # 建一个用户和过期订单
    with db.transaction() as conn:
        pw_hash = auth.password_hash(PASSWORD)
        city = db.uid("city_")
        conn.execute("INSERT INTO cities VALUES(?,?,1)", (city, "测试市"))
        com = db.uid("com_")
        conn.execute("INSERT INTO communities VALUES(?,?,?,?,?,1)", (com, city, "测试小区", 29.11, 110.47))
        mer = db.uid("mer_")
        conn.execute("INSERT INTO merchants(id,name,city_id,source,status) VALUES(?,?,?,?,?)", (mer, "测试商家", city, "test", "approved"))
        u = auth.create_user(conn, username="expireuser", password=PASSWORD, name="过期用户", role="user", city_id=city, password_hash_value=pw_hash)
        addr = db.uid("ad_")
        conn.execute("INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,is_default) VALUES(?,?,?,?,?,?,?,?,?,1)",
                     (addr, u["id"], "测试", "13800000001", city, com, "测试地址", 29.11, 110.47))
        pid = db.uid("p_")
        conn.execute("INSERT INTO products(id,name,category,city_id,merchant_id,kind,price_cents,stock,status,description,images,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (pid, "测试商品", "分类", city, mer, "goods", 1000, 10, "approved", "test", "[]", db.now(), db.now()))
        oid = db.uid("o_")
        conn.execute("INSERT INTO orders(id,number,checkout_id,kind,user_id,merchant_id,store_id,city_id,address,items,total_cents,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (oid, "M" + oid[2:].upper(), db.uid("co_"), "goods", u["id"], mer, None, city,
                      json.dumps({}), json.dumps([{"product_id": pid, "quantity": 1, "name": "x", "price_cents": 1000}]),
                      1000, "pending_payment", db.now() - 7200, db.now() - 3600))
    out = run_cli(cli_env, ["expire-orders"])
    assert "Expired" in out
    # 库存应恢复
    with db.reading() as conn:
        stock = conn.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0]
        assert stock == 11


def test_cli_init_admin(cli_env, monkeypatch):
    """init-admin：创建管理员（直接调用 main，monkeypatch getpass）。"""
    import getpass
    from server import cli
    monkeypatch.setattr(cli, "db", db)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": PASSWORD)
    monkeypatch.setattr("sys.argv", ["server.cli", "init-admin", "--username", "cliadmin"])
    cli.main()
    with db.reading() as conn:
        row = conn.execute("SELECT username, role FROM users WHERE username='cliadmin'").fetchone()
        assert row and row["role"] == "admin"


def test_worker_runs(cli_env):
    """worker：单次任务运行，无错误时退出0。"""
    env = {**os.environ, "MALL_ENV": "development", "MALL_DB": str(cli_env / "cli.sqlite3"), "MALL_MEDIA_ROOT": str(cli_env / "media")}
    r = subprocess.run(
        [sys.executable, "-m", "server.worker"],
        capture_output=True, text=True, env=env, timeout=60,
        cwd=str(Path(__file__).resolve().parents[3]),
    )
    assert r.returncode == 0, r.stderr[:300]
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert "completed" in data and "errors" in data