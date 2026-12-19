"""Overlay 48 office applicants and regional checkout cohorts on one disposable instance."""
import asyncio
import json

from application import ROOT, application
from city_load import COHORTS, prepare, cohorts
from localdb import free_port
from office_load import run as office


def run():
    if not __debug__:
        raise RuntimeError("Assertions required")
    port = free_port()
    with application(capacity=True, metrics_port=port, pool_limit=16) as api:
        assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
        prepare(api, max(COHORTS))

        def shopping():
            # Keep every measured visit in the 240-second steady interval.
            asyncio.run(asyncio.wait_for(cohorts(api, require_baseline=False), timeout=220))

        office(api, employees=48, metrics_port=port, pool_limit=16, during_steady=shopping)
        base = ROOT / "target"
        flows = json.loads((base/"k6-office.json").read_text(encoding="utf8"))[-1]
        buyers = json.loads((base/"city-journeys.json").read_text(encoding="utf8"))
        assert flows["mode"] == "office" and flows["peak_vus"] == 48 and flows["audit"] == "passed"
        assert flows["locks"]["innodb_deadlocks"] == flows["locks"]["innodb_timeouts"] == 0
        assert all(row["correct"] for row in buyers)
        api.passed("One shared Java and MySQL fixture handled simultaneous office and regional shopping traffic")


if __name__ == "__main__":
    run()
