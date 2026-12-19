"""Deliberately pause an OA workflow inside a disposable MySQL transaction."""
import datetime
from concurrent.futures import ThreadPoolExecutor
from application import application
from business import APPS
from contention import isolated_connection, wait_for


def check(api):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 0
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    policy = {"city_id": api.city, "department": "运营部", "period": day.strftime("%Y-%m"), "limit_cents": 129}
    api.call("/work/budget", "demo_admin", policy, "PUT")
    form = {"kind": "expenses", "title": "最后一笔额度", "category": "办公", "date": str(day),
            "invoice": "T-129", "amount_cents": 129, "payee": "模拟收款方", "reason": "门店耗材"}

    def submit(actor, key):
        return api.call(APPS, actor, {"form": dict(form, invoice=key), "idempotency_key": key})

    def decide(actor, row, action):
        body = {"action": action, "version": row["version"], "note": "已核对单据"}
        if action == "resubmit":
            body["form"] = dict(form, invoice="corrected-ticket")
        return api.call(APPS + "/" + row["id"] + "/decision", actor, body)

    def balances():
        return api.query("SELECT held_cents,used_cents FROM work_budgets")[0]

    # Resolve first-use process deployment before testing contention on a recurring workflow.
    warm = submit("employee", "initial-request")
    decide("employee", warm, "withdraw")
    assert balances() == (0, 0)
    api.query("CREATE TABLE pause_action (who VARCHAR(96) PRIMARY KEY) ENGINE=InnoDB")
    api.query("INSERT INTO pause_action VALUES ('employee'),('manager'),('finance')")
    api.query("""
        CREATE TRIGGER pause_test_audit BEFORE INSERT ON work_actions FOR EACH ROW
        BEGIN
          DECLARE wait_for_actor VARCHAR(96);
          SELECT who INTO wait_for_actor FROM pause_action WHERE who=NEW.actor_id FOR UPDATE;
        END
    """)

    def pause(who, job, during):
        with ThreadPoolExecutor(1) as pool, isolated_connection(api) as gate, gate.cursor() as cursor:
            gate.begin()
            cursor.execute("SELECT who FROM pause_action WHERE who=%s FOR UPDATE", (who,))
            assert cursor.fetchone() == (who,)
            future = pool.submit(job)
            try:
                wait_for(api, lambda: api.scalar("""SELECT COUNT(*) FROM performance_schema.data_locks
                    WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='pause_action' AND LOCK_STATUS='WAITING'"""))
                held = api.scalar("""SELECT COUNT(*) FROM performance_schema.data_locks
                    WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='work_budgets'
                    AND LOCK_TYPE='RECORD' AND LOCK_MODE LIKE 'X%%' AND LOCK_STATUS='GRANTED'""")
                assert held == 0, f"{who}'s audit is holding the shared monthly budget"
                during()
            finally:
                gate.rollback()
            return future.result(12)

    def compete():
        other = submit("manager", "other-ticket")
        assert other["held_cents"] == 129 and other["stage"] == "manager"
        assert balances() == (129, 0)

    first = pause("employee", lambda: submit("employee", "held-at-audit"), compete)
    assert first["stage"] == "budget" and first["held_cents"] == 0 and first["version"] == 1
    assert submit("employee", "held-at-audit")["id"] == first["id"]
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 3
    assert api.scalar("SELECT COUNT(*) FROM work_actions WHERE application_id=%s", (first["id"],)) == 1
    assert api.scalar("SELECT COUNT(*) FROM ACT_RU_TASK") == 2
    assert api.scalar("SELECT COUNT(*) FROM ACT_HI_PROCINST") == 3
    assert api.scalar("SELECT COUNT(*) FROM ly_flow_binding") == 3
    api.passed("Contended reservation rolls back provisional decision, one task per application")
    winner = submit("manager", "other-ticket")
    decide("manager", winner, "withdraw")
    assert balances() == (0, 0)
    funded = decide("budget", first, "approve")
    returned = pause("manager", lambda: decide("manager", funded, "return"), lambda: None)
    assert balances() == (0, 0) and returned["stage"] == "revision"
    corrected = pause("employee", lambda: decide("employee", returned, "resubmit"), lambda: None)
    assert balances() == (129, 0) and corrected["stage"] == "manager"
    reviewed = decide("manager", corrected, "approve")
    paid = pause("finance", lambda: decide("finance", reviewed, "approve"), lambda: None)
    assert balances() == (0, 129)
    assert paid["status"] == 2 and len(paid["history"]) == paid["version"] == 6
    assert api.query("SELECT application_id,amount_cents FROM work_payment_drafts") == ((first["id"], 129),)
    assert api.scalar("SELECT COUNT(*) FROM ACT_RU_TASK") == 0
    assert api.scalar("SELECT COUNT(*) FROM ACT_RU_EXECUTION") == 0
    api.passed("Budget lock released during audit work, correct revision, one draft and zero orphan tasks")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with test assertions enabled")
    with application(flow=True, capacity=True) as db:
        check(db)
