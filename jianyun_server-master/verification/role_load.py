"""Test concurrent goods delivery and office decisions; verify every row using an isolated DB."""

import datetime
import json
import subprocess
from pathlib import Path

from application import ROOT, application


def teams(api):
    period = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    rows = []
    for i in range(16):
        dept = "联调部" + str(i)
        team = {"store": api.tokens["demo_store"], "product": api.water, "date": str(period)}
        for actor, job in (
            ("buyer", "employee"),
            ("manager", "manager"),
            ("finance", "finance"),
            ("warehouse", "warehouse"),
            ("rider", "rider"),
        ):
            account = f"teams_{actor}_{i}"
            api.account(account, "rider" if actor == "rider" else "user")
            team[actor] = api.tokens[account]
            if actor != "rider":
                api.call("/work/staff/" + account, "demo_admin", {"department": dept, "duties": [job]}, "PUT")
            if actor == "buyer":
                team["address"] = "addr_" + account
        api.call(
            "/work/budget",
            "demo_admin",
            {"city_id": api.city, "department": dept, "period": period.strftime("%Y-%m"), "limit_cents": 100000},
            "PUT",
        )
        rows.append(team)
    return rows


def audit(api, n, initial):
    assert api.scalar("SELECT COUNT(*) FROM work_applications WHERE LEFT(applicant_id,12)='teams_buyer_'") == n
    assert (
        api.scalar("""SELECT COUNT(*) FROM work_applications a JOIN work_payment_drafts d ON d.application_id=a.id
         WHERE LEFT(a.applicant_id,12)='teams_buyer_' AND a.status=2 AND a.version=3 AND a.held_cents=0
           AND d.amount_cents=117 AND (SELECT COUNT(*) FROM work_actions x WHERE x.application_id=a.id)=3""")
        == n
    )
    assert api.query(
        """SELECT SUM(held_cents),SUM(used_cents) FROM work_budgets WHERE LEFT(department,3)='联调部'"""
    )[0] == (0, n * 117)
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.water,)) == initial - n
    assert api.scalar("SELECT COUNT(*) FROM orders WHERE LEFT(user_id,12)='teams_buyer_'") == n
    assert (
        api.scalar("""SELECT COUNT(*) FROM orders o JOIN delivery_proofs p ON p.order_id=o.id
        WHERE LEFT(o.user_id,12)='teams_buyer_' AND o.status='completed' AND p.phase='signed'
        AND p.rider_id=o.rider_id AND p.distance_m=0 AND p.loaded_units=1 AND p.returned_buckets=1
        AND o.rider_id=REPLACE(o.user_id,'buyer','rider')
        AND (SELECT COUNT(*) FROM settlements s WHERE s.order_id=o.id)=1
        AND (SELECT SUM(delta) FROM inventory i WHERE i.order_id=o.id)=-1
        AND (SELECT SUM(amount_cents) FROM ledgers l WHERE l.order_id=o.id)=0""")
        == n
    )


def run_teams(api):
    assert api.origin == f"http://127.0.0.1:{api.port}"
    initial = api.scalar("SELECT stock FROM products WHERE id=%s", (api.water,))
    assert initial >= 65
    records = teams(api)
    assert len({r[k] for r in records for k in ["buyer", "manager", "finance", "warehouse", "rider"]}) == 80
    path = api.base / "teams.json"
    path.write_text(json.dumps(records), encoding="utf8")
    n = 0
    results = []
    for smoke in [True, False]:
        report = api.base / ("team-smoke.json" if smoke else "team-result.json")
        env = {
            **api.env,
            "K6_NO_USAGE_REPORT": "true",
            "LOCAL_MALL_PORT": str(api.port),
            "LY_REPORT": report.as_posix(),
            "LY_FIXTURE": path.as_posix(),
            "LY_SMOKE": "1" if smoke else "0",
        }
        subprocess.run(
            ["k6", "run", "--quiet", "--no-usage-report", str(Path(__file__).with_suffix(".js"))],
            cwd=api.base,
            env=env,
            check=True,
            timeout=110,
        )
        result = json.loads(report.read_text())
        if "smoke" not in result["mode"] and result["peak_vus"] > 1:
            assert result["p95_ms"] < 500 and result["p99_ms"] < 1000, result
        count = 1 if smoke else 64
        assert result["cycles"] == count and result["requests"] == 14 * count, result
        assert result["peak_vus"] == (1 if smoke else 16), result
        assert result["failure_rate"] == 0 and result["check_rate"] == 1, result
        n += count
        audit(api, n, initial)
        results.append(result)
        api.passed(
            f"{count} approval and delivery pairs, 3-step approval history, budgets, drafts, matching rider, bucket, inventory and balance"
        )
    (ROOT / "target/k6-teams.json").write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    with application() as app:
        run_teams(app)
