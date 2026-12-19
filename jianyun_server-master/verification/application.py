"""Integration fixture for the locally built mall. Never accepts an external target."""

import hashlib
import http.client
import json
import os
import secrets
import shutil
import subprocess
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pymysql
from localdb import ROOT, apply_plan, fixture_plan, free_port, server


def lock_metrics(api):
    counters = {key.replace("lock_", "innodb_", 1): int(value) for key, value in api.query(
        """SELECT NAME, COUNT FROM INFORMATION_SCHEMA.INNODB_METRICS WHERE STATUS='enabled' AND NAME IN
        ('lock_deadlocks','lock_timeouts','lock_row_lock_waits','lock_row_lock_time','lock_row_lock_time_max')""")}
    if len(counters) != 5:
        raise AssertionError("MySQL InnoDB lock counters unavailable")
    return counters


def storage_metrics(api):
    assert api.scalar("SELECT DATABASE()") == "mall_test"
    rows = api.query("""
        SELECT VARIABLE_NAME, VARIABLE_VALUE FROM performance_schema.global_status
        WHERE VARIABLE_NAME IN ('Innodb_buffer_pool_reads','Innodb_buffer_pool_read_requests',
        'Innodb_buffer_pool_write_requests','Innodb_buffer_pool_wait_free','Innodb_data_fsyncs',
        'Innodb_data_reads','Innodb_data_writes','Innodb_log_waits','Innodb_os_log_written',
        'Innodb_rows_inserted','Innodb_rows_updated')
    """)
    return {k.lower():int(v) for k, v in rows}


def storage_delta(api, before):
    after = storage_metrics(api)
    stat = {k: v - before[k] for k, v in after.items()}
    stat["buffer_mib"] = int(api.scalar("SELECT @@innodb_buffer_pool_size")) // (1024**2)
    stat["flush_at_commit"] = int(api.scalar("SELECT @@innodb_flush_log_at_trx_commit"))
    stat["max_connections"] = int(api.scalar("SELECT @@max_connections"))
    options = dict(api.query("""SHOW VARIABLES WHERE Variable_name IN
                      ('innodb_redo_log_capacity','innodb_buffer_pool_chunk_size','log_bin','version')"""))
    for variable in ('innodb_redo_log_capacity','innodb_buffer_pool_chunk_size'):
        if variable in options:
            stat[variable + "_mib"] = int(options[variable]) // (1024**2)
    stat["binlog"] = options.get("log_bin")
    stat["processors"] = fixture_plan()
    if stat["processors"]:
        assert stat["binlog"] == "ON" and int(api.scalar("SELECT @@sync_binlog")) == 1
        assert stat["flush_at_commit"] == 1
    stat["mysql_version"] = options.get("version")
    stat["jdbc_local_session"] = "&useLocalSessionState=true" in api.env["MALL_TEST_JDBC_URL"]
    # Do not use cached table statistics here. They can lag the fixture by a day.
    api.query("SET SESSION information_schema_stats_expiry = 0")
    stat["table_mib"] = round(int(api.scalar("""
            SELECT COALESCE(SUM(DATA_LENGTH+INDEX_LENGTH),0) FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA=DATABASE()
            """)) / (1024**2), 1)
    return stat


def verify_test_build():
    jar = ROOT / "target/mall-backend-1.0.0.jar"
    with zipfile.ZipFile(jar) as packed:
        names = set(packed.namelist())
        if (
            "BOOT-INF/classes/application-test.yml" not in names
            or any(name.endswith("/application-prod.yml") for name in names)
            or b'default: "test"' not in packed.read("BOOT-INF/classes/application.yml")
        ):
            raise RuntimeError("联调需要独立的测试包，请先运行 python verification/verify.py --only build")
        license_name = "META-INF/LICENSE-ruoyi-vue-pro.txt"
        if (
            license_name not in names
            or packed.read(license_name) != (ROOT / "src/main/resources" / license_name).read_bytes()
        ):
            raise RuntimeError("芋道开源许可缺失，请检查资源配置")
    return jar


class Mall:
    def __init__(self, port, connection, secret, base, env):
        self.port = port
        self.db = connection
        self.password = secret
        self.tokens = {}
        self.base = base
        self.env = env
        self.origin = f"http://127.0.0.1:{port}"
        self.assertions = []

    def query(self, sql, args=()):
        with self.db.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()

    def scalar(self, sql, args=()):
        return self.query(sql, args)[0][0]

    def raw(self, path, actor=None, body=None, method=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        headers = {"Content-Type": "application/json", **(headers or {})}
        if actor:
            headers["Authorization"] = "Bearer " + self.tokens[actor]
        try:
            conn.request(
                method or ("GET" if body is None else "POST"),
                "/mall-api" + path,
                None if body is None else json.dumps(body).encode(),
                headers,
            )
            res = conn.getresponse()
            payload = res.read()
            return res.status, json.loads(payload), dict(res.getheaders())
        finally:
            conn.close()

    def call(self, path, actor=None, body=None, method=None, expected=200, code=None, headers=None):
        status, data, _ = self.raw(path, actor, body, method, headers)
        assert status == expected, (path.split("?")[0], actor, expected, status, data.get("error"))
        if code:
            assert data["error"]["code"] == code, (code, data.get("error"))
        return data.get("data")

    def login(self, name):
        data = self.call("/auth/login", body={"username": name, "password": self.password, "client": "bearer"})
        self.tokens[name] = data["token"]
        return data["user"]

    def account(self, name, role="user", city=None, label=None):
        area = city or self.city
        self.query(
            """INSERT INTO users(id,username,password_hash,name,role,city_id,created_at,referral_code)
                      SELECT %s,%s,password_hash,%s,%s,%s,UNIX_TIMESTAMP(),%s FROM users WHERE username_fold='demo_user'""",
            (name, name, label or name, role, area, secrets.token_hex(8)),
        )
        # Fixture-only session, one per independent VU/role. Production authentication is unchanged.
        token = secrets.token_urlsafe(32)
        self.query(
            """INSERT INTO sessions(token_hash,user_id,csrf_token,expires_at,created_at)
                      VALUES(%s,%s,%s,UNIX_TIMESTAMP()+7200,UNIX_TIMESTAMP())""",
            (hashlib.sha256(token.encode()).hexdigest(), name, secrets.token_hex(12)),
        )
        self.tokens[name] = token
        if role == "user":
            self.query(
                """INSERT INTO addresses(id,user_id,name,phone,city_id,community_id,detail,latitude,longitude,coord_system)
                         SELECT %s,%s,name,phone,city_id,community_id,detail,latitude,longitude,'gcj02' FROM addresses WHERE id=%s""",
                ("addr_" + name, name, self.address),
            )

    def fixtures(self):
        self.city = self.scalar("SELECT id FROM cities LIMIT 1")
        self.store = self.scalar("SELECT id FROM stores LIMIT 1")
        self.water = self.scalar("SELECT id FROM products WHERE kind='water' LIMIT 1")
        self.goods, self.other = [
            x[0] for x in self.query("SELECT id FROM products WHERE kind='goods' ORDER BY price_cents")
        ]
        self.address = self.scalar("SELECT id FROM addresses LIMIT 1")
        self.query(
            "UPDATE addresses SET coord_system='gcj02',name='林女士', detail='示范路 12 号 · 2 栋前台' WHERE id=%s",
            (self.address,),
        )
        self.query("UPDATE communities SET name='澧水花园'")
        self.query("UPDATE stores SET name='永定社区服务站'")
        for username, display in (
            ("demo_user", "林悦"),
            ("demo_store", "永定社区服务站"),
            ("demo_rider", "唐师傅"),
            ("demo_merchant", "湘西山货铺"),
            ("demo_referrer", "张琳"),
            ("demo_admin", "平台管理员"),
        ):
            self.query("UPDATE users SET name=%s WHERE username=%s", (display, username))
        self.query("UPDATE merchants SET name=IF(name LIKE '%%1','湘西山货铺','武陵山蜂场')")
        # Populate the disposable fixture with the same pictures bundled in the mobile client.
        images = ROOT.parent / "liyun-miniapp/static/liyun"
        for sku, title, filename in [
            (self.water, "森林山泉 · 15L 桶装水", "water-refill-display.jpg"),
            (self.goods, "张家界莓茶 · 春芽", "tea-product.jpg"),
            (self.other, "武陵山百花蜜 · 500g", "honey-bottle-display.jpg"),
        ]:
            self.query("UPDATE products SET name=%s,description='本机模拟商品' WHERE id=%s", (title, sku))
            src = images / filename
            if not src.is_file():
                continue
            key = self.scalar("SELECT JSON_UNQUOTE(JSON_EXTRACT(images,'$[0]')) FROM products WHERE id=%s", (sku,))
            target = Path(self.scalar("SELECT path FROM media WHERE id=%s", (key,))).resolve()
            if not target.is_relative_to((self.base / "media").resolve()) or target.name != key:
                raise RuntimeError("Fixture media path left the isolated directory")
            shutil.copyfile(src, target)
            self.query("UPDATE media SET mime='image/jpeg',size_bytes=%s WHERE id=%s", (src.stat().st_size, key))
        self.query("INSERT INTO cities (id,name,active) VALUES ('other_city','其他城市',1)")
        for name in ("demo_admin", "demo_store", "demo_user", "demo_rider", "demo_merchant"):
            self.login(name)
        for name, role, department, display in [
            ("employee", "employee", "运营部", "陈悦"),
            ("manager", "manager", "运营部", "周宁"),
            ("city_lead", "city_lead", "运营部", "高晴"),
            ("observer", "observer", "运营部", "秦阳"),
            ("backupmgr", "manager", "运营部", "李文"),
            ("othermgr", "manager", "仓储部", "王倩"),
            ("finance", "finance", "财务部", "程敏"),
            ("hr_staff", "hr", "人事部", "吴林"),
            ("buyer", "buyer", "采购部", "唐湘"),
            ("legal", "legal", "法务部", "罗黎"),
            ("risk", "risk", "法务部", "李欣"),
            ("budget", "budget", "财务部", "何宁"),
            ("dispatcher", "dispatcher", "配送部", "朱调度"),
            ("warehouse", "warehouse", "仓储部", "杨建"),
        ]:
            self.account(name, label=display)
            self.call("/work/staff/" + name, "demo_admin", {"duties": [role], "department": department}, "PUT")
        self.account("rider2", "rider", label="彭师傅")
        self.account("rider3", "rider", city="other_city")
        self.account("outside", city="other_city")
        self.call("/work/staff/outside", "demo_admin", {"duties": ["manager"], "department": "运营部"}, "PUT")

    def passed(self, description):
        self.assertions.append(description)
        print("PASS", description, flush=True)


def initialize_previous_schema(config, base):
    """Install only the project's pre-work schema in this empty disposable instance."""
    assert config["host"] == "127.0.0.1" and config["database"] == "mall_test"
    with pymysql.connect(**config, client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS) as db, db.cursor() as cur:
        cur.execute("SELECT @@datadir")
        assert Path(cur.fetchone()[0]).resolve() == (base / "data").resolve()
        cur.execute((ROOT / "db/001-schema.sql").read_text(encoding="utf8"))
        while cur.nextset():
            pass
        cur.execute("INSERT INTO settings(`key`,value) VALUES('verification_prior_setting','123')")
        cur.execute("SHOW TABLES LIKE 'work_staff'")
        assert not cur.fetchall()


@contextmanager
def application(static_dir=None, client_port=None, upgrade=False, *, flow=False, metrics_port=None,
                search_port=None, broker_port=None, broker_password=None, redis_port=None,
                redis_password=None, mock_sharing=False, schedule=False, capacity=False, pool_limit=None):
    if (redis_port is None) != (redis_password is None) or redis_password == "":
        raise ValueError("A temporary Redis fixture needs both its port and a non-empty password")
    if broker_password is not None and (broker_port is None or not broker_password):
        raise ValueError("A temporary RabbitMQ fixture needs its port and a non-empty password")
    if pool_limit is not None and (type(pool_limit) is not int or pool_limit not in (8,16,24,32) or not capacity):
        raise ValueError("Explicit test pool sizes require the capacity profile")
    plan = fixture_plan()
    capacity = capacity or bool(plan)
    source_jar = verify_test_build()
    with server() as (base, config, env):
        port = free_port()
        jar = base / "mall.jar"
        shutil.copy2(source_jar, jar)
        origins = [f"http://127.0.0.1:{port}"]
        if client_port is not None:
            origins.append(f"http://127.0.0.1:{int(client_port)}")
        # Override Spring bindings independently of any environment placeholders in the JAR.
        env.update(
            MALL_ALLOWED_ORIGINS=",".join(origins),
            MALL_PORT=str(port),
            MALL_PUBLIC_BASE_URL=origins[-1],
            MALL_QRCODE_MODE="link",
            SPRING_PROFILES_ACTIVE="test",
            MALL_JDBC_URL=env["MALL_TEST_JDBC_URL"],
            SPRING_DATASOURCE_URL=env["MALL_TEST_JDBC_URL"],
            SPRING_DATASOURCE_USERNAME=config["user"],
            SPRING_DATASOURCE_PASSWORD=config["password"],
            SPRING_DATA_REDIS_HOST="127.0.0.1",
            SPRING_DATA_REDIS_PORT=str(free_port()),
            SPRING_DATA_REDIS_PASSWORD=secrets.token_hex(16),
        )
        env["LIYUN_FLOW_ENABLED"]="true" if flow or os.getenv("LIYUN_VERIFY_FLOW") == "1" else "false"
        env["LIYUN_MAINTENANCE_ENABLED"]="true" if schedule else "false"
        if capacity:
            env.update(SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE=str(pool_limit or 16), SERVER_TOMCAT_THREADS_MAX="80")
        if metrics_port is not None:
            env.update(LIYUN_METRICS_PORT=str(int(metrics_port)), MANAGEMENT_SERVER_ADDRESS="127.0.0.1")
        if search_port is not None:
            env.update(LIYUN_SEARCH_ENABLED="true", LIYUN_ES_URL=f"http://127.0.0.1:{int(search_port)}",
                       LIYUN_SEARCH_PASSWORD=secrets.token_hex(16), LIYUN_SEARCH_REFRESHMS="450")
        if redis_port is not None:
            env.update(MALL_REDIS_SETTINGS_CACHE="true", SPRING_DATA_REDIS_PORT=str(int(redis_port)),
                       SPRING_DATA_REDIS_PASSWORD=redis_password)
        if broker_port is not None:
            if mock_sharing:
                env["MALL_PROFITSHARING_PROVIDER"] = "mock"
            env.update(LIYUN_MQ_ENABLED="true", SPRING_RABBITMQ_HOST="127.0.0.1",
                       SPRING_RABBITMQ_PORT=str(int(broker_port)), SPRING_RABBITMQ_USERNAME="sandbox",
                       SPRING_RABBITMQ_PASSWORD=broker_password or secrets.token_hex(16))
        cmd = ["java", "-Dfile.encoding=UTF-8", "-Xmx512m", "-jar", str(jar)]
        if capacity:
            cores = len(plan["java"]) if plan else 2
            cmd[1:1] = [f"-XX:ActiveProcessorCount={cores}", "-Xms192m"]
            cmd[cmd.index("-Xmx512m")] = "-Xmx704m"
        log = base / "java.log"
        with log.open("wb") as out:
            try:
                if upgrade:
                    initialize_previous_schema(config, base)
                # Only migration and seeding use the short-lived JVM configuration.
                cli = [cmd[0], "-XX:TieredStopAtLevel=1", *cmd[1:]]
                for operation in ("seed",) if upgrade else ("init-db", "seed"):
                    subprocess.run(
                        [*cli, operation], cwd=base, stdout=out, stderr=out, env=env, timeout=240, check=True
                    )
                if capacity:
                    # Use the packaged SQL rather than any workspace copy. Older releases are still testable.
                    with zipfile.ZipFile(jar) as packed:
                        key = "BOOT-INF/classes/mall-db/004-catalog.sql"
                        if key in packed.namelist():
                            assert config["host"] == "127.0.0.1" and config["database"] == "mall_test"
                            with pymysql.connect(**config) as db, db.cursor() as cur:
                                cur.execute("SELECT @@datadir")
                                assert Path(cur.fetchone()[0]).resolve() == (base / "data").resolve()
                                cur.execute(packed.read(key).decode("utf8"))
                args = [*cmd, "--server.address=127.0.0.1"]
                if static_dir:
                    args.append(
                        "--spring.web.resources.static-locations=" + Path(static_dir).resolve().as_uri() + "/"
                    )
                with pymysql.connect(**config) as db:
                    api = Mall(port, db, env["MALL_SEED_PASSWORD"], base, env)
                    proc = subprocess.Popen(args, cwd=base, stdout=out, stderr=out, env=env)
                    try:
                        apply_plan(proc, "java")
                        startup_deadline = time.monotonic() + 240
                        while time.monotonic() < startup_deadline:
                            if proc.poll() is not None:
                                raise RuntimeError("Local Java server exited")
                            try:
                                if api.raw("/health")[0] == 200:
                                    break
                            except (OSError, http.client.BadStatusLine):
                                pass
                            time.sleep(0.25)
                        else:
                            raise RuntimeError("Local Java server startup timed out")
                        print(f"Local Java test profile ready, loopback port {port}", flush=True)
                        api.fixtures()
                        if upgrade:
                            assert (
                                api.scalar("SELECT value FROM settings WHERE `key`='verification_prior_setting'")
                                == "123"
                            )
                            assert (
                                api.scalar("""SELECT COUNT(*) FROM information_schema.tables
                               WHERE table_schema=DATABASE() AND table_name IN
                               ('work_staff','work_actions','work_budgets','work_applications','work_payment_drafts',
                                'delivery_proofs','work_attachments','work_files')""")
                                == 8
                            )
                            api.passed(
                                "Additive startup from the previous project schema preserves a pre-existing setting and creates all eight work tables"
                            )
                        before = lock_metrics(api)
                        yield api
                        after = lock_metrics(api)
                        locks = {k: after[k] - v for k, v in before.items() if not k.endswith("_max")}
                        locks["instance_max_ms"] = after["innodb_row_lock_time_max"]
                        print("InnoDB " + json.dumps(locks), flush=True)
                        assert locks["innodb_deadlocks"] == locks["innodb_timeouts"] == 0, locks
                    finally:
                        if proc.poll() is None:
                            proc.terminate()
                            proc.wait(20)
            except BaseException:
                print(
                    "\n".join(
                        line
                        for line in log.read_text(encoding="utf8", errors="replace").splitlines()
                        if "ERROR" in line or "Caused by:" in line or "Exception:" in line
                    )[-1800:]
                    .replace(env["MALL_MYSQL_PASSWORD"], "***")
                    .replace(env["MALL_SEED_PASSWORD"], "***")
                )
                raise


if __name__ == "__main__":
    with application() as api:
        assert api.call("/work/me", "employee")["duties"] == ["employee"]
        assert api.call("/work/applications", "manager") == []
        api.passed("Database, seed, session, duty grants and approval queue")
