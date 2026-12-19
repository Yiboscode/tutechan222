"""Verify custom approval routes and snapshot handling in a disposable loopback database."""
from application import application
from business import APPS, F, exactly, race

RULES = "/work/flows"
LEAVE = RULES + "/leave"


def check(api):
    defaults = api.call(RULES, "demo_admin")
    assert defaults["enabled"] and len(defaults["rules"]) == 7
    assert all(rule["revision"] == 0 and rule["roles"] == [] for rule in defaults["rules"])
    api.call(RULES, "employee", expected=403)
    first = {"revision": 0, "roles": ["legal", "hr"]}
    api.call(LEAVE, "manager", first, "PUT", 403)
    for roles in (["legal", "legal"], ["employee"]):
        api.call(LEAVE, "demo_admin", dict(first, roles=roles), "PUT", 400, "ROLES")
    def change(body):
        return api.raw(LEAVE, "demo_admin", body, "PUT")

    [saved] = exactly(race(8, lambda _: change(first)), 1, "STALE")
    assert saved == dict(first, kind="leave", revision=1)
    api.passed("7 approval types, only an administrator can save, 8 concurrent saves create one version")

    def submit(suffix):
        return api.call(APPS, "employee", {"form": F, "idempotency_key": "flow-test-" + suffix})["id"]

    def binding(key):
        [(process, version)] = api.query(
            "SELECT process_id,rule_revision FROM ly_flow_binding WHERE application_id=%s", (key,)
        )
        return process, version

    def task(key, stage, version):
        process, stored = binding(key)
        assert stored == version
        tasks = api.query("SELECT TASK_DEF_KEY_ FROM ACT_RU_TASK WHERE PROC_INST_ID_=%s", (process,))
        assert [row[0] for row in tasks] == ([stage] if stage else []), tasks

    previous = submit("original")
    task(previous, "manager", 1)
    original, _ = binding(previous)
    [saved] = exactly(race(8, lambda _: change({"roles": ["buyer"], "revision": 1})), 1, "STALE")
    assert saved == {"kind": "leave", "revision": 2, "roles": ["buyer"]}
    current_flow = api.call(APPS + "/preview", "employee", {"form": F})
    assert current_flow == {"route": ["manager", "buyer", "hr"], "revision": 2}
    api.call(APPS, "employee", {"form": F, "rule_revision": 1, "idempotency_key": "stale-flow-test"},
             expected=409, code="FLOW_CHANGED")
    current = submit("current")
    task(current, "manager", 2)
    endpoint = APPS + "/" + previous + "/decision"

    def approve(key, account, version, expected, revision=1):
        result = api.call(APPS + "/" + key + "/decision", account, {"action": "approve", "version": version})
        assert result["stage"] == expected
        task(key, expected, revision)
        if not expected:
            assert result["status"] == 2

    approve(previous, "manager", 1, "legal")
    api.call(endpoint, "buyer", {"action": "approve", "version": 2}, expected=403)
    api.call(endpoint, "legal", {"action": "return", "version": 2, "note": "请补充交接安排"})
    task(previous, "revision", 1)
    corrected = {"application_id": previous, "version": 3, "form": dict(F, deputy="陈宇")}
    assert api.call(APPS + "/preview", "employee", corrected) == {"route": ["manager", "legal", "hr"], "revision": 1}
    api.call(APPS + "/preview", "manager", corrected, expected=403)
    task(previous, "revision", 1)
    api.call(endpoint, "employee", {
        "action": "resubmit", "version": 3, "note": "已补充", "form": dict(F, deputy="陈宇")
    })
    task(previous, "manager", 1)
    assert original != binding(previous)[0]
    approve(previous, "manager", 4, "legal")
    approve(previous, "legal", 5, "hr")
    approve(previous, "hr_staff", 6, "")
    assert api.scalar(
        "SELECT COUNT(*) FROM ACT_HI_PROCINST WHERE BUSINESS_KEY_=%s AND END_TIME_ IS NOT NULL", (previous,)
    ) == 2
    api.passed("In-flight and corrected forms retain the original chain, including the mandatory HR review")

    approve(current, "manager", 1, "buyer", 2)
    approve(current, "buyer", 2, "hr", 2)
    approve(current, "hr_staff", 3, "", 2)
    assert api.scalar("SELECT COUNT(*) FROM ACT_RU_TASK") == 0
    api.passed("New rules apply to new forms, no residual Flowable tasks or duplicate sign-offs")


if __name__ == "__main__":
    with application(flow=True) as app:
        check(app)
