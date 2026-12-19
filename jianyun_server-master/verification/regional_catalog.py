"""Measure the test JAR with a large, disposable multi-city catalog. Never accepts a target URL."""
import asyncio
from collections import Counter
import json
import time
import aiohttp
from application import ROOT, application
from capacity import quantiles

PER_SELLER = 90
PER_CITY = 9 * PER_SELLER
TOTAL = 99 * PER_CITY + 2  # two on-sale seed goods
OUT = ROOT / "target" / "regional-catalog.json"


def seed(api):
    assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()") == "mall_test"
    assert api.call("/catalog/products")["total"] == 2
    with api.db.cursor() as db:
        db.executemany("INSERT INTO cities(id,name,active) VALUES (%s,%s,%s)",
                       [(f"region{i:02}", f"模拟城{i:02}", int(i < 99)) for i in range(100)])
        db.executemany("INSERT INTO merchants(id,name,city_id,status) VALUES (%s,%s,%s,%s)",
                       [(f"seller{i:03}", f"合作社{i:03}", f"region{i//10:02}",
                         "pending" if i % 10 == 9 else "approved") for i in range(1000)])
        # Distinct merchants, tied timestamps, pending products, water and inactive cities are intentional.
        for batch in range(100):
            db.execute("""INSERT INTO products(id,name,city_id,merchant_id,category,kind,price_cents,
                            stock,status,created_at,updated_at,description)
                WITH RECURSIVE seq AS (SELECT 0 n UNION ALL SELECT n+1 FROM seq WHERE n<99)
                SELECT CONCAT('regional_',m.id,'_',LPAD(n,2,'0')),
                       CONCAT('地方特产 ',m.id,' 第',n,'款'),m.city_id,m.id,CONCAT('type',MOD(n,10)),
                       IF(n>=95,'water','goods'),1888+n,100,IF(n>=90 AND n<95,'pending','approved'),
                       4102444800000+n,4102444800000+n,REPEAT('独立模拟的产地与包装说明。',8)
                FROM merchants m CROSS JOIN seq WHERE m.city_id=%s""", (f"region{batch:02}",))
            assert db.rowcount == 1000
    api.db.commit()
    assert api.scalar("SELECT COUNT(*) FROM products WHERE id LIKE 'regional%%'") == 100000
    api.query("ANALYZE TABLE products,merchants,cities")
    print("Prepared 100 cities, 1000 sellers and 100000 product rows", flush=True)


def inspect_catalog(api):
    url="/catalog/products"
    assert not api.call(url+"?city_id=region99")["total"]
    assert api.call(url+"?city_id=region13&category=type0")["total"] == 81
    home=api.call(url)
    assert home["total"]==TOTAL and len(home["items"])==20
    assert home["items"][0]["id"]=="regional_seller000_89"
    assert api.call(url+"?page=2")["items"][0]["id"]=="regional_seller022_89"
    sample=api.call(url+"?city_id=region00")
    assert sample["total"]==PER_CITY and all(x["city_id"]=="region00" for x in sample["items"])
    api.query("UPDATE merchants SET status='pending' WHERE id='seller000'")
    hidden=api.call(url)
    assert hidden["total"]==TOTAL-PER_SELLER and hidden["items"][0]["merchant_id"]=="seller001"
    api.query("UPDATE merchants SET status='approved' WHERE id='seller000'")
    api.query("UPDATE cities SET active=0 WHERE id='region00'")
    assert api.call(url)["total"]==TOTAL-PER_CITY
    api.query("UPDATE cities SET active=1 WHERE id='region00'")
    api.query("UPDATE products SET stock=0,price_cents=899 WHERE id='regional_seller000_89'")
    first=api.call(url)["items"][0]
    assert first["stock"]==0 and first["price_cents"]==899
    api.query("UPDATE products SET status='pending' WHERE id='regional_seller000_89'")
    assert api.call(url)["total"]==TOTAL-1
    api.query("UPDATE products SET status='approved' WHERE id='regional_seller000_89'")
    # A legacy category longer than the current merchant form permits must never collide by prefix.
    api.query("UPDATE products SET category=%s WHERE id='regional_seller000_89'", ("Z"*101,))
    assert api.call(url+"?category="+"Z"*101)["total"]==1
    assert api.call(url+"?category="+"Z"*100)["total"]==0
    api.query("UPDATE products SET category='type9' WHERE id='regional_seller000_89'")
    api.passed("Regional visibility, stable tied pages, price, stock, seller, product and city state transitions")


async def wave(session,api,group,n,round_number):
    go=asyncio.Event()
    async def visit(i):
        city=f"region{(i*7+round_number)%99:02}" if group=="cities" else ""
        category="type"+str((i+round_number)%10) if group=="categories" else ""
        page=(i%4)+1 if group=="cities" else 1
        url=api.origin+"/mall-api/catalog/products?city_id="+city+"&page="+str(page)+"&category="+category
        await go.wait()
        try:
            async with session.get(url,allow_redirects=False) as req:
                body=await req.json()
                if req.status!=200:
                    status=str(req.status)+":"+body.get("error",{}).get("code","?")
                else:
                    rows=body["data"]["items"]
                    expected=PER_CITY if city else (TOTAL-2)//10 if category else TOTAL
                    ok=body["data"]["total"]==expected and len(rows)==20
                    ok=ok and all(p["status"]=="approved" and p["kind"]=="goods"
                            and p["city_id"]!="region99" and not p["merchant_id"].endswith("9")
                            and (not category or p["category"]==category) and (not city or p["city_id"]==city) for p in rows)
                    status="ok" if ok else "wrong page"
        except (TimeoutError, aiohttp.ClientError, ValueError,KeyError) as error:
            status=type(error).__name__
        return status,1000*(time.perf_counter()-start)
    tasks=[asyncio.create_task(visit(i)) for i in range(n)]
    await asyncio.sleep(0)
    start=time.perf_counter()
    go.set()
    return await asyncio.gather(*tasks)


async def run(api):
    assert api.scalar("""SELECT COUNT(DISTINCT index_name) FROM information_schema.statistics
        WHERE table_schema=DATABASE() AND table_name='products' AND is_visible='YES'
        AND index_name IN ('ly_goods_count','ly_goods_newest','ly_goods_city','ly_goods_type')""")==4, "Catalog indexes are missing"
    seed(api)
    inspect_catalog(api)
    output=dict(cities=100,merchants=1000,added_products=100000,visible_goods=TOTAL,samples=[])
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),trust_env=False,
            connector=aiohttp.TCPConnector(limit=500),cookie_jar=aiohttp.DummyCookieJar()) as session:
        for group in ("categories","national","cities"):
            for n in (1,16,50,100,200,500):
                rows=[]
                for r in range(6 if n==1 else 3):
                    rows.extend(await wave(session,api,group,n,r))
                status=Counter(k for k,_ in rows)
                values=[v for _,v in rows]
                sample=dict(group=group,batch=n,requests=len(rows),outcomes=dict(status),
                             **quantiles(values),max_ms=round(max(values),2))
                sample["within_budget"]=status=={"ok":len(rows)} and sample["p95_ms"]<500 and sample["p99_ms"]<1000
                output["samples"].append(sample)
                OUT.write_text(json.dumps(output,indent=2),encoding="utf8")
                print(json.dumps(sample),flush=True)
                assert status=={"ok":len(rows)},status
                if not sample["within_budget"]:
                    assert n>100, (group,"below 100-reader budget",sample)
                    break
    low=[r for r in output["samples"] if r["batch"]<=100]
    assert len(low)==12 and all(r["within_budget"] for r in low), "Regional catalog exceeded the 100-reader budget"
    api.passed("Regional catalog responses inspected. Evaluate the latency budget separately.")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    with application(capacity=True) as api:
        asyncio.run(run(api))
