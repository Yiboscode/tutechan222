"""Bounded smoke and mixed load. Only targets the private MySQL/JAR fixture created here."""

import json
import subprocess
from pathlib import Path

from application import ROOT, application


def run_load(api):
    assert api.origin == f"http://127.0.0.1:{api.port}"
    fixtures = []
    for i in range(24):
        name = f"load_qa_{i}"
        api.account(name)
        api.call("/work/staff/" + name, "demo_admin", {"department": "客服部", "duties": ["employee"]}, "PUT")
        fixtures.append({"actor": name, "token": api.tokens[name], "product": api.goods, "address": "addr_" + name})
    data = api.base / "load.json"
    data.write_text(json.dumps(fixtures), encoding="utf8")
    initial = api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,))
    saved = []
    for phase in ("smoke", "mixed"):
        report = api.base / f"{phase}.json"
        env = {
            **api.env,
            "K6_NO_USAGE_REPORT": "true",
            "LOCAL_MALL_PORT": str(api.port),
            "LY_FIXTURE": data.as_posix(),
            "LY_REPORT": report.as_posix(),
            "LY_SMOKE": "1" if phase == "smoke" else "0",
        }
        before = api.scalar("SELECT COUNT(*) FROM orders")
        subprocess.run(
            ["k6", "run", "--quiet", "--no-usage-report", str(Path(__file__).with_suffix(".js"))],
            env=env,
            cwd=api.base,
            check=True,
            timeout=100,
        )
        result = json.loads(report.read_text())
        if "smoke" not in result["mode"] and result["peak_vus"] > 1:
            assert result["p95_ms"] < 500 and result["p99_ms"] < 1000, result
        assert result["failure_rate"] == 0 and result["check_rate"] == 1 and result["cycles"] > 0, result
        assert result["peak_vus"] == (1 if phase == "smoke" else 24), result
        assert result["requests"] == result["cycles"] * 7, result
        assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,)) == initial
        assert api.scalar("SELECT COUNT(*) FROM orders") - before == result["cycles"]
        assert (
            api.scalar("SELECT COUNT(*) FROM orders WHERE LEFT(user_id,8)='load_qa_' AND status<>'cancelled'") == 0
        )
        assert (
            api.scalar("""SELECT COUNT(*) FROM (SELECT o.id FROM orders o LEFT JOIN inventory i ON i.order_id=o.id
            WHERE LEFT(o.user_id,8)='load_qa_' GROUP BY o.id HAVING COUNT(*)<>2 OR SUM(i.delta)<>0) mismatch""")
            == 0
        )
        saved.append(result)
        api.passed(f"{phase} k6 response checks, stock, final states and inventory ledger")
    path = ROOT / "target" / "k6-summary.json"
    path.write_text(json.dumps(saved, indent=2), encoding="utf-8")


if __name__ == "__main__":
    with application() as api:
        run_load(api)
