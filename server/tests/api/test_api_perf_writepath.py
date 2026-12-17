"""Write path: per-thread connection reuse, PRAGMA settings and transaction throughput."""
import time

from conftest import *  # noqa: F401,F403
import server.db as db


def test_connection_reused_per_thread(env):
    a = db.connect()
    b = db.connect()
    assert a is b, "同一线程应复用同一连接"
    if db.is_mysql(a):
        assert a.execute("SELECT @@session.transaction_isolation").fetchone()[0] == "READ-COMMITTED"
        assert a.execute("SELECT @@session.innodb_lock_wait_timeout").fetchone()[0] == 20
        assert a.execute("SELECT @@global.innodb_flush_log_at_trx_commit").fetchone()[0] == 1
        return
    assert a.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    # R2-004：资金记录默认 FULL(2)；可用 MALL_SQLITE_SYNCHRONOUS=NORMAL 换取吞吐。
    assert a.execute("PRAGMA synchronous").fetchone()[0] == 2, "synchronous 默认应为 FULL(2)"


def test_synchronous_can_be_relaxed_explicitly(env, monkeypatch):
    if db.is_mysql():
        # SQLite-specific tuning must never weaken MySQL durability on reconnect.
        for mode in ("NORMAL", "bogus"):
            monkeypatch.setenv("MALL_SQLITE_SYNCHRONOUS", mode)
            db.close_local()
            assert db.connect().execute("SELECT @@global.innodb_flush_log_at_trx_commit").fetchone()[0] == 1
            assert db.connect().execute("SELECT @@session.transaction_isolation").fetchone()[0] == "READ-COMMITTED"
        db.close_local()
        return
    monkeypatch.setenv("MALL_SQLITE_SYNCHRONOUS", "NORMAL")
    db.close_local()
    assert db.connect().execute("PRAGMA synchronous").fetchone()[0] == 1
    monkeypatch.setenv("MALL_SQLITE_SYNCHRONOUS", "bogus")
    db.close_local()
    assert db.connect().execute("PRAGMA synchronous").fetchone()[0] == 2
    db.close_local()


def test_sequential_write_p95_under_50ms(env):
    latencies = []
    for i in range(30):
        with db.transaction() as conn:
            t0 = time.perf_counter()
            conn.execute("INSERT INTO settings(`key`,`value`) VALUES(?,?)", (f"perf_probe_{i}", "1"))
            latencies.append((time.perf_counter() - t0) * 1000)
    latencies.sort()
    p95 = latencies[int(len(latencies) * 0.95) - 1]
    assert p95 < 50, f"顺序写 p95 {p95:.2f}ms 超过 50ms"
