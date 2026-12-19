"""Low-rate, read-only comparison of the two published clients against the release archive."""
import argparse
import datetime
import gzip
import hashlib
import http.client
import json
from pathlib import Path
import re
import time
from urllib.parse import quote, urlencode
from zipfile import ZipFile
from ui_delta import entries, WEB
from ip_harness import PUBLIC
from urllib.parse import urlsplit


class Published:
    def __init__(self):
        target = urlsplit(PUBLIC)
        connect = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
        self.client = connect(target.hostname, timeout=16)

    def read(self, route, mime=None):
        for attempt in range(3):
            try:
                self.client.request("GET", route, headers={"Cache-Control":"no-cache","Accept-Encoding":"gzip"})
                response = self.client.getresponse()
                raw = response.read()
                if response.status in (502, 503, 504) and attempt < 2:
                    self.client.close()
                    time.sleep(1.5)
                    continue
                if response.status != 200:
                    raise ValueError((route, response.status))
                if mime and mime not in response.getheader("Content-Type", ""):
                    raise ValueError((route, "Unexpected content type"))
                encoding = response.getheader("Content-Encoding", "identity").lower()
                if encoding not in ("gzip", "identity"):
                    raise ValueError((route, "Unsupported content encoding", encoding))
                return gzip.decompress(raw) if encoding == "gzip" else raw
            except (OSError, http.client.HTTPException):
                self.client.close()
                if attempt == 2:
                    raise
                time.sleep(1)
            finally:
                time.sleep(.14)

    def data(self, route):
        return json.loads(self.read("/mall-api"+route,"application/json"))["data"]


def check(release, full=False):
    sha = lambda data:hashlib.sha256(data).hexdigest()
    checks=dict(origin=PUBLIC,utc=datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
                archive=release.name, sha256=sha(release.read_bytes()))
    site=Published()
    try:
        with ZipFile(release) as archive:
            manifest=entries(archive)
        for route, entry in [
            ("/","index.html"), ("/mall/", "mall/index.html"),
            ("/pages/liyun-work/index","index.html"), ("/pages/liyun-shop/flow/specialties","index.html"),
        ]:
            if sha(site.read(route,"text/html")) != manifest[WEB+entry]:
                raise ValueError((route, "Release does not match"))
        print("PASS Both entries and two deep links return the packaged HTML")
        checks["routes"]=4
        assert site.data("/health")["status"] == "ok"
        queries={"":100,"莓茶":10,"毛尖":10,"蜂蜜":10}
        for term, count in queries.items():
            data=site.data("/catalog/products?" + urlencode(dict(q=term,page=1,page_size=4)))
            assert data["total"]==count and len(data["items"])==4 and all(term in x["name"] for x in data["items"])
            ref=data["items"][0]["images"][0]["url"]
            assert re.fullmatch(r"/mall-api/media/m_[a-zA-Z0-9_-]+",ref)
            assert site.read(ref,"image/jpeg").startswith(b"\xff\xd8\xff")
        print("PASS Service, product photos and 100 sample goods with 10 hits each for three keywords")
        checks["search"]=queries
        if full:
            found=set()
            for page in range(1,6):
                data=site.data(f"/catalog/products?page={page}&page_size=20")
                assert data["total"]==100 and len(data["items"])==20
                found.update(row["id"] for row in data["items"])
            assert len(found)==100
            checks["unique_goods"]=len(found)
        targets=[key for key in manifest if key.startswith(WEB)]
        if not full:
            targets=[key for key in targets if key.startswith(WEB + "mall/assets/") or
                     key.removeprefix(WEB) in ["desktop.css","desktop.js","mall/media/files/merchant-contract.pdf"]]
        failures=[]
        for i,key in enumerate(targets):
            rel=key.removeprefix(WEB)
            mime={".pdf":"application/pdf",".js":"javascript",".css":"text/css",".png":"image/png",
                  ".jpeg":"image/jpeg",".jpg":"image/jpeg"}.get(Path(rel).suffix.lower())
            try:
                if sha(site.read("/"+quote(rel),mime)) != manifest[key]:
                    failures.append((rel, "SHA256 mismatch"))
            except ValueError as e:
                failures.append(str(e))
            if (i+1) % 75 == 0:
                print("Compared",i+1,"of",len(targets))
        if failures:
            raise ValueError((len(failures),failures[:10]))
        checks.update(assets=len(targets),pdfs=sum(x.endswith(".pdf") for x in targets),mismatches=0)
        print("PASS All",len(targets),"selected public assets match SHA256, including",checks["pdfs"],"PDF documents")
        return checks
    finally:
        site.client.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O")
    cli=argparse.ArgumentParser()
    cli.add_argument("release",type=Path)
    cli.add_argument("--full",action="store_true")
    cli.add_argument("--record",type=Path)
    args=cli.parse_args()
    results=check(args.release,args.full)
    if args.record:
        args.record.write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
