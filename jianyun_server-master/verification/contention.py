"""MySQL contention and correctness regressions. Uses only the disposable mall_test application."""
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor
import pymysql

from application import application
from business import goods


def isolated_connection(api):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    return pymysql.connect(host="127.0.0.1", port=int(api.env["MALL_MYSQL_PORT"]), user=api.env["MALL_MYSQL_USER"],
                           password=api.env["MALL_MYSQL_PASSWORD"], database="mall_test", autocommit=True, charset="utf8mb4")


def wait_for(api, predicate):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError("Expected a real lock wait in the disposable database")


def concurrent_catalog(api):
    # A stalled public page must leave room for a different city or page.
    path = "/catalog/products?page=1&page_size=1"
    expected = api.call(path)
    following = api.call("/catalog/products?page=2&page_size=1")
    assert len(expected["items"]) == 1 and following["items"][0]["id"] != expected["items"][0]["id"]
    def queued():
        return api.scalar("""SELECT COUNT(*) FROM performance_schema.metadata_locks
            WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='products'
            AND OBJECT_TYPE='TABLE' AND LOCK_STATUS='PENDING'""")
    n = 10
    start = threading.Barrier(n + 1)
    def browse():
        start.wait(5)
        return api.call(path)
    with ThreadPoolExecutor(n+1) as pool, isolated_connection(api) as gate, gate.cursor() as cur:
        cur.execute("LOCK TABLES products WRITE")
        try:
            callers = [pool.submit(browse) for _ in range(n)]
            start.wait(5)
            wait_for(api, lambda: queued() > 0)
            # Allow the ten HTTP requests to overlap at the deterministic MySQL gate.
            deadline = time.monotonic() + .4
            seen = 0
            while time.monotonic() < deadline and seen < n:
                seen = max(seen, queued())
                time.sleep(.015)
            other = pool.submit(api.call, "/catalog/products?page=2&page_size=1")
            wait_for(api, lambda: queued() > seen)
        finally:
            cur.execute("UNLOCK TABLES")
        assert all(f.result(6) == expected for f in callers)
        assert other.result(6) == following
    item = expected["items"][0]
    api.query("UPDATE products SET stock=stock+6 WHERE id=%s", (item["id"],))
    try:
        assert api.call(path)["items"][0]["stock"] == item["stock"] + 6, "stale stock retained after requests finished"
    finally:
        api.query("UPDATE products SET stock=stock-6 WHERE id=%s", (item["id"],))
    print("Overlapping identical public requests:", n, "blocked catalog queries:", seen, flush=True)
    assert seen == 1, "Identical overlapping requests unnecessarily occupy multiple database connections"


def stalled_cart(api):
    # A change of price while the cart is busy must roll back every side effect of the stale checkout.
    actor = "stalled_cart"
    api.account(actor)
    draft = goods(api, "stalled-cart-order", address="addr_"+actor)
    draft["from_cart"] = True
    api.query("INSERT INTO cart(user_id,product_id,quantity) VALUES(%s,%s,1)", (actor,api.goods))
    initial = api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,))
    price = api.scalar("SELECT price_cents FROM products WHERE id=%s", (api.goods,))
    snapshot = api.scalar("SELECT COUNT(*) FROM inventory")
    with ThreadPoolExecutor(1) as pool, isolated_connection(api) as gate, gate.cursor() as cur:
        gate.begin()
        cur.execute("SELECT quantity FROM cart WHERE user_id=%s AND product_id=%s FOR UPDATE", (actor,api.goods))
        assert cur.fetchone() == (1,)
        result = pool.submit(api.raw, "/orders", actor, draft)
        try:
            wait_for(api, lambda: api.scalar("""SELECT COUNT(*) FROM performance_schema.data_locks
                  WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='cart' AND LOCK_STATUS='WAITING'""") > 0)
            locked = api.scalar("""SELECT COUNT(*) FROM performance_schema.data_locks WHERE OBJECT_SCHEMA='mall_test'
                AND OBJECT_NAME='products' AND LOCK_TYPE='RECORD' AND LOCK_MODE LIKE 'X%%' AND LOCK_STATUS='GRANTED'""")
            print("Exclusive product locks while waiting on unrelated cart:", locked, flush=True)
            assert locked == 0, "A stalled cart is blocking other buyers of the same product"
            api.query("UPDATE products SET price_cents=price_cents+1 WHERE id=%s",(api.goods,))
        finally:
            gate.rollback()
        status, body, _ = result.result(6)
    assert status == 409 and body["error"]["code"] == "QUOTE_CHANGED", (status,body.get("error"))
    assert api.scalar("SELECT COUNT(*) FROM orders WHERE user_id=%s",(actor,)) == 0
    assert api.scalar("SELECT COUNT(*) FROM inventory") == snapshot
    assert api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,)) == initial
    assert api.scalar("SELECT quantity FROM cart WHERE user_id=%s AND product_id=%s",(actor,api.goods)) == 1
    order = api.call("/orders",actor,draft)
    assert order["total_cents"] == price+1 and api.call("/orders",actor,draft) == order
    api.call("/orders/"+order["orders"][0]["id"]+"/cancel",actor,{})
    assert api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,)) == initial
    api.query("UPDATE products SET price_cents=%s WHERE id=%s",(price,api.goods))



def independent_carts(api):
    # A blocked write must not hold a database-wide mutex across unrelated baskets.
    first, second = "basket_one", "basket_two"
    for user in (first, second):
        api.account(user)
    api.query("INSERT INTO cart(user_id,product_id,quantity) VALUES(%s,%s,1)", (first,api.goods))
    with ThreadPoolExecutor(10) as pool, isolated_connection(api) as gate, gate.cursor() as cur:
        gate.begin()
        cur.execute("SELECT quantity FROM cart WHERE user_id=%s AND product_id=%s FOR UPDATE", (first,api.goods))
        assert cur.fetchone() == (1,)
        one = pool.submit(api.call, "/cart/items", first, {"product_id":api.goods, "quantity":1})
        try:
            wait_for(api, lambda: api.scalar("""SELECT COUNT(*) FROM performance_schema.data_locks
                  WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='cart' AND LOCK_STATUS='WAITING'""") > 0)
            other = pool.submit(api.call, "/cart/items", second, {"product_id":api.other, "quantity":1})
            try:
                result = other.result(2)
                assert result["items"][0]["quantity"] == 1
            except TimeoutError:
                raise AssertionError("An unrelated buyer's cart was blocked by a different account")
        finally:
            gate.rollback()
        assert one.result(5)["items"][0]["quantity"] == 2
        many = [pool.submit(api.call, "/cart/items", first, {"product_id":api.goods, "quantity":1}) for _ in range(10)]
        for op in many: op.result(8)
        assert api.call("/cart", first)["items"][0]["quantity"] == 12, "concurrent additions lost quantity"
    api.call("/cart/items/"+api.goods, first, method="DELETE")
    api.call("/cart/items/"+api.other, second, method="DELETE")


def consistent_destination(api):
    # If a service-area lookup stalls, don't mix an obsolete address with the later store state.
    actor="moved_address"
    api.account(actor)
    address="addr_"+actor
    draft=goods(api, "changed-destination", address=address)
    with ThreadPoolExecutor(1) as pool, isolated_connection(api) as gate, gate.cursor() as cur:
        cur.execute("LOCK TABLES stores WRITE")
        try:
            checkout=pool.submit(api.raw,"/orders",actor,draft)
            wait_for(api,lambda: api.scalar("""SELECT COUNT(*) FROM performance_schema.metadata_locks
                 WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME='stores' AND LOCK_STATUS='PENDING'""") > 0)
            api.query("UPDATE addresses SET active=0 WHERE id=%s",(address,))
        finally:
            cur.execute("UNLOCK TABLES")
        status,payload,_=checkout.result(6)
    if status==200:
        api.call("/orders/"+payload["data"]["orders"][0]["id"]+"/cancel",actor,{})
        raise AssertionError("Checkout combined an inactive address with later delivery information")
    assert status==403 and payload["error"]["code"]=="ADDRESS", (status,payload.get("error"))
    assert api.scalar("SELECT COUNT(*) FROM orders WHERE user_id=%s",(actor,))==0
    api.query("UPDATE addresses SET active=1 WHERE id=%s",(address,))
    reply=api.call("/orders",actor,draft)["orders"][0]
    stored=json.loads(api.scalar("SELECT address FROM orders WHERE id=%s",(reply["id"],)))
    assert stored["id"]==address and set(stored)<=set(k[0] for k in api.query("DESCRIBE addresses"))
    api.call("/orders/"+reply["id"]+"/cancel",actor,{})


def cancellation_against_cart(api):
    # Queue a cancellation first and then an addition to the same buyer's basket. A cancellation
    # must not wait for a foreign key on users after it takes an exclusive lock on products.
    from application import lock_metrics
    actor = "cancel_then_cart"
    api.account(actor)
    draft = goods(api, "cart-cancel-sequence", address="addr_"+actor)
    initial = api.scalar("SELECT stock FROM products WHERE id=%s", (api.goods,))
    order = api.call("/orders",actor,draft)["orders"][0]
    before = lock_metrics(api)
    def waiting():
        return api.scalar("""SELECT COUNT(DISTINCT ENGINE_TRANSACTION_ID) FROM performance_schema.data_locks
            WHERE OBJECT_SCHEMA='mall_test' AND OBJECT_NAME IN ('products','users')
                AND LOCK_STATUS='WAITING' AND LOCK_TYPE='RECORD'""")
    with ThreadPoolExecutor(2) as pool, isolated_connection(api) as gate, gate.cursor() as cur:
        gate.begin()
        cur.execute("SELECT stock FROM products WHERE id=%s FOR UPDATE", (api.goods,))
        assert cur.fetchone() == (initial - 1,)
        try:
            cancel = pool.submit(api.raw, "/orders/"+order["id"]+"/cancel",actor,{})
            wait_for(api, lambda: waiting()==1)
            add = pool.submit(api.raw, "/cart/items",actor,{"product_id":api.goods, "quantity":1})
            wait_for(api, lambda: waiting()==2)
        finally:
            gate.rollback()
        cancelled, basket = cancel.result(8),add.result(8)
    after = lock_metrics(api)
    assert (cancelled[0],basket[0],after["innodb_deadlocks"]-before["innodb_deadlocks"]) == (200,200,0), (
        cancelled[0],basket[0],after["innodb_deadlocks"]-before["innodb_deadlocks"])
    assert after["innodb_timeouts"]==before["innodb_timeouts"]
    assert basket[1]["data"]["items"][0]["quantity"]==1
    assert api.scalar("SELECT quantity FROM cart WHERE user_id=%s AND product_id=%s",(actor,api.goods))==1
    assert api.scalar("SELECT status FROM orders WHERE id=%s",(order["id"],))=="cancelled"
    assert api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,))==initial


def mixed_carts(api):
    # Parallel cart edits, two sellers, opposite basket orders, cancellation and identical retries.
    users=["parallel_cart_"+str(i) for i in range(10)]
    for actor in users:
        api.account(actor)
    stock=api.query("SELECT id,stock FROM products ORDER BY id")
    def buy(actor,cycle):
        draft=goods(api, "mixed-"+str(cycle)+"-"+actor, address="addr_"+actor)
        draft["items"].append({"product_id":api.other,"quantity":1})
        if cycle%2: draft["items"].reverse()
        response=api.call("/orders",actor,draft)
        assert len(response["orders"])==2
        assert api.call("/orders",actor,draft)==response
        for order in response["orders"]:
            api.call("/orders/"+order["id"]+"/cancel",actor,{})
    with ThreadPoolExecutor(30) as pool:
        for step in range(4):
            tasks=[]
            for actor in users:
                tasks.append(pool.submit(buy,actor,step*2))
                tasks.append(pool.submit(api.call,"/cart/items",actor,{"product_id":api.goods,"quantity":1}))
                tasks.append(pool.submit(buy,actor,step*2+1))
            for op in tasks: op.result(20)
    assert api.query("SELECT id,stock FROM products ORDER BY id")==stock
    assert api.scalar("SELECT COUNT(*) FROM orders WHERE user_id LIKE 'parallel_cart_%%' AND status='cancelled'")==160


def check(api):
    failures = []
    for scenario in (concurrent_catalog,independent_carts,stalled_cart,consistent_destination,cancellation_against_cart,mixed_carts):
        try:
            scenario(api)
            print("PASS", scenario.__name__,flush=True)
        except AssertionError as error:
            failures.append((scenario.__name__, str(error)))
            print("FAIL", *failures[-1],flush=True)
    assert not failures, failures


if __name__ == "__main__":
    if not __debug__: raise RuntimeError("Assertions required")
    with application(capacity=True) as api:
        check(api)
