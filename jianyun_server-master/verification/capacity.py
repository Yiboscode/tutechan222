"""Closed-loop shopper cohorts, isolated local MySQL and test JAR only. No external URL or real billing."""
import asyncio
import json
import math
import re
import time
import sys
from collections import defaultdict, Counter
import aiohttp
from application import ROOT, application, lock_metrics

ARTIFACT = ROOT / "target" / "capacity.json"
STEPS = (50, 100, 200, 400, 600, 800, 1000)
ROUND = 4.0

def quantiles(values):
    ordered = sorted(values)
    return {f"p{q}_ms": round(ordered[math.ceil(len(ordered)*q/100)-1],2) for q in (50,95,99)}


def spike_trace():
    """Attach timestamps only to synchronized requests. Never retain headers, URLs or payloads."""
    trace = aiohttp.TraceConfig()
    def stamp(field):
        async def record(session, ctx, params):
            row = ctx.trace_request_ctx
            if row is not None:
                row[field] = time.perf_counter()
        return record

    trace.on_connection_queued_start.append(stamp("queued"))
    trace.on_connection_queued_end.append(stamp("dequeued"))
    trace.on_connection_create_start.append(stamp("connecting"))
    trace.on_connection_create_end.append(stamp("connected"))
    trace.on_connection_reuseconn.append(stamp("reused"))
    trace.on_request_headers_sent.append(stamp("sent"))
    return trace


def distribution(values):
    return dict(n=len(values), **quantiles(values)) if values else {"n": 0}


def timing_breakdown(rows, release):
    """Independent distributions, including only completed spans. Percentiles do not add."""
    def span(first, last):
        return distribution([1000 * (r[last] - r[first]) for r in rows if first in r and last in r])
    return dict(
        new_connections=sum("connected" in r for r in rows),
        reused_connections=sum("reused" in r for r in rows),
        dispatch=distribution([1000 * (r["started"] - release) for r in rows]),
        # Both connector stages are subsets of time_to_send, not extra server latency.
        connector_wait=span("queued", "dequeued"),
        tcp_connect=span("connecting", "connected"),
        time_to_send=span("started", "sent"),
        # Includes sending the request body, transport, server queueing and event-loop scheduling.
        response_headers=span("sent", "headers"),
        response_body=span("headers", "body"),
        json_decode=span("body", "decoded"),
    )


def order_durations(log, offset, expected):
    """RequestHeaders logs POST /orders, but not catalog GETs. Exclude the cancellation route."""
    values = []
    if offset is not None:
        try:
            with log.open("rb") as source:
                source.seek(offset)
                for line in source:
                    match = re.search(rb"mall_api method=POST route=/mall-api/orders status=\d+ duration_ms=(\d+)\b", line)
                    if match:
                        values.append(int(match[1]))
        except OSError:
            pass
    return dict(complete=len(values) == expected, **distribution(values))


def lock_delta(start, end):
    return {k:end[k]-v for k,v in start.items() if not k.endswith("_max")}


async def level(api, session, size, cycles, step, interval=ROUND):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    origin = api.origin + "/mall-api"
    timing, errors = defaultdict(list), Counter()
    active = peak = completed = 0
    clients = set()
    starting_orders = api.scalar("SELECT COUNT(*) FROM orders")
    stock = api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,))
    previous = lock_metrics(api)
    async def call(key, path, test, actor=None, body=None):
        nonlocal active,peak
        headers = {"Authorization":"Bearer "+api.tokens[actor]} if actor else {}
        t = time.perf_counter()
        active += 1
        peak = max(peak,active)
        try:
            async with session.request("POST" if body is not None else "GET",origin+path,
                    headers=headers,json=body,allow_redirects=False) as res:
                raw = await res.read()
                if res.status!=200:
                    reason=json.loads(raw).get("error",{}).get("code","other")
                    errors[f"{key}:HTTP{res.status}:{reason}"]+=1
                    return None
                data=json.loads(raw)["data"]
                if not test(data):
                    errors[key+":shape"]+=1
                    return None
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError, TypeError) as ex:
            errors[key+":"+type(ex).__name__]+=1
            return None
        finally:
            timing[key].append(1000*(time.perf_counter()-t))
            active-=1
    start = time.perf_counter()
    async def buyer(i):
        nonlocal completed
        actor=f"scale_{i}"
        # Deterministic staggering across four seconds. A slow user never floods the next round to catch up.
        await asyncio.sleep(i/size*interval)
        for tick in range(cycles):
            t=time.perf_counter()
            clients.add(i)
            take=(i+tick*3)%10
            await call("catalog","/catalog/products",lambda d:len(d["items"])>=2)
            if take < 6:
                await call("detail","/catalog/products/"+api.goods,lambda d:d["id"]==api.goods)
            elif take < 9:
                await call("history","/orders?page_size=5",lambda d:all(x["user_id"]==actor for x in d["items"]),actor)
            else:
                draft={"address_id":"addr_"+actor,"items":[{"product_id":api.goods,"quantity":1}],
                       "idempotency_key":f"cap-{step}-{tick}-{i}-order"}
                quote=await call("quote","/orders/settlement?kind=goods",
                    lambda d:d["total_cents"]==6800 and len(d["quote_hash"])==64,actor,draft)
                if quote:
                    draft["quote_hash"]=quote["quote_hash"]
                    result=await call("order","/orders",lambda d:len(d["orders"])==1 and d["total_cents"]==6800,actor,draft)
                    if result:
                        oid=result["orders"][0]["id"]
                        await call("repeat","/orders",lambda d:d["orders"][0]["id"]==oid,actor,draft)
                        cancelled=await call("cancel","/orders/"+oid+"/cancel",lambda d:d["status"]=="cancelled",actor,{})
                        if cancelled: completed+=1
            if tick+1 < cycles:
                await asyncio.sleep(max(0.1, interval-(time.perf_counter()-t)))
    await asyncio.gather(*(buyer(i) for i in range(size)))
    elapsed=time.perf_counter()-start
    now=lock_metrics(api)
    times=[v for a in timing.values() for v in a]
    report=dict(users=len(clients),seconds=round(elapsed,2),pace_seconds=interval,cycles_per_user=cycles,
        requests=len(times),rps=round(len(times)/elapsed,2),peak_inflight=peak,errors=dict(errors),
        completed_orders=completed,**quantiles(times),max_ms=round(max(times),2),
        calls={name:{"n":len(v),**quantiles(v)} for name,v in timing.items()},
        locks={k:now[k]-v for k,v in previous.items() if not k.endswith("_max")})
    report["consistent"]=(
        api.scalar("SELECT COUNT(*) FROM orders")-starting_orders==completed
        and api.scalar("SELECT stock FROM products WHERE id=%s",(api.goods,))==stock
        and api.scalar("SELECT COUNT(*) FROM orders WHERE LEFT(user_id,6)='scale_' AND status<>'cancelled'")==0
        and api.scalar("""SELECT COUNT(*) FROM (SELECT o.id FROM orders o LEFT JOIN inventory i ON o.id=i.order_id
               WHERE LEFT(o.user_id,6)='scale_' GROUP BY o.id HAVING COUNT(i.order_id)<>2 OR SUM(i.delta)<>0) failed""")==0)
    report["within_budget"]=(not errors and report["consistent"] and completed==size*cycles//10
        and report["p95_ms"]<500 and report["p99_ms"]<1000
        and not report["locks"]["innodb_deadlocks"] and not report["locks"]["innodb_timeouts"])
    return report

async def spike(api, session, n):
    # Synchronized limited-stock campaign. 409 OUT_OF_STOCK is a correct outcome, other errors are not.
    from business import goods
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    origin=api.origin+"/mall-api"
    units=n//5
    api.query("UPDATE products SET stock=%s WHERE id=%s",(units,api.other))
    trace_rows = [{} for _ in range(n)]
    log = api.base / "java.log"
    try:
        offset = log.stat().st_size
    except OSError:
        offset = None
    start=asyncio.Event()
    t0=time.perf_counter()
    async def submit(i):
        actor=f"scale_{i}"
        headers={"Authorization":"Bearer "+api.tokens[actor]}
        draft=goods(api,f"campaign-{n}-{i}-order",1,api.other,"addr_"+actor)
        row = trace_rows[i]
        await start.wait()
        row["started"] = time.perf_counter()
        try:
            async with session.post(origin+"/orders",headers=headers,json=draft,allow_redirects=False,
                                    trace_request_ctx=row) as res:
                row["headers"] = time.perf_counter()
                await res.read()
                row["body"] = time.perf_counter()
                data=await res.json()
                row["decoded"] = time.perf_counter()
                ms=1000*(row["decoded"]-t0)
                if res.status==200:
                    return ("reserved",ms,data["data"]["orders"][0]["id"],actor)
                return (str(res.status)+":"+data.get("error",{}).get("code","unknown"),ms,"",actor)
        except (aiohttp.ClientError,asyncio.TimeoutError, ValueError,KeyError) as exc:
            return (type(exc).__name__,1000*(time.perf_counter()-t0),"",actor)
    before=lock_metrics(api)
    batch=[asyncio.create_task(submit(i)) for i in range(n)]
    await asyncio.sleep(0)
    t0=time.perf_counter()
    start.set()
    results=await asyncio.gather(*batch)
    submitted = lock_metrics(api)
    times=[r[1] for r in results]
    counts=Counter(r[0] for r in results)
    won={row[2]:row[3] for row in results if row[2]}
    consistent=counts=={"reserved":units,"409:OUT_OF_STOCK":n-units} and len(won)==units
    consistent=consistent and api.scalar("SELECT stock FROM products WHERE id=%s",(api.other,))==0
    for key,actor in won.items():
        api.call("/orders/"+key+"/cancel",actor,{})
    consistent=consistent and api.scalar("SELECT stock FROM products WHERE id=%s",(api.other,))==units
    consistent=consistent and api.scalar("""SELECT COUNT(*) FROM (SELECT o.id FROM orders o LEFT JOIN inventory i ON o.id=i.order_id
         WHERE LEFT(o.user_id,6)='scale_' GROUP BY o.id HAVING COUNT(i.order_id)<>2 OR SUM(i.delta)<>0) failed""")==0
    after=lock_metrics(api)
    report=dict(batch=n,units=units,outcomes=dict(counts),consistent=consistent,**quantiles(times),last_ms=round(max(times),2),
        locks=lock_delta(before,after), submit_locks=lock_delta(before,submitted),
        cancel_locks=lock_delta(submitted,after), stages=timing_breakdown(trace_rows,t0),
        java_handler=order_durations(log,offset,n))
    report["within_budget"]=consistent and report["p95_ms"]<500 and report["p99_ms"]<1000
    return report


async def synchronized_reads(api, session, n):
    """A barrier releases the whole cohort at once, with no stagger or think time."""
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
    start=asyncio.Event()
    url=api.origin+"/mall-api/catalog/products"
    t0=time.perf_counter()
    before=lock_metrics(api)
    trace_rows = [{} for _ in range(n)]
    async def one(row):
        await start.wait()
        row["started"] = time.perf_counter()
        try:
            async with session.get(url,allow_redirects=False,trace_request_ctx=row) as response:
                row["headers"] = time.perf_counter()
                await response.read()
                row["body"] = time.perf_counter()
                data=await response.json()
                row["decoded"] = time.perf_counter()
                outcome="loaded" if response.status==200 and len(data["data"]["items"])>=2 else str(response.status)
        except (aiohttp.ClientError,asyncio.TimeoutError,KeyError,ValueError,TypeError) as error:
            outcome=type(error).__name__
        return outcome,1000*(time.perf_counter()-t0)
    batch=[asyncio.create_task(one(row)) for row in trace_rows]
    await asyncio.sleep(0)
    t0=time.perf_counter()
    start.set()
    rows=await asyncio.gather(*batch)
    times=[r[1] for r in rows]
    counts=Counter(r[0] for r in rows)
    after=lock_metrics(api)
    report=dict(batch=n,outcomes=dict(counts),consistent=counts=={"loaded":n},**quantiles(times),
                last_ms=round(max(times),2),locks=lock_delta(before,after),stages=timing_breakdown(trace_rows,t0),
                java_handler={"n":0,"complete":False,"reason":"GET catalog is not logged by RequestHeaders"})
    report["within_budget"]=report["consistent"] and report["p95_ms"]<500 and report["p99_ms"]<1000
    return report


async def envelope(api, full_spikes=False):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
    # Characterization, not an acceptance gate. Stop after the first failed latency budget per workload.
    for i in range(1000): api.account(f"scale_{i}")
    # Isolate throughput from inventory exhaustion. Scarcity is tested separately on the other SKU.
    api.query("UPDATE products SET stock=10000 WHERE id=%s",(api.goods,))
    output={"read":[],"campaign":[]} if full_spikes else {"dense":[],"campaign":[]}
    artifact=ARTIFACT.with_name('capacity-spikes.json' if full_spikes else 'capacity-limits.json')
    def save(key,record):
        output[key].append(record)
        print(key,json.dumps({k:v for k,v in record.items() if k!="calls"}),flush=True)
        artifact.write_text(json.dumps(output,indent=2),encoding="utf8")
        assert record["consistent"] and not record["locks"]["innodb_deadlocks"] and not record["locks"]["innodb_timeouts"]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12), trace_configs=[spike_trace()],
            connector=aiohttp.TCPConnector(limit=1000),cookie_jar=aiohttp.DummyCookieJar(),trust_env=False) as client:
        if full_spikes:
            # Warm the process and pooled connections. Time includes client queueing and database work.
            for n in STEPS:
                save("read",await synchronized_reads(api,client,n))
            for n in STEPS:
                save("campaign",await spike(api,client,n))
            api.passed("Synchronized waves up to 1000 local callers checked for errors and overselling. Inspect latency separately.")
            return
        for n in STEPS:
            row=await spike(api,client,n)
            save("campaign",row)
            if not row["within_budget"]: break
        for index,interval in enumerate((3.0,2.0,1.5,1.0,0.75,0.5)):
            row=await level(api,client,1000,10,index,interval)
            save("dense",row)
            if not row["within_budget"]: break
    api.passed("Capacity characterization recorded the full latency distribution and checked every inventory transition")


async def run(api, quick=False):
    sizes=(50,) if quick else STEPS
    assert api.scalar("SELECT DATABASE()")=="mall_test"
    for i in range(max(sizes)): api.account(f"scale_{i}")
    print("Prepared",len(range(max(sizes))),"distinct synthetic buyers",flush=True)
    results=[]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8),
          connector=aiohttp.TCPConnector(limit=max(sizes)),cookie_jar=aiohttp.DummyCookieJar(),
          trust_env=False) as client:
        for step,n in enumerate(sizes):
            result=await level(api,client,n,2 if quick else 10,step)
            results.append(result)
            report=ARTIFACT.with_name("capacity-smoke.json") if quick else ARTIFACT
            report.write_text(json.dumps(results,indent=2),encoding="utf8")
            print(json.dumps(result),flush=True)
            if not result["within_budget"]: break
    assert len(sizes)==len(results) and all(row["within_budget"] for row in results)
    api.passed(f"Shopper cohorts up to {max(sizes)} independent users including retry, cancellation and full ledger checks")

if __name__=="__main__":
    if not __debug__: raise RuntimeError("Assertions required")
    with application(capacity=True) as api:
        if "--spikes" in sys.argv or "--limits" in sys.argv:
            asyncio.run(envelope(api,full_spikes="--spikes" in sys.argv))
        else:
            asyncio.run(run(api,"--quick" in sys.argv))
