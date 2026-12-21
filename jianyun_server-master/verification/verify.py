"""One repeatable local check for the two clients and the Java + MySQL service."""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
JAVA = BASE.parent
HOME = JAVA.parent
MINI = HOME / "liyun-miniapp"
WEB = HOME / "liyun-admin-web"
DEST = JAVA / "target/verification-results"
python = sys.executable
ENV = {
    **os.environ,
    "PYTHONUTF8": "1",
    "NO_COLOR": "1",
    "SHOPRO_WORK_API": "",
    "MAVEN_OPTS": os.environ.get("MAVEN_OPTS", "") + " -Dfile.encoding=UTF-8",
}
for key in ("NODE_TEST_CONTEXT", "PYTHONOPTIMIZE", "FORCE_COLOR"):
    ENV.pop(key, None)


def inspect(name, log):
    passed = [line.strip() for line in log.splitlines() if line.startswith("PASS ")]
    if name.endswith("-tests"):
        values = {
            prop: int(re.search(r"\b" + prop + r"\s+(\d+)\s*$", log, re.MULTILINE)[1])
            for prop in ("tests", "pass", "fail", "skipped", "cancelled", "todo")
        }
        assert (
            values["tests"] > 0 and values["tests"] == values["pass"] and sum(values.values()) == 2 * values["pass"]
        ), values
        return values
    if name == "java":
        from application import verify_test_build
        from upstream import verify

        verify_test_build()
        verify()
        matches = re.findall(
            r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)\s*$", log, re.MULTILINE
        )
        assert matches and "BUILD SUCCESS" in log
        count, *unexpected = map(int, matches[-1])
        assert count and not any(unexpected)
        assert re.search(
            r"Tests run: 2, Failures: 0, Errors: 0, Skipped: 0,.*cn\.jianyun\.mall\.ApiRoutesTest", log
        ), "Spring route compatibility tests did not run"
        return {"pass": count, "legacy_routes": 156, "additional_routes": 30}
    if name in ("reference", "reference-mysql"):
        count = re.search(r"(\d+) passed", log)
        assert count and not re.search(r"\d+ (failed|skipped|xfailed|xpassed|errors?)", log)
        return {"pass": int(count[1])}
    if name in ("search", "online"):
        result = json.loads((JAVA / "target/search-online.json").read_text(encoding="utf8"))
        assert result["passed"] and result["cleaned"] and len(result["checks"]) >= 3
        if name == "online":
            assert result["online"]["within_budget"] and result["online"]["identities_verified"] == 20000
        return {"acceptance": result}
    if name == "business":
        groups = int(re.search(r"(\d+) integration groups passed", log)[1])
        assert groups > 0 and len(passed) == groups + 2, passed
        return {"groups": groups, "checks": passed}
    required = {
        "commerce": (
            "Merchant tables ready on existing schema",
            "Merchant registration, private evidence",
            "inactive store freezes tickets",
            "Express water and zero-price gift",
            "Legacy delivery creates a proof",
            "Same-second refund requests",
            "full refund reverses the original allocations",
            "Ledger CLI detects event, order, payment, beneficiary and refund discrepancies",
        ),
        "r8-clients": (
            "filed a merchant application with a license image",
            "returned materials, replaced license and corrected address",
            "created merchant and verified four history entries",
            "requested a refund and reopened the persisted application",
            "approved simulated payment refund",
            "newly published review step matched the preview",
        ),
        "journeys": (
            "older application beyond page one",
            "Admin web creates a rider",
            "Signature stays under the finger",
            "Rider dock, independent stops",
            "Local map moves, pauses",
            "Small phone decision toolbar",
            "City lead from phone profile",
            "32 distinct paper QR codes",
        ),
        "preview": (
            "19 listed preview accounts",
            "Local admin reorders and publishes a Flowable approval chain",
            "Embedded phone preview",
            "Embedded H5 browser location",
            "Local preview proxy",
        ),
        "r9-buyer": (
            "One quoted cart produces two merchant orders",
            "Only the reviewed merchant sees",
            "Login preserves the search and product ID",
            "Membership shows actual remaining tickets",
            "All three annual plan previews",
            "Online support links",
            "A separate member enrolled",
        ),
        "roles": ("All 19 H5 desks", "Small screens keep the desk cards aligned"),
        "walk": ("registered routes have visible content", "Populated offline shop checkout", "Populated offline shop order-detail"),
        "wx-live": ("WeChat touch signature", "WeChat manager and HR decisions"),
        "package": (),
        "wechat-payments": ("JSAPI prepay", "12 signed WeChat payment", "12 signed WeChat refund"),
        "capacity": ("1000 independent users",),
        "limits": ("Capacity characterization recorded",),
        "cities": ("Cross-city catalog",),
        "combined": ("Cross-city catalog", "office k6 same departmental budgets", "One shared Java and MySQL fixture"),
        "regional": ("Regional visibility", "Regional catalog responses inspected"),
        "contention": ("concurrent_catalog", "independent_carts", "stalled_cart", "consistent_destination", "cancellation_against_cart", "mixed_carts"),
        "spikes": ("Synchronized waves up to 1000 local callers",),
        "files": ("Office files:", "12 simultaneous uploads", "Admin web can reopen owner files"),
        "payments": ("signed merchant checkout", "rejected wrong recipient", "12 signed late notifications"),
        "burst": ("100 riders", "100 distinct operators", "100 managers", "100 buyers"),
        "teams": ("64 approval and delivery pairs",),
        "office": ("office-smoke k6", "office k6 same departmental budgets"),
        "budget": ("Contended reservation rolls back", "one draft and zero orphan tasks"),
        "inbox": ("Pending counts and inbox agree", "skip 9992 historical applications"),
        "profiles": ("Independent Maven prod profile", "disabled sandbox payments"),
        "flow-rules": ("7 approval types", "retain the original chain", "no residual Flowable tasks"),
        "preview-stack": (
            "Startup refused a nonempty preview", "Startup refused a wrong database",
            "Dedicated preview database", "Three durable events", "MySQL fallback",
            "Metrics isolated", "Preview restart", "Sentinel limits keyword searches",
        ),
    }
    if name in ("office96", "office192"):
        required[name] = required["office"]
    if name in required:
        assert passed, "no checks reported"
        for label in required[name]:
            assert any(label in result for result in passed), (name, label)
        return {"checks": passed}
    return {}


def run(name, folder, *command):
    start = time.monotonic()
    now = datetime.datetime.now(datetime.UTC)
    print(f"\n[{name}] {folder.name}   {now.isoformat(timespec='seconds')}", flush=True)
    args = list(map(str, command))
    binary = shutil.which(args[0])
    if not binary:
        raise RuntimeError("Required executable missing: " + args[0])
    args[0] = binary
    DEST.mkdir(parents=True, exist_ok=True)
    status = DEST / (name + ".json")
    state = {"name": name, "start": now.isoformat(timespec="seconds"), "ok": False}
    status.write_text(json.dumps(state), encoding="utf8")
    with (DEST / (name + ".log")).open("w", encoding="utf8") as output:
        proc = subprocess.Popen(args, cwd=folder, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            for line in proc.stdout:
                text = line.decode("utf8", errors="replace").replace("\r\n", "\n")
                output.write(text)
                output.flush()
                if text.startswith(
                    (
                        "PASS ",
                        "Temporary MySQL",
                        "Local Java",
                        "InnoDB ",
                        "Pool ",
                        '{"mode"',
                        "IDE ",
                        "Verified ",
                        "Generated ",
                        "[ERROR]",
                    )
                ):
                    print(text.rstrip(), flush=True)
            result = proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(30)
    log = re.sub(r"\x1b\[[0-9;]*m", "", (DEST / (name + ".log")).read_text(encoding="utf8"))
    if result:
        print("\n".join(log.splitlines()[-24:]))
        raise RuntimeError(f"{name} failed ({result}); see {DEST / (name + '.log')}")
    data = inspect(name, log)
    state.update(**data, seconds=round(time.monotonic() - start, 2), ok=True)
    status.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf8")
    print("OK", name, data.get("pass", data.get("groups", "")), state["seconds"], "s", flush=True)


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--legacy", action="store_true", help="Include original web, WeChat and Python regression checks"
    )
    cli.add_argument(
        "--endurance", action="store_true", help="Include the 5-minute approval load test and 50 to 1000 shopper cohorts and synchronized waves"
    )
    cli.add_argument("--wechat", action="store_true", help="Run the local disposable developer tools checks")
    cli.add_argument(
        "--only",
        choices=[
            "build",
            "mobile",
            "java",
            "business",
            "commerce",
            "payments",
            "capacity",
            "regional",
            "search",
            "online",
            "cities",
            "combined",
            "limits",
            "contention",
            "spikes",
            "files",
            "teams",
            "burst",
            "ui",
            "buyer",
            "roles",
            "legacy",
            "wechat",
            "profiles",
            "platform",
            "office",
            "budget",
            "inbox",
            "office96",
            "office192",
            "preview",
            "walk",
        ],
        help="Retest a subset using the existing builds",
    )
    cli.add_argument("--pace", type=int, choices=(40,60,90), default=40, help="Seconds per 20,000 shopper actions")
    cli.add_argument("--warmup", action="store_true", help="Start with 4,000 verified reads, then measure")
    cli.add_argument("--compare", action="store_true", help="Add a second set of waves at 40 seconds on the same fixture")
    args = cli.parse_args()
    if (args.warmup or args.compare or args.pace != 40) and args.only != "online":
        cli.error("Pacing and warmup options require --only online")
    if args.only in (None, "build", "java"):
        run("java", JAVA, "mvn", "-B", "-Ptest", "package")
    if args.only in (None, "build", "mobile"):
        run("mini-tests", MINI, "npm", "test")
        run("mini-build", MINI, "npm", "run", "build:h5")
        if args.only != "mobile":
            run("admin-tests", WEB, "npm", "test")
            run("admin-build", WEB, "npm", "run", "build")
        run("mini-wechat", MINI, "npm", "run", "build:mp-weixin")
        run("package", JAVA, python, "-u", BASE / "packages.py")
    if args.only in (None, "profiles"):
        run("profiles", JAVA, python, "-u", BASE / "profiles.py")
    if args.only in (None, "platform"):
        run("flow-rules", JAVA, python, "-u", BASE / "flow_rules.py")
        run("preview-stack", JAVA, python, "-u", BASE / "preview_stack.py")
    if args.only in (None, "payments"):
        run("payments", JAVA, python, "-u", BASE / "checkout_payments.py")
        run("wechat-payments", JAVA, python, "-u", BASE / "wechat_payments.py")
    if args.only == "combined":
        run("combined", JAVA, python, "-u", BASE / "combined_load.py")
    if args.only == "cities":
        run("cities", JAVA, python, "-u", BASE / "city_load.py")
    if args.only in ("search", "online"):
        extra = ["--online","--pace",str(args.pace)] if args.only == "online" else []
        if args.warmup:
            extra.append("--warmup")
        if args.compare:
            extra.append("--compare")
        run(args.only, JAVA, python, "-u", BASE / "search_online.py", *extra)
    if args.only == "regional":
        run("regional", JAVA, python, "-u", BASE / "regional_catalog.py")
    if args.only == "limits":
        run("limits", JAVA, python, "-u", BASE / "capacity.py", "--limits")
    if args.only in (None, "contention"):
        run("contention", JAVA, python, "-u", BASE / "contention.py")
    if args.only == "spikes" or (not args.only and args.endurance):
        run("spikes", JAVA, python, "-u", BASE / "capacity.py", "--spikes")
    if args.only == "capacity" or (not args.only and args.endurance):
        run("capacity", JAVA, python, "-u", BASE / "capacity.py")
    if args.only in (None, "business"):
        run("business", JAVA, python, "-u", BASE / "business.py", "--load")
    if args.only in (None, "commerce"):
        run("commerce", JAVA, python, "-u", BASE / "r8_commerce.py", "--ledger")
    if args.only in (None, "burst"):
        run("burst", JAVA, python, "-u", BASE / "burst.py")
    if args.only in (None, "teams"):
        run("teams", JAVA, python, "-u", BASE / "role_load.py")
    if args.only in (None, "budget"):
        run("budget", JAVA, python, "-u", BASE / "office_budget.py")
    if args.only in (None, "inbox"):
        run("inbox", JAVA, python, "-u", BASE / "office_history.py")
    if args.only == "office" or (not args.only and args.endurance):
        run("office", JAVA, python, "-u", BASE / "office_load.py")
    if args.only in ("office96", "office192"):
        run(args.only, JAVA, python, "-u", BASE / "office_load.py", "--employees", args.only[6:])
    if args.only in (None, "files", "ui"):
        run("files", JAVA, python, "-u", BASE / "office_files.py")
    if args.only in (None, "ui"):
        run("journeys", JAVA, python, "-u", BASE / "mobile.py")
        run("r8-clients", JAVA, python, "-u", BASE / "r8_clients.py")
    if args.only in (None, "ui", "buyer"):
        run("r9-buyer", JAVA, python, "-u", BASE / "r9_buyer.py")
    if args.only in (None, "ui", "roles"):
        run("roles", JAVA, python, "-u", BASE / "roles.py")
    if args.only in (None, "ui", "preview"):
        if os.name == "nt":
            run("preview", HOME, HOME / "启动本机联调.cmd", "--smoke")
        else:
            run("preview", JAVA, python, "-u", BASE / "preview.py", "--smoke")
    if args.only == "wechat" or (not args.only and args.wechat):
        run("wx-live", JAVA, python, "-u", BASE / "wxlocal.py")
    if args.only in ("wechat", "walk") or (not args.only and args.wechat):
        run("walk", JAVA, python, "-u", BASE / "wxlocal.py", "--walk")
    if args.only == "legacy" or (not args.only and args.legacy):
        run("web-tests", HOME / "web", "npm", "test")
        run("web-build", HOME / "web", "npm", "run", "build")
        run("contracts", HOME, "node", "miniprogram/tests/contracts.cjs")
        run("release", HOME, "node", "miniprogram/tests/release-check.cjs")
        legacy = os.environ.get("LY_LEGACY_PYTHON", python)
        run("reference", JAVA, legacy, "-u", BASE / "legacy.py")
        run("reference-mysql", JAVA, legacy, "-u", BASE / "legacy.py", "--mysql-api")
    print("All selected checks passed.", DEST)


if __name__ == "__main__":
    main()
