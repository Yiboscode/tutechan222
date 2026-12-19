"""Exercise the real broker against the test JAR and a disposable loopback database."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from time import monotonic

import pika
from application import ROOT, application, verify_test_build
from business import goods, make_water
from localdb import free_port
from preview_stack import fetch_http
from rabbit_node import rabbit_node, wait_for

REPORT = ROOT / "target/rabbit-acceptance.json"
QUEUE = "liyun.order-work.v1"
DEAD = "liyun.order-dead.v1"
EXCHANGE = "liyun.events.v1"
USERS = 12
COUNT = 120
ONLINE_ORDERS = 500


def metrics(port):
    code, body = fetch_http(port, "/actuator/prometheus")
    assert code == 200
    counters = {}
    for name in ("published", "consumed", "retry"):
        prefix = f"liyun_mq_{name}_total"
        counters[name] = int(
            sum(
                float(line.split("} ")[1].split()[0])
                for line in body.decode().splitlines()
                if line.startswith(prefix + "{")
            )
        )
    return counters


def queue_state(node):
    with closing(node.connect()) as c:
        ch = c.channel()
        live = ch.queue_declare(queue=QUEUE, passive=True).method
        dead = ch.queue_declare(queue=DEAD, passive=True).method
        return {
            "consumers": live.consumer_count,
            "ready": live.message_count,
            "dead": dead.message_count,
        }


def ready(node):
    try:
        return queue_state(node)["consumers"] > 0
    except pika.exceptions.ChannelClosedByBroker as e:
        if e.reply_code != 404:
            raise
        return False


def exercise(api, node, port, report):
    assert (
        api.origin == f"http://127.0.0.1:{api.port}"
        and api.scalar("SELECT DATABASE()") == "mall_test"
    )
    assert (
        api.env["MALL_PROFITSHARING_PROVIDER"] == "mock"
        and api.env["LIYUN_MAINTENANCE_ENABLED"] == "false"
    )
    assert (
        api.env["SPRING_RABBITMQ_HOST"] == "127.0.0.1"
        and int(api.env["SPRING_RABBITMQ_PORT"]) == node.port
    )
    assert api.scalar("SELECT COUNT(*) FROM ly_event") == 0
    report.update(
        rabbitmq=node.version, mysql=api.scalar("SELECT VERSION()"), checks=[]
    )

    def passed(text):
        report["checks"].append(text)
        api.passed(text)

    def done(n):
        wait_for(
            lambda: api.scalar("SELECT COUNT(*) FROM ly_event WHERE state='done'") == n,
            180,
        )
        assert api.scalar("SELECT COUNT(*) FROM ly_event") == n
        assert api.scalar("SELECT COUNT(*) FROM ly_order_message") == n
        assert (
            api.scalar("""SELECT COUNT(*) FROM ly_event e JOIN ly_order_message m ON m.event_id=e.id
            JOIN orders o ON o.id=e.order_id WHERE o.user_id=m.user_id AND m.order_id=e.order_id
            AND e.topic=m.event_type AND e.received_at IS NOT NULL""")
            == n
        )

    wait_for(lambda: ready(node))
    water = make_water(api, "mq-first-paid", 1)
    api.call(f"/orders/{water}/sandbox-pay", "demo_user", {})
    done(2)
    first = api.call("/work/inbox", "demo_user")
    assert [(x["event_type"], x["order_id"]) for x in first] == [
        ("payment.confirmed", water),
        ("order.created", water),
    ]
    assert not api.call("/work/inbox", "outside")
    passed("Paid order and notification delivery, owner-specific inbox")
    node.stop()
    api.call(
        f"/merchant/orders/{water}/ship",
        "demo_merchant",
        {"carrier_code": "sf", "tracking_no": "MQTEST0001"},
    )
    api.call(f"/orders/{water}/receive", "demo_user", {})
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM profitsharing_orders WHERE mode='mock' AND status='paid'"
        )
        == 0
    )
    actors = [f"mqbuyer_{i}" for i in range(USERS)]
    for actor in actors:
        api.account(actor)
    stock = api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,))

    def order(i):
        name = actors[i % USERS]
        payload = goods(api, f"mq-buy-goods-{i:05}", address="addr_" + name)
        oid = api.call("/orders", name, payload)["orders"][0]["id"]
        assert api.call("/orders", name, payload)["orders"][0]["id"] == oid
        assert api.call("/orders/" + oid + "/cancel", name, {})["status"] == "cancelled"
        return oid

    start = monotonic()
    with ThreadPoolExecutor(USERS) as pool:
        orders = list(pool.map(order, range(COUNT)))
    assert len(set(orders)) == COUNT
    wait_for(
        lambda: (
            api.scalar("SELECT COUNT(*) FROM ly_event WHERE last_error IS NOT NULL") > 0
        )
    )
    report.update(
        buyers=USERS, cancelled=COUNT, submit_seconds=round(monotonic() - start, 2)
    )
    expected = COUNT * 2 + 3
    pending = api.scalar(
        "SELECT COUNT(*) FROM ly_event WHERE state IN ('waiting','inflight')"
    )
    assert (
        pending == expected - 2
        and api.scalar("SELECT COUNT(*) FROM ly_order_message") == 2
    )
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,)) == stock
    report["outage_backlog"] = pending
    passed(
        "Broker stopped: 120 order requests, 120 idempotent replays and 120 cancellations, inventory restored"
    )
    # Simulate an interrupted publisher and consumer whose ownership leases have expired.
    # These journal rows belong exclusively to this disposable test database.
    for state in ("inflight", "processing"):
        api.query(
            """UPDATE ly_event SET state=%s,attempts=attempts+1,next_at=UNIX_TIMESTAMP()-1
            WHERE state='waiting' AND attempts=0 AND topic='order.cancelled' ORDER BY id DESC LIMIT 1""",
            (state,),
        )
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM ly_event WHERE state IN ('inflight','processing') AND next_at<UNIX_TIMESTAMP()"
        )
        >= 2
    )
    node.start()
    start = monotonic()
    done(expected)
    report["recovery_seconds"] = round(monotonic() - start, 2)
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM profitsharing_orders WHERE mode='mock' AND status='paid'"
        )
        == 1
    )
    assert (
        api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (water,)) == 1
    )
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM profitsharing_lines WHERE order_id=%s AND status='paid'",
            (water,),
        )
        > 0
    )
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM (SELECT event_key FROM ledgers GROUP BY event_key HAVING SUM(amount_cents)<>0) x"
        )
        == 0
    )
    assert api.scalar("SELECT COUNT(*) FROM ly_event WHERE attempts>1") > 0
    assert api.call("/work/inbox", "demo_user")[0]["event_type"] == "share.queued"
    assert len(api.call("/work/inbox", actors[0])) == 2 * COUNT // USERS
    assert not api.call("/work/inbox", "outside")
    passed(
        "Restart: MySQL journal and two simulated expired leases drained, one mock distribution, balanced ledger, no cross-user messages"
    )
    before = api.query("SELECT id,event_key,amount_cents FROM ledgers ORDER BY id")
    entries = api.query(
        "SELECT id,topic FROM ly_event WHERE order_id=%s ORDER BY id", (water,)
    )
    assert len(entries) == 3
    with closing(node.connect()) as c:
        ch = c.channel()
        ch.confirm_delivery()
        for _ in range(12):
            for number, topic in entries:
                ch.basic_publish(
                    exchange=EXCHANGE,
                    routing_key=topic,
                    body=str(number).encode("ascii"),
                    properties=pika.BasicProperties(
                        delivery_mode=2, content_type="text/plain"
                    ),
                    mandatory=True,
                )
    # Force another pair through the application after the duplicates.
    order(COUNT)
    done(expected + 2)
    state = queue_state(node)
    assert state["dead"] == state["ready"] == 0 and state["consumers"] > 0
    assert before == api.query(
        "SELECT id,event_key,amount_cents FROM ledgers ORDER BY id"
    )
    assert (
        api.scalar(
            "SELECT COUNT(*) FROM profitsharing_orders WHERE mode='mock' AND status='paid'"
        )
        == 1
    )
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,)) == stock
    assert api.scalar("SELECT COUNT(*) FROM ly_event WHERE state<>'done'") == 0
    counters = metrics(port)
    report.update(
        counters=counters,
        queue=state,
        completed=expected + 2,
        duplicate_deliveries=12 * len(entries),
    )
    assert (
        counters["consumed"] == expected + 2
        and counters["published"] >= expected + 2
        and counters["retry"] > 0
    ), counters
    passed(
        "36 duplicate AMQP deliveries, no repeat ledger entries or inbox inserts, live delivery after recovery"
    )
    # The default broker poll size and interval are unchanged. Include the time the
    # journal takes to empty after the last shopper action, not only API completion.
    highwater = api.scalar("SELECT MAX(id) FROM ly_event")
    start = monotonic()
    with ThreadPoolExecutor(USERS) as pool:
        online = list(pool.map(order, range(COUNT + 1, COUNT + 1 + ONLINE_ORDERS)))
    submitted = monotonic() - start
    outstanding = api.scalar(
        "SELECT COUNT(*) FROM ly_event WHERE id>%s AND state<>'done'", (highwater,)
    )
    assert len(set(online)) == ONLINE_ORDERS
    total = expected + 2 + ONLINE_ORDERS * 2
    done(total)
    seconds = monotonic() - start
    lag = api.scalar(
        "SELECT MAX(received_at-created_at) FROM ly_event WHERE id>%s", (highwater,)
    )
    assert (
        api.scalar(
            """SELECT COUNT(*) FROM (
        SELECT order_id FROM ly_event WHERE id>%s GROUP BY order_id
        HAVING COUNT(*)=2 AND SUM(topic='order.created')=1 AND SUM(topic='order.cancelled')=1
        ) t""",
            (highwater,),
        )
        == ONLINE_ORDERS
    )
    assert api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,)) == stock
    assert (
        api.scalar("SELECT COUNT(*) FROM orders WHERE status='cancelled'")
        == COUNT + ONLINE_ORDERS + 1
    )
    assert (
        api.scalar("""SELECT COUNT(*) FROM (
        SELECT i.order_id FROM inventory i JOIN orders o ON i.order_id=o.id
        WHERE o.status='cancelled' GROUP BY i.order_id HAVING COUNT(*)=2 AND SUM(i.delta)=0
        ) t""")
        == COUNT + ONLINE_ORDERS + 1
    )
    assert before == api.query(
        "SELECT id,event_key,amount_cents FROM ledgers ORDER BY id"
    )
    final = queue_state(node)
    assert final["ready"] == final["dead"] == 0 and final["consumers"] > 0
    counts = metrics(port)
    assert counts["published"] >= total and counts["consumed"] == total
    report.update(
        counters=counts,
        queue=final,
        completed=total,
        active_broker={
            "unique_orders": ONLINE_ORDERS,
            "http_requests": ONLINE_ORDERS * 3,
            "events": ONLINE_ORDERS * 2,
            "submit_seconds": round(submitted, 2),
            "pending_after_http": outstanding,
            "completion_seconds": round(seconds, 2),
            "max_lag_seconds": int(lag),
            "events_per_second": round(ONLINE_ORDERS * 2 / seconds, 2),
        },
    )
    passed(
        "1000 live events with 500 original checkouts, replays and cancellations, every inventory journal matched"
    )


def main():
    if not __debug__:
        raise RuntimeError("Assertions are required")
    report = {
        "passed": False,
        "cleaned": False,
        "sha256": hashlib.sha256(verify_test_build().read_bytes()).hexdigest(),
    }

    def save():
        REPORT.write_text(json.dumps(report, indent=2), encoding="utf8")

    save()
    try:
        with rabbit_node() as node:
            port = free_port()
            with application(
                broker_port=node.port,
                broker_password=node.password,
                mock_sharing=True,
                metrics_port=port,
                capacity=True,
            ) as api:
                exercise(api, node, port, report)
        report["cleaned"] = not node.base.exists() and not api.base.exists()
        assert report["cleaned"]
        report["passed"] = True
    finally:
        save()
    print("PASS isolated RabbitMQ acceptance", REPORT, flush=True)


if __name__ == "__main__":
    main()
