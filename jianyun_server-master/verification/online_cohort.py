"""20,000 distinct active buyers, not 20,000 simultaneous submissions.
Each actor verifies its own identity, then takes a paced action in each of two rounds.
No target configuration: only the throwaway local application fixture can be used.
"""
import asyncio
from collections import Counter, defaultdict
from time import perf_counter
from urllib.parse import quote

import aiohttp
import psutil
from application import lock_metrics
from capacity import quantiles
from city_load import basket, consistent
from regional_catalog import seed, PER_CITY

COUNT = 20_000



def prepare(api):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    seed(api)
    with api.db.cursor() as db:
        db.executemany("INSERT INTO communities(id,city_id,name) VALUES (%s,%s,%s)",
                       [(f"block{i:02}", f"region{i:02}", f"模拟社区{i:02}") for i in range(99)])
    # Retain the same synthetic account and address factory used by the city tests.
    for first in range(0, COUNT, 500):
        api.db.begin()
        for i in range(first, first+500):
            api.account(f"citybuyer_{i}", city=f"region{i%99:02}")
        api.db.commit()
    api.query("""UPDATE addresses a JOIN users u ON a.user_id=u.id SET a.city_id=u.city_id,
                 a.community_id=CONCAT('block',RIGHT(u.city_id,2)) WHERE LEFT(u.id,10)='citybuyer_'""")
    assert live_users(api)==COUNT
    print("Prepared 20,000 synthetic buyer sessions", flush=True)


def live_users(api):
    return api.scalar("""SELECT COUNT(DISTINCT user_id) FROM sessions
        WHERE LEFT(user_id,10)='citybuyer_' AND expires_at > UNIX_TIMESTAMP()""")


async def warmup(api):
    """A read-only warm-up. Fail on any error, and measure all 20k identities again afterwards."""
    assert api.origin==f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
    base=api.origin+"/mall-api"
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=32),trust_env=False,
            cookie_jar=aiohttp.DummyCookieJar(),timeout=aiohttp.ClientTimeout(total=15)) as client:
        async def read(i):
            actor=f"citybuyer_{i}"
            city,items,_=basket(i)
            url=["/auth/me","/catalog/products/"+items[0],"/orders?page_size=5",
                 "/catalog/products?city_id="+city+"&page_size=10"][i%4]
            if i%20==3:
                url+="&q="+quote("地方特产")
            async with client.get(base+url,headers={"Authorization":"Bearer "+api.tokens[actor]},allow_redirects=False) as r:
                assert r.status==200, r.status
                data=(await r.json())["data"]
                assert [data.get("user",{}).get("id")==actor, data.get("id")==items[0],
                        data.get("items")==[], data.get("total")==PER_CITY][i%4]
        start=perf_counter()
        for i in range(0,4000,10):
            await asyncio.gather(*(read(i+j) for j in range(10)))
            await asyncio.sleep(max(0,start+(i+10)/200-perf_counter()))
        print("Read warmup passed",flush=True)
        return dict(reads=4000,seconds=round(perf_counter()-start,2))


async def exercise(api,seconds=40):
    assert api.origin==f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
    base = api.origin + "/mall-api"
    errors, calls, samples = Counter(), defaultdict(list), []
    assert seconds in (40,60,90)
    prior=api.scalar("SELECT COUNT(DISTINCT checkout_id) FROM orders WHERE LEFT(user_id,10)='citybuyer_'")
    active = peak = orders = 0
    waves=[]
    buyers = set()
    completed = [0,0,0]
    drift = []
    previous = lock_metrics(api)
    async def monitor():
        psutil.cpu_percent()
        while True:
            await asyncio.sleep(2)
            samples.append([psutil.cpu_percent(), psutil.virtual_memory().available//2**20])
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=256), trust_env=False,
            cookie_jar=aiohttp.DummyCookieJar(), timeout=aiohttp.ClientTimeout(total=10)) as client:
        async def request(actor, key, path, check, body=None):
            nonlocal active,peak
            t=perf_counter()
            active+=1
            peak=max(peak,active)
            try:
                async with client.request("GET" if body is None else "POST",base+path,
                        headers={"Authorization":"Bearer "+api.tokens[actor]},
                        json=body, allow_redirects=False) as res:
                    response=await res.json()
                    if res.status != 200:
                        errors[key+":"+str(res.status)]+=1
                    elif not check(response["data"]):
                        errors[key+":wrong_data"]+=1
                    else:
                        return response["data"]
            except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, ValueError, TypeError) as e:
                errors[key+":"+type(e).__name__]+=1
            finally:
                calls[key].append((perf_counter()-t)*1000)
                active-=1
            return None

        async def buyer(i,tick,due):
            nonlocal orders
            drift.append(max(0,(perf_counter()-due)*1000))
            actor=f"citybuyer_{i}"
            city, products, amount=basket(i)
            if tick==0:
                if await request(actor,"identity","/auth/me",lambda d:d["user"]["id"]==actor):
                    buyers.add(i)
                    completed[tick]+=1
                return
            # Coprime multiplier spreads actions and both basket sizes across all regions.
            action=(i*37+tick*29)%200
            if action < 2:
                data={"address_id":"addr_"+actor,"idempotency_key":f"online-{prior}-{seconds}-{tick}-{i}-commit",
                      "items":[{"product_id":pid,"quantity":1} for pid in products]}
                quote_data=await request(actor,"quote","/orders/settlement?kind=goods",
                    lambda d:d["total_cents"]==amount and len(d["quote_hash"])==64,data)
                if not quote_data:return
                data["quote_hash"]=quote_data["quote_hash"]
                result=await request(actor,"order","/orders",lambda d:d["total_cents"]==amount and
                    len(d["orders"])==len(products) and all(o["user_id"]==actor and o["city_id"]==city for o in d["orders"])
                    and sorted(o["items"][0]["product_id"] for o in d["orders"])==sorted(products),data)
                if not result:return
                replay=await request(actor,"replay","/orders",lambda d:d==result,data)
                cancelled=[await request(actor,"cancel","/orders/"+o["id"]+"/cancel",
                            lambda d:d["id"]==o["id"] and d["status"]=="cancelled",{}) for o in result["orders"]]
                if not replay or not all(cancelled):return
                orders+=1
            elif action<12:
                if not await request(actor,"search","/catalog/products?city_id="+city+"&page_size=5&q="+quote("地方特产"),
                    lambda d:d["total"]==PER_CITY and len(d["items"])==5 and all(p["city_id"]==city for p in d["items"])):return
            elif action<72:
                if not await request(actor,"history","/orders?page_size=5",
                    lambda d:all(o["user_id"]==actor for o in d["items"])):return
            elif action<120:
                if not await request(actor,"detail","/catalog/products/"+products[0],lambda d:d["id"]==products[0]):return
            else:
                if not await request(actor,"browse","/catalog/products?city_id="+city+"&page_size=10",
                        lambda d:d["total"]==PER_CITY and len(d["items"])==10 and all(p["city_id"]==city for p in d["items"])):return
            completed[tick]+=1

        watch=asyncio.create_task(monitor())
        start=perf_counter()
        try:
            for tick in range(3):
                phase=perf_counter()
                initial={k:len(v) for k,v in calls.items()}
                batch=set()
                for i in range(COUNT):
                    due=phase+seconds*i/COUNT
                    if due>perf_counter():
                        await asyncio.sleep(due-perf_counter())
                    batch.add(asyncio.create_task(buyer(i,tick,due)))
                    if len(batch)>=800:
                        done,batch=await asyncio.wait(batch,return_when=asyncio.FIRST_COMPLETED)
                        for task in done:task.result()
                await asyncio.gather(*batch)
                latency=[ms for k,v in calls.items() for ms in v[initial.get(k,0):]]
                waves.append(dict(seconds=round(perf_counter()-phase,2),requests=len(latency),**quantiles(latency)))
                print("Wave",tick+1,completed,waves[-1],dict(errors),flush=True)
                if sum(errors.values())>COUNT//10:break
        finally:
            watch.cancel()
            await asyncio.gather(watch,return_exceptions=True)
    elapsed=perf_counter()-start
    after=lock_metrics(api)
    timers=[ms for values in calls.values() for ms in values]
    report=dict(users=COUNT, identities_verified=len(buyers), active_at_end=live_users(api),
        completed_per_wave=completed, pace_seconds=seconds, seconds=round(elapsed,2), orders=orders,
        requests=len(timers),rps=round(len(timers)/elapsed,2), peak_client_inflight=peak, errors=dict(errors),
        **quantiles(timers),max_ms=round(max(timers),2),schedule_lag=quantiles(drift),
        host_mean_cpu=round(sum(s[0] for s in samples)/max(1,len(samples)),1),
        host_min_available_mib=min((s[1] for s in samples),default=None),
        calls={k:dict(n=len(vals),**quantiles(vals)) for k,vals in calls.items()},
        locks={k:after[k]-v for k,v in previous.items() if not k.endswith("_max")},**consistent(api,prior+orders),prior_checkouts=prior,waves=waves)
    report["within_budget"]=(not errors and orders==400 and report["consistent"] and
        completed==[COUNT]*3 and len(buyers)==report["active_at_end"]==COUNT and
        not report["locks"]["innodb_deadlocks"] and not report["locks"]["innodb_timeouts"] and
        elapsed<seconds*3*1.1 and report["schedule_lag"]["p99_ms"]<1000 and
        all(c["p95_ms"]<500 and c["p99_ms"]<1000 for c in report["calls"].values()))
    print(report,flush=True)
    return report
