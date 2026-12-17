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
        if not k.upper().startswith(("MALL_", "LIYUN_", "SPRING_", "NACOS_", "MYSQL_", "WECHAT_", "WECHATPAY_", "ALIPAY_", "REDIS_", "K6_"))
    }


@contextmanager
def server():
    exe = (
        os.environ.get("TEST_MYSQLD")
        or shutil.which("mysqld")
        or r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe"
    )
    port = free_port()
    with tempfile.TemporaryDirectory(prefix="liyun-isolated-") as run:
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
            proc = subprocess.Popen(args, stdout=log, stderr=log, env=env)
            try:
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
                    MALL_TEST_JDBC_URL=f"jdbc:mysql://127.0.0.1:{port}/mall_test?connectionTimeZone=UTC&tinyInt1isBit=false&sslMode=DISABLED&allowPublicKeyRetrieval=true",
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
