"""Exercise the domain preview in a fresh loopback-only MySQL and check restart safety. No cloud credentials."""
import http.client
import zipfile
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote
import pymysql

from application import ROOT, Mall, verify_test_build
from localdb import free_port, server


def fetch_http(port, url):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        client.request("GET", url)
        response = client.getresponse()
        return response.status, response.read()
    finally:
        client.close()


def verify_guards(cmd, base, config, env):
    """Simulate two bad operator selections on the disposable loopback server only."""
    assert config["host"] == "127.0.0.1" and config["database"] == "liyun_preview_1215"
    url = env["MALL_TEST_JDBC_URL"]
    assert url.startswith(f"jdbc:mysql://127.0.0.1:{config['port']}/liyun_preview_1215?")
    with pymysql.connect(**config) as db, db.cursor() as cur:
        cur.execute("SELECT @@datadir")
        assert Path(cur.fetchone()[0]).resolve() == (base / "data").resolve()
        cur.execute("CREATE DATABASE previous_guard_lab CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
        cur.execute("CREATE TABLE local_guard_probe (id INTEGER PRIMARY KEY, note VARCHAR(32))")
        cur.execute("INSERT INTO local_guard_probe VALUES (7, 'keep this row')")
        for name, error in (
            ("liyun_preview_1215", "Preview requires an empty or previously initialized preview database"),
            ("previous_guard_lab", "Refusing to initialize a non-preview database or payment environment"),
        ):
            if name == "previous_guard_lab":
                cur.execute("RENAME TABLE liyun_preview_1215.local_guard_probe TO previous_guard_lab.local_guard_probe")
            settings = dict(env, MALL_MYSQL_DATABASE=name,
                            MALL_TEST_JDBC_URL=url.replace("/liyun_preview_1215?", f"/{name}?"))
            log = base / f"rejected-{name}.log"
            with log.open("wb") as out:
                proc = subprocess.run(cmd, cwd=base, stdout=out, stderr=out, env=settings, timeout=150)
            assert proc.returncode != 0 and error in log.read_text(encoding="utf8", errors="replace"), name
            cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s", (name,))
            assert cur.fetchall() == (("local_guard_probe",),), name
            cur.execute(f"SELECT * FROM {name}.local_guard_probe")
            assert cur.fetchall() == ((7, "keep this row"),), name
            print("PASS Startup refused " + ("a nonempty preview without its marker" if name == "liyun_preview_1215"
                                             else "a wrong database name") + " and preserved the table and row", flush=True)


def check():
    artifact = verify_test_build()
    with zipfile.ZipFile(artifact) as bundle:
        indexed = "BOOT-INF/classes/mall-db/004-catalog.sql" in bundle.namelist()
    with server() as (base, config, env):
        with pymysql.connect(**config) as conn, conn.cursor() as cur:
            cur.execute("SELECT @@datadir")
            assert Path(cur.fetchone()[0]).resolve() == (base / "data").resolve()
            cur.execute("CREATE DATABASE liyun_preview_1215 CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
        config["database"] = "liyun_preview_1215"
        jar, keys = base / "service.jar", base / "keys"
        keys.mkdir()
        shutil.copyfile(artifact, jar)
        dummy = secrets.token_hex(32)
        for name, value in [("seed",dummy), ("spring.datasource.password",config["password"]),
                            ("spring.rabbitmq.password",secrets.token_hex(32)), ("liyun.search.password",secrets.token_hex(32))]:
            (keys / name).write_text(value, encoding="utf8")
        env.pop("MALL_MYSQL_PASSWORD")
        env.pop("MALL_SEED_PASSWORD")
        port, stats = free_port(), free_port()
        site = "https://liyunzp.ltd"
        env.update(
            MALL_ALLOWED_ORIGINS=site+",https://www.liyunzp.ltd", MALL_PUBLIC_BASE_URL=site, MALL_PORT=str(port),
            MALL_QRCODE_MODE="link", MALL_ENV="development", SPRING_PROFILES_ACTIVE="test",
            MALL_TEST_JDBC_URL=env["MALL_TEST_JDBC_URL"].replace("/mall_test?", "/liyun_preview_1215?"),
            MALL_MYSQL_DATABASE=config["database"], MALL_PROFITSHARING_PROVIDER="mock", MALL_LOGISTICS_PROVIDER="mock",
            MALL_MYSQL_PASSWORD_FILE=str(keys / "spring.datasource.password"),
            SPRING_CONFIG_IMPORT="configtree:" + keys.resolve().as_posix() + "/",
            LIYUN_PREVIEW_ENABLED="true", LIYUN_FLOW_ENABLED="true",
            LIYUN_MQ_ENABLED="true", LIYUN_MAINTENANCE_ENABLED="true",
            LIYUN_SENTINEL_ENABLED="true", LIYUN_SEARCH_QPS="1",
            LIYUN_SEARCH_ENABLED="true", LIYUN_ES_URL=f"http://127.0.0.1:{free_port()}",
            LIYUN_PREVIEW_PICTURES=str(ROOT.parent / "liyun-miniapp/static/liyun"),
            LIYUN_METRICS_PORT=str(stats), MANAGEMENT_SERVER_ADDRESS="127.0.0.1",
            SPRING_RABBITMQ_HOST="127.0.0.1", SPRING_RABBITMQ_PORT=str(free_port()),
            SPRING_RABBITMQ_USERNAME="sandbox", SPRING_RABBITMQ_LISTENER_SIMPLE_AUTO_STARTUP="false",
            SPRING_TASK_SCHEDULING_POOL_SIZE="3", SPRING_DATA_REDIS_PORT=str(free_port()),
        )
        cmd = ["java", "-Dfile.encoding=UTF-8", "-Xmx640m", "-jar", str(jar), "--server.address=127.0.0.1"]
        verify_guards(cmd, base, config, env)
        snapshot = None
        for iteration in range(2):
            log = base / f"preview-{iteration}.log"
            with pymysql.connect(**config) as db, log.open("wb") as out:
                api = Mall(port, db, dummy, base, env)
                proc = subprocess.Popen(cmd, cwd=base, stdout=out, stderr=out, env=env)
                try:
                    for _ in range(400):
                        assert proc.poll() is None, "Preview exited"
                        if "Isolated preview data ready" in log.read_text(encoding="utf8",errors="replace"):
                            break
                        time.sleep(.5)
                    else:
                        raise RuntimeError("Preview did not become ready")
                    assert api.call("/health")["status"]=="ok"
                    count = api.scalar("SELECT COUNT(*) FROM products WHERE kind='goods' AND status='approved'")
                    assert count == 100, count
                    if indexed:
                        assert api.scalar("""SELECT COUNT(DISTINCT INDEX_NAME) FROM information_schema.statistics
                            WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='products' AND IS_VISIBLE='YES'
                            AND INDEX_NAME IN ('ly_goods_count','ly_goods_newest','ly_goods_city','ly_goods_type')""") == 4
                        assert api.scalar("SELECT COUNT(*) FROM products WHERE ly_listed_good=1")==100
                    assert api.scalar("SELECT COUNT(*) FROM products WHERE kind='water'") == 1
                    assert api.scalar("SELECT COUNT(*) FROM users") == 20
                    assert api.scalar("SELECT COUNT(*) FROM work_staff") == 13
                    assert api.scalar("SELECT COUNT(*) FROM work_files") == 0
                    assert api.scalar("SELECT COUNT(*) FROM orders WHERE status='completed'") == 1
                    assert api.scalar("SELECT COUNT(*) FROM profitsharing_orders WHERE mode='mock'") == 1
                    assert api.scalar("SELECT COUNT(*) FROM ACT_HI_PROCINST WHERE END_TIME_ IS NOT NULL") == 1
                    assert api.scalar("SELECT COUNT(*) FROM work_applications WHERE status=2") == 1
                    api.login("demo_admin")
                    assert api.call("/work/flows","demo_admin")["enabled"] is True
                    assert api.call("/work/inbox","demo_admin") == []
                    results=api.call("/catalog/products?q="+quote("莓茶"))
                    assert results["total"] == 10, results["total"]
                    # Low threshold exclusively for this disposable JVM. A window may roll over mid-check.
                    for _ in range(3):
                        status, body, _ = api.raw("/catalog/products?q=" + quote("蜂蜜"))
                        if status == 429:
                            assert body["error"]["code"] == "SEARCH_BUSY"
                            break
                        assert status == 200 and body["data"]["total"] == 10
                    else:
                        raise AssertionError("Search QPS threshold not enforced")
                    assert api.call("/catalog/products")["total"] == 100
                    time.sleep(1.5)
                    assert api.call("/catalog/products?q=" + quote("蜂蜜"))["total"] == 10
                    api.passed("Sentinel limits keyword searches, leaves browsing available and restores search after the window")
                    assert len(api.query("SELECT id FROM ly_event WHERE state IN ('waiting','inflight')")) == 3
                    identity=api.query("SELECT seeded_at,sample_order,sample_form FROM ly_preview_marker")
                    assert identity[0][0]
                    if snapshot is not None:
                        assert snapshot == identity
                    else:
                        snapshot = identity
                    api.passed("Dedicated preview database seeds only once, creates 100 specialty goods, staff, sample approval and mock settlement")
                    for _ in range(40):
                        if api.scalar("SELECT MAX(attempts) FROM ly_event") > 0:
                            break
                        time.sleep(.5)
                    assert api.scalar("SELECT MAX(attempts) FROM ly_event") > 0
                    assert api.scalar("SELECT COUNT(*) FROM ly_event WHERE state IN ('done','parked')") == 0
                    api.passed("Three durable events survive an unavailable broker without false delivery")
                    status, payload = fetch_http(stats, "/actuator/prometheus")
                    assert status == 200 and b"liyun_mq_backlog" in payload, (status, payload[:100])
                    assert re.search(rb'(?m)^liyun_search_requests_total\{[^}]*engine="mysql"[^}]*\} [1-9]', payload)
                    assert re.search(rb'(?m)^liyun_search_ready\{[^}]*application="liyun-mall"[^}]*\} 0(?:\.0+)?\r?$', payload)
                    api.passed("MySQL fallback for a missing Elasticsearch node returns all ten matching products")
                    assert fetch_http(port, "/actuator/prometheus")[0] != 200
                    api.passed("Metrics isolated on management connector")
                except BaseException:
                    text = log.read_text(encoding="utf8",errors="replace").replace(config["password"],"***").replace(dummy,"***")
                    print("\n".join(line[:330] for line in text.splitlines() if any(
                        key in line for key in ("ERROR", "Caused by:", "Exception:", "PreviewBootstrap.", "APPLICATION FAILED", "Error:", "not found")
                    ))[-3000:])
                    raise
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait(20)
            if iteration == 0:
                # Reproduce an older preview schema on the isolated, disposable fixture. No existing
                # contents are lost. On restart the new table should be created without reseeding.
                with pymysql.connect(**config) as db, db.cursor() as cursor:
                    cursor.execute("SELECT @@datadir")
                    assert Path(cursor.fetchone()[0]).resolve() == (base / "data").resolve()
                    cursor.execute("RENAME TABLE work_files TO fixture_prior_files")
                    # Only this disposable fixture, immediately after verifying its private data path.
                    if indexed:
                        cursor.execute("""ALTER TABLE products DROP INDEX ly_goods_count,
                            DROP INDEX ly_goods_newest, DROP INDEX ly_goods_city, DROP INDEX ly_goods_type,
                            DROP COLUMN ly_listed_good, DROP COLUMN ly_short_category""")
        changes = "file table and catalog indexes" if indexed else "file table"
        print(f"PASS Preview restart added the {changes} and kept the original form and order identifiers")


if __name__ == "__main__":
    check()
