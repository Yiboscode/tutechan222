"""Pending inbox reads must stay scoped even with a long history of closed cases."""
import json
from application import application, ROOT


def seed(api):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 0
    api.call("/work/staff/backupmgr", "demo_admin", {"department": "运营部", "duties": ["manager", "finance"]}, "PUT")
    api.query("""
        INSERT INTO work_applications
          (id,applicant_id,city_id,department,kind,title,form,route,stage,step,status,version,
           amount_cents,budget_period,held_cents,submit_key,request_hash,created_at,updated_at)
        WITH RECURSIVE digit(n) AS (SELECT 0 UNION ALL SELECT n+1 FROM digit WHERE n<99),
             seq(i) AS (SELECT 100*a.n+b.n FROM digit a CROSS JOIN digit b)
        SELECT CONCAT('history-',i),IF(i=3,'manager','employee'),
               IF(i=4,'other_city',%s),IF(i IN (2,5),'仓储部','运营部'),'expenses',CONCAT('ticket-',i,'-end'),
               JSON_OBJECT('kind','expenses'),JSON_ARRAY('manager','finance'),
               CASE WHEN i<5 THEN 'manager' WHEN i<7 THEN 'finance' WHEN i=7 THEN 'revision' ELSE '' END,
               IF(i=5 OR i=6,1,0),IF(i<8,1,2),1,129,NULL,0,CONCAT('submit-',i),REPEAT('b',64),1688888000,1688888000+i
        FROM seq
        """, (api.city,))
    api.query("ANALYZE TABLE work_applications")
    assert api.scalar("SELECT COUNT(*) FROM work_applications") == 10000


def run(api):
    seed(api)
    report = {}
    checks = [
        ("manager", [1, 0]), ("finance", [6, 5]), ("othermgr", [2]),
        ("backupmgr", [6, 5, 3, 1, 0]), ("employee", []), ("outside", [4]),
    ]
    path = "/work/applications?tab=pending&kind=expenses&q=ticket-"
    for reviewer, numbers in checks:
        rows = api.call(path, reviewer)
        assert [v["id"] for v in rows] == ["history-" + str(i) for i in numbers], (reviewer, len(rows))
        assert all(v["can_review"] and not v["mine"] for v in rows)
        assert api.call("/work/summary", reviewer)["pending"] == len(rows)
        assert not api.call(path + "99-end", reviewer)
    api.passed("Pending counts and inbox agree for single and combined roles across city, department and owner")
    # Count rows read by the actual HTTP requests on this disposable database, independent of CPU speed.
    for reviewer, _ in checks[:4]:
        api.query("TRUNCATE TABLE performance_schema.events_statements_summary_by_digest")
        api.call(path + "13-end", reviewer)
        api.call("/work/summary", reviewer)
        digests = api.query("""
            SELECT LEFT(DIGEST_TEXT,80), COUNT_STAR, SUM_ROWS_EXAMINED, ROUND(SUM_TIMER_WAIT / 1e9,2)
            FROM performance_schema.events_statements_summary_by_digest
            WHERE SCHEMA_NAME='mall_test' AND DIGEST_TEXT LIKE '%%work_applications%%'
            ORDER BY SUM_ROWS_EXAMINED DESC
            """)
        assert digests
        report[reviewer] = [{"sql": sql, "runs": int(c), "rows": int(n), "elapsed_ms": float(t)} for sql,c,n,t in digests]
        print(reviewer, report[reviewer], flush=True)
    (ROOT / "target/office-history.json").write_text(json.dumps(report, indent=2),encoding="utf8")
    assert max(item["rows"] for entries in report.values() for item in entries) < 250
    api.passed("Inbox and counters skip 9992 historical applications")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with application(capacity=True) as db:
        run(db)
