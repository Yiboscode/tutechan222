"""Run up to 192 applicants and nine shared reviewers against one disposable Java/MySQL service."""

import argparse
import datetime
import json
import os
import subprocess
import time
from collections import Counter
from pathlib import Path

from application import ROOT, application, storage_metrics, storage_delta, lock_metrics
from localdb import free_port
from office_metrics import pool_size, snapshot, pool_delta

PATHS = {
    "approved": (7, 2, 117, "submit,approve,approve"),
    "returned": (9, 2, 129, "submit,return,resubmit,approve,approve"),
    "withdrawn": (6, 4, 117, "submit,withdraw"),
    "rejected": (6, 3, 117, "submit,reject"),
}


def seed(api, employees=48):
    assert employees in (48, 96, 192)
    team_size = employees // 6
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()

    def person(role, number, department):
        actor = f"staff_{role}_{number:02d}"
        api.account(actor)
        api.call("/work/staff/" + actor, "demo_admin", {"department": department, "duties": [role]}, "PUT")
        # Authenticate each local user once before measuring the work requests.
        api.login(actor)
        return api.tokens[actor]

    reviewers = [person("finance", i, "财务部") for i in range(3)]
    records = []
    for g in range(6):
        name = f"网点服务部{g}"
        manager = person("manager", g, name)
        api.call(
            "/work/budget",
            "demo_admin",
            {"city_id": api.city, "department": name, "period": today.strftime("%Y-%m"), "limit_cents": 10000000},
            "PUT",
        )
        for i in range(team_size):
            records.append(
                {
                    "employee": person("employee", g * team_size + i, name),
                    "manager": manager,
                    "finance": reviewers[i % 3],
                    "date": str(today),
                }
            )
    assert len({r[role] for role in ["employee", "manager", "finance"] for r in records}) == employees + 9
    return records


def audit(api, counts):
    # Recompute every outcome from the persistent history, independently of k6 response checks.
    rows = api.query("""
        SELECT a.id,a.status,a.version,a.amount_cents,a.department,a.held_cents,d.amount_cents,
           GROUP_CONCAT(x.action ORDER BY x.version SEPARATOR ',') steps
        FROM work_applications a
        LEFT JOIN work_payment_drafts d ON d.application_id=a.id
        LEFT JOIN work_actions x ON x.application_id=a.id
        GROUP BY a.id,a.status,a.version,a.amount_cents,a.department,a.held_cents,d.amount_cents
    """)
    assert len(rows) == sum(counts.values())
    costs = Counter()
    observed = Counter()
    for _, status, version, amount, department, held, payout, history in rows:
        assert not held and version == len(history.split(","))
        assert payout == (amount if status == 2 else None)
        if payout is not None:
            costs[department] += payout
        observed[status, amount, history] += 1
    assert observed == Counter({PATHS[label][1:]: n for label, n in counts.items()}), observed
    budgets = api.query("SELECT department,held_cents,used_cents FROM work_budgets")
    assert len(budgets) == 6
    for department, held, spent in budgets:
        assert not held and costs[department] == spent
    assert api.scalar("SELECT COUNT(*) FROM work_payment_drafts") == counts["approved"] + counts["returned"]
    assert sum(costs.values()) == counts["approved"] * 117 + counts["returned"] * 129


def validate(result, smoke, employees=48):
    assert result["employees"] == employees
    assert result["mode"] == ("office-smoke" if smoke else "office")
    assert result["failure_rate"] == 0 and result["check_rate"] == 1
    assert result["peak_vus"] == (1 if smoke else employees)
    assert result["checks"] == result["requests"]
    assert 0 < result["p95_ms"] < 1500 and result["p99_ms"] >= result["p95_ms"]
    assert result["cycles"] == sum(result["outcomes"].values())
    assert set(result["outcomes"]) == set(PATHS) and min(result["outcomes"].values()) > 0
    assert result["requests"] == sum(n * PATHS[label][0] for label, n in result["outcomes"].items())
    if smoke:
        assert result["cycles"] == 4
    else:
        assert result["p95_ms"] < 500 and result["p99_ms"] < 1000, result
        assert 300 <= result["seconds"] < 335
        assert 0 < result["early_ms"] < 1500 and 0 < result["late_ms"] < 1500


def costs(api):
    # Only aggregate metrics on our disposable database, with no statement parameters or tokens.
    rows = api.query("""
        SELECT LEFT(DIGEST_TEXT,130), COUNT_STAR, SUM_ROWS_EXAMINED, SUM_TIMER_WAIT, SUM_LOCK_TIME
        FROM performance_schema.events_statements_summary_by_digest
        WHERE SCHEMA_NAME='mall_test' AND COUNT_STAR>=20
        ORDER BY SUM_TIMER_WAIT DESC LIMIT 18
    """)
    return [{"query": text, "calls": int(runs), "read_per_op": round(scanned / runs, 1),
             "sec": round(elapsed / 1e12, 3), "lock_sec": round(locks / 1e12, 3)}
            for text,runs,scanned,elapsed,locks in rows]


def execute_load(base, env, smoke, during_steady=None):
    command = ["k6", "run", "--quiet", "--no-usage-report", str(Path(__file__).with_suffix(".js"))]
    if smoke or during_steady is None:
        subprocess.run(command, cwd=base, env=env, timeout=45 if smoke else 370, check=True)
        return
    # office_load.js ramps for 30s, then holds the target until the 270s mark.
    # k6 runs the HTTP workload. The parent alone owns the MySQL audit connection.
    proc = subprocess.Popen(command, cwd=base, env=env)
    started = time.monotonic()
    try:
        try:
            proc.wait(timeout=35)
        except subprocess.TimeoutExpired:
            pass
        else:
            raise RuntimeError("Office load stopped during ramp")
        if time.monotonic() - started < 30 or proc.poll() is not None:
            raise RuntimeError("No active steady stage")
        during_steady()
        seconds = time.monotonic() - started
        if seconds >= 270 or proc.poll() is not None:
            raise RuntimeError("Retail steps fell outside the steady stage")
        code = proc.wait(timeout=370 - seconds)
        if code:
            raise subprocess.CalledProcessError(code, command)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=15)


def run(api, employees=48, metrics_port=None, pool_limit=None, during_steady=None):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 0
    staff = api.base / "staff.json"
    staff.write_text(json.dumps(seed(api, employees)), encoding="utf8")
    print(f"Authenticated {employees} employees, 6 supervisors and 3 financial reviewers", flush=True)
    results = []
    counts = Counter()
    for smoke in (True, False):
        report = api.base / ("office-smoke.json" if smoke else "office-main.json")
        env = {
            **api.env,
            "K6_NO_USAGE_REPORT": "true",
            "LOCAL_MALL_PORT": str(api.port),
            "LY_FIXTURE": staff.as_posix(),
            "LY_EMPLOYEES": str(employees),
            "LY_REPORT": report.as_posix(),
            "LY_SMOKE": "1" if smoke else "0",
        }
        before = storage_metrics(api)
        locks = lock_metrics(api)
        initial = snapshot(metrics_port) if metrics_port is not None else None
        execute_load(api.base, env, smoke, during_steady)
        result = json.loads(report.read_text(encoding="utf8"))
        if initial is not None:
            result["pool"] = pool_delta(initial, snapshot(metrics_port), pool_limit, result["seconds"])
            print("Pool", json.dumps(result["pool"]), flush=True)
        result["storage"] = storage_delta(api, before)
        result["locks"] = {k: v - locks[k] for k,v in lock_metrics(api).items() if not k.endswith("_max")}
        result["db_costs"] = costs(api)
        counts.update(result["outcomes"])
        audit(api, counts)
        result["audit"] = "passed"
        results.append(result)
        # Keep the figures and reconciliation even when a latency threshold fails.
        report_name = "k6-office.json" if employees == 48 else f"k6-office-{employees}.json"
        (ROOT / "target" / report_name).write_text(json.dumps(results, indent=2), encoding="utf8")
        if not smoke:
            print("Storage", json.dumps(result["storage"]), flush=True)
            print("Heaviest SQL", json.dumps(result["db_costs"][:5]), flush=True)
        if "pool" in result:
            assert result["pool"]["timeouts"] == 0, result["pool"]
        validate(result, smoke, employees)
        api.passed(f"{result['mode']} k6 same departmental budgets, 4 outcomes, full history and matching drafts")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--employees", type=int, choices=(48, 96, 192), default=48)
    n = parser.parse_args().employees
    limit = pool_size(os.environ)
    port = free_port() if limit is not None else None
    with application(capacity=n > 48 or limit is not None, metrics_port=port, pool_limit=limit) as local:
        run(local, n, port, limit)
