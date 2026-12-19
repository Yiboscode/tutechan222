"""End-to-end city catalog and mixed-seller checkout load. Only the disposable local test instance."""
import asyncio
from collections import Counter, defaultdict
import json
import time

import aiohttp

from application import ROOT, application, lock_metrics, storage_metrics, storage_delta
from capacity import quantiles
from regional_catalog import seed, PER_CITY

OUTPUT = ROOT / "target" / "city-journeys.json"
COHORTS = (100, 500, 1000, 2000)
INTERVAL = 4.0


def prepare(api, count):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    seed(api)
    with api.db.cursor() as db:
        db.executemany("INSERT INTO communities(id,city_id,name) VALUES (%s,%s,%s)",
                       [(f"block{i:02}", f"region{i:02}", f"模拟社区{i:02}") for i in range(99)])
    for i in range(count):
        actor = f"citybuyer_{i}"
        api.account(actor, city=f"region{i%99:02}")
        api.query("UPDATE addresses SET city_id=%s,community_id=%s WHERE user_id=%s",
                  (f"region{i%99:02}", f"block{i%99:02}", actor))
    print(f"Ready: {count} different shoppers, 99 active cities, 1 inactive city", flush=True)


def basket(i):
    city = i % 99
    first = (i // 99 + city) % 9
    ids = [city * 10 + first]
    if i % 2 == 0:
        ids.append(city * 10 + (first + 1) % 9)
    number = (i * 17) % 90
    products = [f"regional_seller{s:03}_{number:02}" for s in ids]
    return f"region{city:02}", products, (1888 + number) * len(products)


def consistent(api, orders):
    data = api.query("""SELECT COUNT(*), COUNT(DISTINCT city_id), COUNT(DISTINCT merchant_id),
                         SUM(status <> 'cancelled'), COUNT(DISTINCT checkout_id)
                         FROM orders WHERE LEFT(user_id,10)='citybuyer_'""")[0]
    wrong = api.scalar("""SELECT COUNT(*) FROM (SELECT o.id FROM orders o
              LEFT JOIN inventory i ON i.order_id=o.id
              LEFT JOIN products p ON p.id=i.product_id
              WHERE LEFT(o.user_id,10)='citybuyer_'
              GROUP BY o.id HAVING COUNT(i.order_id)<>2 OR SUM(i.delta)<>0 OR MIN(i.delta)<>-1
                 OR SUM(o.city_id<>p.city_id OR o.merchant_id<>p.merchant_id OR o.total_cents<>p.price_cents)>0) err""")
    moved = api.scalar("SELECT COUNT(*) FROM products WHERE LEFT(id,9)='regional_' AND stock<>100")
    return dict(suborders=data[0], cities=data[1], merchants=data[2], checkouts=data[4],
                mismatched_ledger=wrong, changed_stock=moved,
                consistent=data[0] == orders * 3 // 2 and data[4] == orders and data[1] == 99
                    and data[3] == wrong == moved == 0)


async def level(api, client, size, total):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    times, failures = defaultdict(list), Counter()
    live = peak = 0
    before = lock_metrics(api)
    storage = storage_metrics(api)
    started = time.perf_counter()

    async def call(label, path, valid, actor=None, body=None):
        nonlocal live, peak
        headers = {"Authorization": "Bearer "+api.tokens[actor]} if actor else {}
        t = time.perf_counter()
        live += 1
        peak = max(peak, live)
        try:
            async with client.request("POST" if body is not None else "GET", api.origin+"/mall-api"+path,
                                      headers=headers, json=body, allow_redirects=False) as response:
                payload = await response.json()
                if response.status != 200:
                    failures[f"{label}:{response.status}:"+payload.get("error", {}).get("code","unknown")] += 1
                elif valid(payload["data"]):
                    return payload["data"]
                else:
                    failures[label+":unexpected"] += 1
        except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, KeyError, IndexError) as ex:
            failures[label+":"+type(ex).__name__] += 1
        finally:
            times[label].append((time.perf_counter()-t)*1000)
            live -= 1

    async def visit(i):
        actor = f"citybuyer_{i}"
        city, products, amount = basket(i)
        await asyncio.sleep(i * INTERVAL / size)
        for tick in range(10):
            t = time.perf_counter()
            await call("catalog", f"/catalog/products?city_id={city}&page={1+(tick+i)%4}",
                       lambda d: d["total"] == PER_CITY and len(d["items"]) == 20
                       and all(p["city_id"] == city and p["status"] == "approved" for p in d["items"]))
            phase = (i+tick*3) % 10
            if phase < 6:
                await call("detail", "/catalog/products/"+products[0],
                           lambda d: d["id"] == products[0] and d["city_id"] == city)
            elif phase < 9:
                await call("history", "/orders?page_size=5",
                           lambda d: all(o["user_id"] == actor and o["city_id"] == city for o in d["items"]), actor)
            else:
                payload = {"address_id":"addr_"+actor, "idempotency_key":f"city-{size}-{i}-order",
                           "items":[{"product_id":p, "quantity":1} for p in products]}
                quote = await call("quote", "/orders/settlement?kind=goods",
                                   lambda d: d["total_cents"] == amount and len(d["quote_hash"]) == 64, actor, payload)
                if not quote:
                    return
                payload["quote_hash"] = quote["quote_hash"]
                result = await call("order", "/orders",
                                    lambda d: d["total_cents"] == amount and len(d["orders"]) == len(products)
                                    and sorted(o["items"][0]["product_id"] for o in d["orders"]) == sorted(products)
                                    and all(o["city_id"] == city and o["user_id"] == actor for o in d["orders"]),
                                    actor, payload)
                if not result:
                    return
                await call("replay", "/orders", lambda d: d == result, actor, payload)
                for order in result["orders"]:
                    await call("cancel", "/orders/"+order["id"]+"/cancel",
                               lambda d: d["id"] == order["id"] and d["status"] == "cancelled", actor, {})
            if tick < 9:
                await asyncio.sleep(max(.1, INTERVAL-(time.perf_counter()-t)))

    await asyncio.gather(*(visit(i) for i in range(size)))
    seconds = time.perf_counter()-started
    after = lock_metrics(api)
    values = [ms for timings in times.values() for ms in timings]
    record = dict(users=size, interval_s=INTERVAL, seconds=round(seconds,2),
                  requests=len(values), rps=round(len(values)/seconds,2), peak_inflight=peak,
                  checkouts=size, suborders=size*3//2, errors=dict(failures), **quantiles(values),
                  calls={op:dict(n=len(v), **quantiles(v)) for op,v in times.items()},
                  locks={k:after[k]-v for k,v in before.items() if not k.endswith("_max")},
                  storage=storage_delta(api,storage), cumulative=consistent(api,total+size))
    record["correct"] = (not failures and len(values) == size*47//2 and record["cumulative"]["consistent"]
                         and record["locks"]["innodb_deadlocks"] == record["locks"]["innodb_timeouts"] == 0)
    record["within_budget"] = (record["correct"] and seconds <= 44 and record["p95_ms"] < 500
                               and record["p99_ms"] < 1000 and all(v["p95_ms"] < 500 and v["p99_ms"] < 1000
                                                                 for v in record["calls"].values()))
    return record


async def cohorts(api, *, require_baseline=True):
    results, total = [], 0
    async with aiohttp.ClientSession(trust_env=False, connector=aiohttp.TCPConnector(limit=1000),
                                     cookie_jar=aiohttp.DummyCookieJar(), timeout=aiohttp.ClientTimeout(total=12)) as client:
        for size in COHORTS:
            result = await level(api,client,size,total)
            results.append(result)
            OUTPUT.write_text(json.dumps(results,indent=2),encoding="utf8")
            print(json.dumps(result),flush=True)
            assert result["correct"], result
            total += size
            if not result["within_budget"]:
                break
    if require_baseline:
        assert results[0]["within_budget"], "Baseline exceeded latency or pacing budget"
    api.passed("Cross-city catalog, quotes, mixed sellers, identical retries, cancellations and inventory ledger checked")


async def run(api):
    prepare(api,max(COHORTS))
    await cohorts(api)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with application(capacity=True) as api:
        asyncio.run(run(api))
