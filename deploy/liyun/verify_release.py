"""Check the exact distributed JAR in either verified 1215 release with a disposable database."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from ui_delta import entries, BASE

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "jianyun_server-master"
PINS = {
    "99ca57343826b215d98aeed146b62a2342fb0331298f7670cdb7747f2f924b33": "r4",
    "d8a8ca960e44cc4ebad1d4c991854dd8400f18cfffaabfeae6a700498cc57846": "r5",
}
GROUPS = {
    "business": ("business", "k6-summary.json"),
    "burst": ("burst", "burst-results.json"),
    "teams": ("teams", "k6-teams.json"),
    "office": ("office", "k6-office.json"),
    "platform": ("flow-rules", "preview-stack"),
}


def stage(release, root):
    archive_bytes = release.read_bytes()
    archive_digest = sha256(archive_bytes).hexdigest()
    if archive_digest not in PINS:
        raise ValueError("Use a verified 1215-r4 or 1215-r5 archive. No code has been started.")
    java = root / "jianyun_server-master"
    target = java / "target"
    target.mkdir(parents=True)
    verification = java / "verification"
    verification.mkdir()
    for script in ("verify.py", "application.py", "localdb.py", "business.py", "materials.py",
                   "flow_rules.py", "preview_stack.py", "burst.py", "load.py", "load.js",
                   "role_load.py", "role_load.js", "office_load.py", "office_load.js"):
        shutil.copyfile(BACKEND / "verification" / script, verification / script)
    license_path = Path("src/main/resources/META-INF/LICENSE-ruoyi-vue-pro.txt")
    (java / license_path).parent.mkdir(parents=True)
    shutil.copyfile(BACKEND / license_path, java / license_path)
    (java / "db").mkdir()
    static = root / "liyun-miniapp/static"
    (static / "liyun").mkdir(parents=True)
    shutil.copyfile(ROOT / "liyun-miniapp/static/cart-empty.png", static / "cart-empty.png")
    with ZipFile(BytesIO(archive_bytes)) as archive:
        table = entries(archive)
        content = archive.read(BASE + "service.jar")
        with ZipFile(BytesIO(content)) as service:
            names = set(service.namelist())
            assert "BOOT-INF/classes/application-test.yml" in names
            assert not any(name.endswith("/application-prod.yml") for name in names)
            schema = service.read("BOOT-INF/classes/mall-db/001-schema.sql")
            (java / "db/001-schema.sql").write_bytes(schema)
        (target / "mall-backend-1.0.0.jar").write_bytes(content)
        for filename in ("tea-product.jpg", "water-refill-display.jpg", "honey-bottle-display.jpg"):
            (static / "liyun" / filename).write_bytes(archive.read(BASE + "pictures/" + filename))
    print("PASS", PINS[archive_digest], len(table), "checksums, release JAR and three fixture images", flush=True)
    return java, table[BASE + "service.jar"], archive_digest


def run(release, record, groups, flow_enabled=True):
    if not __debug__:
        raise RuntimeError("Do not disable test assertions")
    if record.exists():
        raise FileExistsError("Select a new report directory to keep previous results")
    if len(set(groups)) != len(groups):
        raise ValueError("Duplicate test group")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith((
        "MALL_", "LIYUN_", "SPRING_", "NACOS_", "MYSQL_", "WECHAT_", "ALIPAY_", "REDIS_", "K6_", "PYTHONPATH",
        "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "PYTHONOPTIMIZE"))}
    env.update(PYTHONUTF8="1", LIYUN_VERIFY_FLOW="1" if flow_enabled else "0")
    with TemporaryDirectory(prefix="liyun-release-") as tmp:
        java, jar_digest, archive_digest = stage(release, Path(tmp))
        record.mkdir(parents=True)
        info = dict(archive=release.name, sha256=archive_digest, service_sha256=jar_digest,
                    started=datetime.now(UTC).isoformat(timespec="seconds"), selected=groups, flow_in_business_tests=flow_enabled, passed=[])
        def save():
            (record / "run.json").write_text(json.dumps(info, indent=2), encoding="utf8")
        save()
        for group in groups:
            subprocess.run([sys.executable, "-u", "verification/verify.py", "--only", group],
                           cwd=java, env=env, check=True, timeout=1200)
            for item in GROUPS[group]:
                report = java / "target" / item if item.endswith(".json") else (
                    java / "target/verification-results" / (item + ".json"))
                data = json.loads(report.read_text("utf8"))
                if not item.endswith(".json"):
                    assert data["ok"] and data["name"] == item
                shutil.copyfile(report, record / report.name)
            info["passed"].append(group)
            info["updated"] = datetime.now(UTC).isoformat(timespec="seconds")
            save()
    print("PASS Exact release archive", ", ".join(groups), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("--record", required=True, type=Path)
    cli.add_argument("--groups", nargs="+", choices=GROUPS, default=list(GROUPS))
    cli.add_argument("--without-flow", action="store_true", help="Run the optional non-engine business path. The dedicated platform group always validates Flowable.")
    args = cli.parse_args()
    run(args.release.resolve(), args.record.resolve(), args.groups, not args.without_flow)
