"""Check the exact distributed JAR in an approved preview release with a disposable database."""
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
    "035eb409ec6a420affaffdc671d90c05bb68b1fa29c23d118516f81c84e4b526": "1220-r8",
    "b807d61cc8c3af4db03a8ff91f545244ee54e2a57b6ae4c493740abf62d3a3af": "1219-r7",
    "54819be74723fdc233617fac2a279601998e6bc35402a970e6126212d05df548": "1219-r5",
    "03fde091036fbf319646e4798d9560ded180c73fc693860579b12fd740216c19": "1219-r4",
    "461b23f33ddcf6e2faff496374d5ace0de1f3f98a5fb23606b22a4af1d209543": "1219-r3",
    "e6c043e60efeb409a8b4feb54b0f24610f8855c63d966b364172682c6434feeb": "1219-r2",
    "87830bce85904579d1b99ab6ccb92ff83445e8ca1a74983c7eb385bd9338d7ed": "1219-r1",
    "99ca57343826b215d98aeed146b62a2342fb0331298f7670cdb7747f2f924b33": "r4",
    "d8a8ca960e44cc4ebad1d4c991854dd8400f18cfffaabfeae6a700498cc57846": "r5",
}
GROUPS = {
    "capacity": ("capacity", "capacity.json"),
    "regional": ("regional", "regional-catalog.json"),
    "cities": ("cities", "city-journeys.json"),
    "combined": ("combined", "city-journeys.json", "k6-office.json"),
    "limits": ("limits", "capacity-limits.json"),
    "contention": ("contention",),
    "spikes": ("spikes", "capacity-spikes.json"),
    "business": ("business", "k6-summary.json"),
    "burst": ("burst", "burst-results.json"),
    "teams": ("teams", "k6-teams.json"),
    "office": ("office", "k6-office.json"),
    "budget": ("budget",),
    "inbox": ("inbox", "office-history.json"),
    "office96": ("office96", "k6-office-96.json"),
    "office192": ("office192", "k6-office-192.json"),
    "platform": ("flow-rules", "preview-stack"),
}


def measured_budgets(group, data):
    """Collect the measured levels. A load ramp deliberately stops on a slow level."""
    if group in ("capacity", "cities"):
        branches = {None: data}
    elif group in ("limits", "spikes", "regional"):
        keys = {"limits": ("dense", "campaign"), "spikes": ("read", "campaign"),
                "regional": ("samples",)}[group]
        if not isinstance(data, dict):
            raise ValueError("Missing measurement series")
        branches = {k: data.get(k) for k in keys}
    else:
        return None
    result = {"measured": 0, "missed": []}
    for series, rows in branches.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError("Missing measurement rows")
        for row in rows:
            if not isinstance(row, dict) or type(row.get("within_budget")) is not bool:
                raise ValueError("Invalid latency result")
            result["measured"] += 1
            if not row["within_budget"]:
                miss = {"series": series} if series else {}
                for name in ("group", "users", "batch", "pace_seconds"):
                    if name in row:
                        miss[name] = row[name]
                result["missed"].append(miss)
    return result


def finish_run(groups, budgets, strict):
    misses = {name: report["missed"] for name, report in budgets.items() if report["missed"]}
    if misses:
        print("MISSED latency or pacing budgets:", json.dumps(misses), flush=True)
        print("Functional checks completed. Review the measured levels in run.json.", flush=True)
        if strict:
            raise SystemExit(1)
        return
    print("PASS Exact release archive", ", ".join(groups), flush=True)


def stage(release, root):
    archive_bytes = release.read_bytes()
    archive_digest = sha256(archive_bytes).hexdigest()
    if archive_digest not in PINS:
        raise ValueError("Use an approved preview archive. No code has been started.")
    java = root / "jianyun_server-master"
    target = java / "target"
    target.mkdir(parents=True)
    verification = java / "verification"
    verification.mkdir()
    for script in ("verify.py", "capacity.py", "regional_catalog.py", "city_load.py", "contention.py", "application.py", "localdb.py", "business.py", "materials.py",
                   "flow_rules.py", "preview_stack.py", "burst.py", "load.py", "load.js",
                   "role_load.py", "role_load.js", "office_load.py", "office_load.js",
                   "office_budget.py", "office_history.py", "office_metrics.py", "combined_load.py"):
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


def run(release, record, groups, flow_enabled=True, buffer_mib=None, redo_mib=None, local_session=False, host_model="free", pool_size=None, require_budget=False):
    if not __debug__:
        raise RuntimeError("Do not disable test assertions")
    if record.exists():
        raise FileExistsError("Select a new report directory to keep previous results")
    if len(set(groups)) != len(groups):
        raise ValueError("Duplicate test group")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith((
        "MALL_", "LIYUN_", "SPRING_", "NACOS_", "MYSQL_", "WECHAT_", "WECHATPAY_", "ALIPAY_", "KUAIDI100_", "REDIS_", "K6_", "PYTHONPATH",
        "JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "PYTHONOPTIMIZE"))}
    env.update(PYTHONUTF8="1", LIYUN_VERIFY_FLOW="1" if flow_enabled else "0")
    if pool_size is not None:
        if type(pool_size) is not int or pool_size not in (8, 16, 24, 32) or not set(groups) <= {"office", "office96", "office192"}:
            raise ValueError("Select an allowed local pool size and office groups only")
        env["LIYUN_VERIFY_POOL_SIZE"] = str(pool_size)
    if host_model != "free":
        env["LIYUN_VERIFY_HOST_MODEL"] = host_model
    if buffer_mib is not None:
        env["LIYUN_VERIFY_BUFFER_MIB"] = str(buffer_mib)
    if redo_mib is not None:
        env["LIYUN_VERIFY_REDO_MIB"] = str(redo_mib)
    if local_session:
        env["LIYUN_VERIFY_LOCAL_SESSION"] = "1"
    with TemporaryDirectory(prefix="liyun-release-") as tmp:
        java, jar_digest, archive_digest = stage(release, Path(tmp))
        record.mkdir(parents=True)
        info = dict(archive=release.name, sha256=archive_digest, service_sha256=jar_digest,
                    started=datetime.now(UTC).isoformat(timespec="seconds"), selected=groups, flow_in_business_tests=flow_enabled,
                    buffer_mib=buffer_mib, redo_mib=redo_mib, jdbc_local_session=local_session, host_model=host_model, pool_size=pool_size, require_budget=require_budget, budgets={}, passed=[])
        def save():
            (record / "run.json").write_text(json.dumps(info, indent=2), encoding="utf8")
        save()
        for group in groups:
            output = record / group if len(groups) > 1 else record
            output.mkdir(exist_ok=True)
            try:
                subprocess.run([sys.executable, "-u", "verification/verify.py", "--only", group],
                               cwd=java, env=env, check=True, timeout=1200)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                info["failed"] = group
                save()
                # Preserve aggregate counters even when a latency assertion prevents a pass.
                for item in GROUPS[group]:
                    report = java / "target" / item
                    if item.endswith(".json") and report.is_file():
                        shutil.copyfile(report, output / ("failed-" + report.name))
                        try:
                            budget = measured_budgets("cities" if item == "city-journeys.json" else group,
                                                      json.loads(report.read_text("utf8")))
                        except ValueError:
                            continue
                        if budget:
                            info["budgets"][group] = budget
                            if budget["missed"]:
                                print("MISSED", group, budget["missed"], flush=True)
                save()
                raise
            for item in GROUPS[group]:
                report = java / "target" / item if item.endswith(".json") else (
                    java / "target/verification-results" / (item + ".json"))
                data = json.loads(report.read_text("utf8"))
                if not item.endswith(".json"):
                    assert data["ok"] and data["name"] == item
                else:
                    metric_group = ("cities" if item == "city-journeys.json" else group)
                    budget = measured_budgets(metric_group, data)
                    if budget is not None:
                        info["budgets"][group] = budget
                # Retire each result from the disposable target so another group cannot
                # publish it as its own if it fails before emitting a fresh report.
                shutil.move(str(report), str(output / report.name))
            info["passed"].append(group)
            info["updated"] = datetime.now(UTC).isoformat(timespec="seconds")
            save()
    finish_run(groups, info["budgets"], require_budget)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("--record", required=True, type=Path)
    cli.add_argument("--groups", nargs="+", choices=GROUPS, default=[k for k in GROUPS if k not in ("regional","limits","cities","combined","office96","office192")])
    cli.add_argument("--without-flow", action="store_true", help="Run the optional non-engine business path. The dedicated platform group always validates Flowable.")
    cli.add_argument("--db-buffer-mib", type=int, choices=[128,192,256,384,512],
                     help="InnoDB buffer for the new temporary database. No change to existing servers.")
    cli.add_argument("--db-redo-mib", type=int, choices=[100,256,512,1024],
                     help="Optional redo log capacity on disposable MySQL 8.0.30+ only.")
    cli.add_argument("--jdbc-local-session", action="store_true",
                     help="Compare Connector/J local session state on loopback only.")
    cli.add_argument("--host-model", choices=["free","compact","expanded","balanced"], default="free",
                     help="Local children only. compact: MySQL 1 CPU, Java 2 CPUs. expanded: 2+4, balanced: 4+4. All three use binlog and sync_binlog=1.")
    cli.add_argument("--pool-size", type=int, choices=[8,16,24,32],
                     help="Compare Hikari limits and record loopback timer deltas for office groups only.")
    cli.add_argument("--require-budget", action="store_true",
                     help="Exit nonzero for any missed latency or pacing target in measured capacity levels.")
    args = cli.parse_args()
    run(args.release.resolve(), args.record.resolve(), args.groups, not args.without_flow,
        args.db_buffer_mib, args.db_redo_mib, args.jdbc_local_session, args.host_model, args.pool_size, args.require_budget)
