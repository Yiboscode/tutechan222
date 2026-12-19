"""Lightweight availability sampling of the approved HTTPS preview. No writes or authentication."""
import argparse
from datetime import datetime, UTC
import http.client
import json
import math
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit
from ip_harness import PUBLIC

PATHS = ("/", "/mall/", "/mall-api/health", "/mall-api/catalog/products", "/static/liyun/water-source.mp4")
PROBE = "/mall/?source=check&n=1"


def percentiles(values):
    ordered = sorted(values)
    return {k: ordered[math.ceil(q*len(values))-1] for k,q in (("p50",.5),("p95",.95),("max",1))}


def one(client, path):
    ranged = path.endswith(".mp4")
    begin = time.perf_counter()
    new = client.sock is None
    client.request("GET", path, headers={"Range":"bytes=0-1023"} if ranged else {})
    r = client.getresponse()
    headers = time.perf_counter()
    raw = r.read()
    end = time.perf_counter()
    assert r.status == (206 if ranged else 200), (path,r.status)
    if ranged:
        assert r.getheader("Content-Range","").startswith("bytes 0-1023/") and len(raw)==1024 and raw[4:8]==b"ftyp"
    elif path.endswith("health"):
        assert json.loads(raw)["data"]["status"]=="ok"
    elif path.endswith("products"):
        assert len(json.loads(raw)["data"]["items"])>=2
    else:
        assert "text/html" in r.getheader("Content-Type","") and b"<script" in raw
    return dict(path=path,ms=round((end-begin)*1000,2),headers_ms=round((headers-begin)*1000,2),
                new_connection=new,code=r.status,bytes=len(raw))


def measure(record,count):
    host=urlsplit(PUBLIC)
    assert __debug__ and host.scheme=="https" and host.hostname in ("liyunzp.ltd","www.liyunzp.ltd")
    assert not record.exists() and 5<=count<=40
    source=http.client.HTTPConnection(host.hostname,timeout=10)
    try:
        source.request("GET",PROBE)
        resp=source.getresponse()
        assert resp.status in (301,308) and resp.getheader("Location")==PUBLIC+PROBE
        resp.read()
    finally:
        source.close()
    ctx=ssl.create_default_context()
    tls=http.client.HTTPSConnection(host.hostname,timeout=10,context=ctx)
    result=dict(origin=PUBLIC,start=datetime.now(UTC).isoformat(),redirect=resp.status,rows=[],summary={},errors=[])
    try:
        tls.connect()
        result["certificate_expires"]=tls.sock.getpeercert()["notAfter"]
        result["tls"]=tls.sock.version()
        for i in range(count):
            for route in PATHS:
                time.sleep(.3)
                try:
                    result["rows"].append(one(tls,route))
                except (OSError,http.client.HTTPException,ValueError,KeyError,AssertionError) as exc:
                    tls.close()
                    result["errors"].append([i,route,type(exc).__name__,str(exc)[:100]])
                    if len(result["errors"])>=3:
                        break
            if len(result["errors"])>=3:
                break
        result["fresh_tls"]=[]
        for i in range(min(count,10)):
            tls.close()
            time.sleep(.45)
            try:
                result["fresh_tls"].append(one(tls,"/"))
            except (OSError,http.client.HTTPException,ValueError,KeyError,AssertionError) as exc:
                result["errors"].append([i,"cold",type(exc).__name__,str(exc)[:100]])
                break
    finally:
        tls.close()
        for name in (*PATHS,"cold"):
            rows=result.get("fresh_tls",[]) if name=="cold" else [s for s in result["rows"] if s["path"]==name]
            if rows:
                result["summary"][name]=dict(n=len(rows),**percentiles([x["ms"] for x in rows]))
        result["end"]=datetime.now(UTC).isoformat()
        record.parent.mkdir(parents=True,exist_ok=True)
        record.write_text(json.dumps(result,indent=2),encoding="utf8")
        print(PUBLIC,result["summary"],result["errors"])
    assert not result["errors"] and len(result["rows"])==count*len(PATHS)
    print("PASS redirect, trusted TLS, HTML, API, video range and repeated HTTPS timings")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record",type=Path,required=True)
    parser.add_argument("--count",type=int,default=24)
    args=parser.parse_args()
    measure(args.record,args.count)
