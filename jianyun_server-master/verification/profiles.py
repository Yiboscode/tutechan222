"""Build and exercise a production-profile JAR with exclusively local replacement connection settings."""

import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from application import ROOT, Mall, application, verify_test_build
from business import goods
from localdb import free_port, test_env


def build_profile(folder):
    # The original production configuration is never copied to this temporary project.
    source = ROOT / "src/main/resources"
    assert re.search(
        r"^\s*sandbox-enabled:\s*false\s*$",
        (source / "application-prod.yml").read_text(encoding="utf8"),
        re.MULTILINE,
    )
    shutil.copyfile(ROOT / "pom.xml", folder / "pom.xml")
    (folder / "docs").mkdir()
    contract = Path("docs/接口迁移清单.md")
    shutil.copyfile(ROOT / contract, folder / contract)
    for name in ["db", "src/main/java", "src/test/java"]:
        shutil.copytree(ROOT / name, folder / name)
    dest = folder / "src/main/resources"
    dest.mkdir(parents=True)
    for group in ["META-INF", "mall-dashboard", "mall-db", "mapper", "paper-tickets"]:
        shutil.copytree(source / group, dest / group)
    for name in ["application.yml", "application-test.yml"]:
        shutil.copyfile(source / name, dest / name)
    # Credentials and address are injected only after the ephemeral instance has been verified.
    profile = "mall:\n  sandbox-enabled: false\n"
    (dest / "application-prod.yml").write_bytes(profile.encode())
    command = shutil.which("mvn")
    if not command:
        raise RuntimeError("Maven is required")
    proc = subprocess.run(
        [command, "-B", "-Pprod", "package"],
        cwd=folder,
        check=False,
        env=test_env(),
        timeout=240,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    log = proc.stdout.decode("utf8", errors="replace")
    if proc.returncode:
        raise RuntimeError("Isolated prod build failed\n" + log[-1500:])
    tests = re.findall(r"Tests run: (\d+), Failures: 0, Errors: 0, Skipped: 0\s*$", log, re.MULTILINE)
    assert "BUILD SUCCESS" in log and tests and int(tests[-1]) > 0
    assert "cn.jianyun.mall.ApiRoutesTest" in log
    jar = folder / "target/mall-backend-1.0.0.jar"
    with zipfile.ZipFile(jar) as packed:
        names = packed.namelist()
        assert packed.read("BOOT-INF/classes/application-prod.yml") == profile.encode()
        assert b'default: "prod"' in packed.read("BOOT-INF/classes/application.yml")
        assert not any(n.endswith("/application-test.yml") for n in names)
        assert "META-INF/LICENSE-ruoyi-vue-pro.txt" in names
    print(
        "PASS Independent Maven prod profile with local replacement settings, separate resources and",
        tests[-1],
        "repeated tests",
        flush=True,
    )
    return jar


def check_production_profile(jar, api):
    assert Path(api.scalar("SELECT @@datadir")).resolve() == (api.base / "data").resolve()
    assert api.env["SPRING_DATASOURCE_URL"].startswith("jdbc:mysql://127.0.0.1:")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    env = {**api.env, "MALL_PORT": str(port), "MALL_ALLOWED_ORIGINS": origin, "MALL_PUBLIC_BASE_URL": origin}
    # Rely on the filtered JAR default and make sure no sandbox flag leaks in.
    for key in ["SPRING_PROFILES_ACTIVE", "MALL_SEED_PASSWORD", "MALL_SANDBOX_ENABLED"]:
        env.pop(key, None)
    local = Mall(port, api.db, api.password, api.base, env)
    with (api.base / "release.log").open("wb") as output:
        proc = subprocess.Popen(
            ["java", "-Xmx384m", "-Dfile.encoding=UTF-8", "-jar", str(jar), "--server.address=127.0.0.1"],
            cwd=api.base,
            stdout=output,
            stderr=output,
            env=env,
        )
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError("Isolated profile failed to start")
                try:
                    if local.raw("/health")[0] == 200:
                        break
                except OSError:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Local profile startup timed out")
            status, data, headers = local.raw(
                "/auth/login", body={"username": "employee", "password": local.password}
            )
            assert status == 200 and "token" not in data["data"]
            assert all(s in headers["Set-Cookie"] for s in ("HttpOnly", "Secure", "SameSite=Lax", "Path=/mall-api"))
            local.login("demo_user")
            order = local.call("/orders", "demo_user", goods(api, "local-profile-checkout"))["orders"][0]["id"]
            local.call("/orders/" + order + "/sandbox-pay", "demo_user", {}, expected=403, code="SANDBOX_DISABLED")
            assert local.scalar("SELECT status FROM orders WHERE id=%s", (order,)) == "pending_payment"
            local.call("/orders/" + order + "/cancel", "demo_user", {})
            assert local.scalar("SELECT status FROM orders WHERE id=%s", (order,)) == "cancelled"
            print(
                "PASS Secure HttpOnly cookie, disabled sandbox payments, pending order untouched and cancellation successful",
                flush=True,
            )
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(20)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    verify_test_build()
    with tempfile.TemporaryDirectory(prefix="liyun-release-") as root:
        release = build_profile(Path(root))
        with application() as isolated:
            check_production_profile(release, isolated)
