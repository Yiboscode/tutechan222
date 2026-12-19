"""Fresh loopback-only MySQL, no defaults file and no access to a user database."""

import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_env():
    return {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("MALL_", "LIYUN_", "SPRING_", "NACOS_", "MYSQL_", "WECHAT_", "WECHATPAY_", "ALIPAY_", "KUAIDI100_", "REDIS_", "K6_"))
    }


def resource_plan(mode, available):
    """Bound only the two children of this test. This is not a Docker quota."""
    if mode == "free":
        return {}
    sizes = {"compact": (1, 2), "expanded": (2, 4), "balanced": (4, 4)}
    if mode not in sizes or sum(sizes[mode]) > len(set(available)):
        raise ValueError("Invalid test mode or too few local CPUs")
    db, app = sizes[mode]
    # Prefer non-adjacent logical processors where enough are available.
    ids = sorted(set(available))
    if len(ids) >= 2 * (db + app):
        ids = ids[::2]
    return {"mysql": ids[:db], "java": ids[db:db+app]}


def fixture_plan():
    mode = os.environ.get("LIYUN_VERIFY_HOST_MODEL", "free")
    if mode == "free":
        return {}
    import psutil
    return resource_plan(mode, psutil.Process().cpu_affinity())


def apply_plan(proc, key):
    plan = fixture_plan()
    if not plan:
        return
    import psutil
    # No existing database, unrelated service or parent process is modified.
    child = psutil.Process(proc.pid)
    if proc.poll() is not None or child.ppid() != os.getpid():
        raise RuntimeError("Test fixture exited")
    child.cpu_affinity(plan[key])
    if set(child.cpu_affinity()) != set(plan[key]):
        raise RuntimeError("Processor assignment failed")
    print(f"Disposable {key} uses logical processors {plan[key]}", flush=True)


def database_options(environ):
    """Options for a new temporary database only. No connection or file path input."""
    args = []
    buffer = environ.get("LIYUN_VERIFY_BUFFER_MIB", "")
    if buffer:
        if buffer not in {"128", "192", "256", "384", "512"}:
            raise ValueError("Unsupported test InnoDB buffer size")
        args.extend([f"--innodb-buffer-pool-size={buffer}M", "--max-connections=50"])
    redo = environ.get("LIYUN_VERIFY_REDO_MIB", "")
    if redo:
        if redo not in {"100", "256", "512", "1024"}:
            raise ValueError("Unsupported test redo log capacity")
        args.append(f"--innodb-redo-log-capacity={redo}M")
    session = environ.get("LIYUN_VERIFY_LOCAL_SESSION", "")
    if session not in ("", "0", "1"):
        raise ValueError("Unsupported local session mode")
    return args, "&useLocalSessionState=true" if session == "1" else ""


@contextmanager
def isolated_directory():
    """Keep retrying a released redo file briefly. Never ignore a final cleanup error."""
    temp = tempfile.TemporaryDirectory(prefix="liyun-isolated-")
    try:
        yield temp.name
    finally:
        for attempt in range(7):
            try:
                temp.cleanup()
                break
            except OSError as exc:
                # A sharing violation or directory-not-empty can persist briefly on Windows.
                if getattr(exc, "winerror", None) not in (32, 145) or attempt == 6:
                    raise
                time.sleep(0.125 * (2 ** attempt))


@contextmanager
def server():
    exe = (
        os.environ.get("TEST_MYSQLD")
        or shutil.which("mysqld")
        or r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe"
    )
    port = free_port()
    with isolated_directory() as run:
        base = Path(run)
        data = base / "data"
        args = [
            exe,
            "--no-defaults",
            f"--datadir={data}",
            "--bind-address=127.0.0.1",
            f"--port={port}",
            "--mysqlx=OFF",
            "--skip-log-bin",
            "--console",
            f"--log-error={base / 'mysql.log'}",
            f"--pid-file={base / 'mysqld.pid'}",
        ]
        # Explicit comparison profiles for this fresh local database only. Leave
        # durability flags at MySQL defaults and retain performance instrumentation.
        profile, jdbc_options = database_options(os.environ)
        args.extend(profile)
        if os.name != "nt":
            args.append(f"--socket={base / 'mysql.sock'}")
        env = test_env()
        secret = secrets.token_hex(24)
        # Set a random credential during initialization, before TCP is enabled.
        init = base / "create.sql"
        init.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{secret}';\n", encoding="utf-8")
        cfg = {
            "host": "127.0.0.1",
            "port": port,
            "user": "root",
            "password": secret,
            "charset": "utf8mb4",
            "autocommit": True,
            "connect_timeout": 2,
        }
        with (base / "console.txt").open("wb") as log:

            def diagnostics():
                return "\n".join(
                    f.read_text(errors="replace")[-1400:]
                    for f in (base / "mysql.log", base / "console.txt")
                    if f.exists()
                ).replace(secret, "[redacted]")

            init_result = subprocess.run(
                [*args, "--initialize-insecure", f"--init-file={init}"],
                stdout=log,
                stderr=log,
                env=env,
                timeout=90,
                check=False,
            )
            if init_result.returncode:
                raise RuntimeError(diagnostics())
            init.unlink()
            if fixture_plan():
                args.remove("--skip-log-bin")
                args.extend([f"--log-bin={data / 'fixture-bin'}", "--sync-binlog=1"])
            proc = subprocess.Popen(args, stdout=log, stderr=log, env=env)
            try:
                apply_plan(proc, "mysql")
                for _ in range(160):
                    if proc.poll() is not None:
                        raise RuntimeError(diagnostics())
                    try:
                        with pymysql.connect(**cfg) as conn, conn.cursor() as cur:
                            cur.execute("SELECT @@datadir")
                            assert Path(cur.fetchone()[0]).resolve() == data.resolve()
                            cur.execute("CREATE DATABASE mall_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin")
                        break
                    except pymysql.err.OperationalError as error:
                        if error.args[0] not in (2002, 2003, 2013):
                            raise
                        time.sleep(0.25)
                else:
                    raise RuntimeError(diagnostics())
                cfg["database"] = "mall_test"
                cnf = base / "test.cnf"
                cnf.write_text(f"[client]\nhost=127.0.0.1\nport={port}\nuser=root\npassword={secret}\n")
                env.update(
                    MALL_MYSQL_MIGRATION_TEST_CNF=str(cnf),
                    MALL_MYSQL_HOST="127.0.0.1",
                    MALL_MYSQL_PORT=str(port),
                    MALL_MYSQL_USER="root",
                    MALL_MYSQL_PASSWORD=secret,
                    MALL_MYSQL_DATABASE=cfg["database"],
                    MALL_ENV="development",
                    MALL_TEST_JDBC_URL=f"jdbc:mysql://127.0.0.1:{port}/mall_test?connectionTimeZone=UTC&tinyInt1isBit=false&sslMode=DISABLED&allowPublicKeyRetrieval=true{jdbc_options}",
                    MALL_REDIS_SETTINGS_CACHE="false",
                    MALL_MEDIA_ROOT=str(base / "media"),
                    MALL_LOGISTICS_PROVIDER="mock",
                    MALL_PROFITSHARING_PROVIDER="disabled",
                    MALL_DB=str(base / "reference.sqlite3"),
                    MALL_DB_ENGINE="sqlite",
                    MALL_SEED_PASSWORD=secrets.token_hex(16),
                    PYTHONUTF8="1",
                )
                print(f"Temporary MySQL ready on loopback port {port}", flush=True)
                yield base, cfg, env
            finally:
                if proc.poll() is None:
                    try:
                        with pymysql.connect(**cfg) as conn, conn.cursor() as cur:
                            cur.execute("SHUTDOWN")
                        proc.wait(20)
                    except (pymysql.MySQLError, subprocess.TimeoutExpired):
                        proc.terminate()
                        proc.wait(10)


if __name__ == "__main__":
    with server():
        print("Isolation check passed")
