"""Run 48 applicants and nine shared reviewers against one disposable Java/MySQL service."""

import datetime
import json
import subprocess
from collections import Counter
from pathlib import Path

from application import ROOT, application

PATHS = {
    "approved": (7, 2, 117, "submit,approve,approve"),
    "returned": (9, 2, 129, "submit,return,resubmit,approve,approve"),
    "withdrawn": (6, 4, 117, "submit,withdraw"),
    "rejected": (6, 3, 117, "submit,reject"),
}


def seed(api):
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()

    def person(role, number, department):
        actor = f"staff_{role}_{number:02d}"
        api.account(actor)
        api.call("/work/staff/" + actor, "demo_admin", {"department": department, "duties": [role]}, "PUT")
        # Authenticate each of the 57 local users once before measuring the work requests.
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
        for i in range(8):
            records.append(
                {
                    "employee": person("employee", g * 8 + i, name),
                    "manager": manager,
                    "finance": reviewers[i % 3],
                    "date": str(today),
                }
            )
    assert len({r[role] for role in ["employee", "manager", "finance"] for r in records}) == 57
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


def validate(result, smoke):
    assert result["mode"] == ("office-smoke" if smoke else "office")
    assert result["failure_rate"] == 0 and result["check_rate"] == 1
    assert result["peak_vus"] == (1 if smoke else 48)
    assert result["checks"] == result["requests"]
    assert 0 < result["p95_ms"] < 1500 and result["p99_ms"] >= result["p95_ms"]
    assert result["cycles"] == sum(result["outcomes"].values())
    assert set(result["outcomes"]) == set(PATHS) and min(result["outcomes"].values()) > 0
    assert result["requests"] == sum(n * PATHS[label][0] for label, n in result["outcomes"].items())
    if smoke:
        assert result["cycles"] == 4
    else:
        assert 300 <= result["seconds"] < 335
        assert 0 < result["early_ms"] < 1500 and 0 < result["late_ms"] < 1500


def run(api):
    assert api.origin == f"http://127.0.0.1:{api.port}"
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 0
    staff = api.base / "staff.json"
    staff.write_text(json.dumps(seed(api)), encoding="utf8")
    print("Authenticated 48 employees, 6 supervisors and 3 financial reviewers", flush=True)
    results = []
    counts = Counter()
    for smoke in (True, False):
        report = api.base / ("office-smoke.json" if smoke else "office-main.json")
        env = {
            **api.env,
            "K6_NO_USAGE_REPORT": "true",
            "LOCAL_MALL_PORT": str(api.port),
            "LY_FIXTURE": staff.as_posix(),
            "LY_REPORT": report.as_posix(),
            "LY_SMOKE": "1" if smoke else "0",
        }
        subprocess.run(
            ["k6", "run", "--quiet", "--no-usage-report", str(Path(__file__).with_suffix(".js"))],
            cwd=api.base,
            env=env,
            timeout=45 if smoke else 370,
            check=True,
        )
        result = json.loads(report.read_text(encoding="utf8"))
        validate(result, smoke)
        counts.update(result["outcomes"])
        audit(api, counts)
        results.append(result)
        api.passed(f"{result['mode']} k6 same departmental budgets, 4 outcomes, full history and matching drafts")
    (ROOT / "target/k6-office.json").write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with application() as local:
        run(local)
