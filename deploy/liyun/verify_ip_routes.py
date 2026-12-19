"""Verify documented aliases and direct page refreshes. Observe fresh Chrome without altering HTTPS behavior."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile
from playwright.sync_api import sync_playwright,Error,expect
from ip_harness import PUBLIC,utc
from check_public import Published,WEB
from verify_mobile import definitions


def verify(release):
    started=utc()
    targets={"/mall":"/mall/","/admin":"/mall/","/admin/":"/mall/","/h5":"/","/h5/":"/"}
    site=Published()
    try:
        for path,expected in targets.items():
            site.client.request("GET",path)
            r=site.client.getresponse()
            r.read()
            status = 308 if PUBLIC.startswith("https:") and path == "/mall" else 302
            assert r.status == status and r.getheader("Location") in (expected, PUBLIC+expected), (path,r.status,r.getheader("Location"))
        print("PASS five documented aliases stay on the selected host")
        paths=definitions()
        with ZipFile(release) as ar:
            home=ar.read(WEB+"index.html")
            admin=ar.read(WEB+"mall/index.html")
            assert site.read("/","text/html")==home and site.read("/mall/","text/html")==admin
            for path in paths:
                assert site.read(path,"text/html")==home,path
        print("PASS both entry points and all 37 deep links served the expected application shell")
    finally:
        site.client.close()
    observations=[]
    for path,selector in [("/","div.results button"),("/mall/",".el-menu"),("/pages/liyun-shop/source","video")]:
        with sync_playwright() as pw:
            br=pw.chromium.launch(channel="chrome",headless=True)
            item={"requested":PUBLIC+path,"chrome":br.version,"documents":[],"result":"unverified"}
            try:
                page=br.new_page(locale="zh-CN",viewport={"width":1440,"height":932})
                def remember(req):
                    if req.resource_type=="document":
                        url=urlsplit(req.url)
                        item["documents"].append([req.method,url.scheme,url.hostname,url.path])
                page.on("request",remember)
                try:
                    response=page.goto(PUBLIC+path,wait_until="domcontentloaded",timeout=25000)
                    item["status"]=response.status if response else None
                    item["landed"] = page.url
                    allowed = [PUBLIC + path]
                    if path == "/mall/":
                        allowed.append(PUBLIC + path + "#/")
                    if response and response.status==200 and page.url in allowed:
                        expect(page.locator(selector).first).to_be_visible(timeout=12000)
                        item["result"]="loaded"
                        if path.endswith("source"):
                            video=page.locator("video").first
                            video.evaluate("async (v)=>{v.muted=true;await v.play()}")
                            page.wait_for_function("document.querySelector('video').currentTime>.45",timeout=8000)
                            item["duration"]=video.evaluate("v=>{v.pause();return v.duration}")
                except (Error,AssertionError) as err:
                    item["result"]="interrupted"
                    item["error"]=str(err).splitlines()[0][:180]
                print(path,item["result"],item.get("error",""))
                observations.append(item)
            finally:
                br.close()
    if PUBLIC.startswith("https:"):
        assert all(item["result"] == "loaded" for item in observations), observations
    return dict(started=started,origin=PUBLIC,completed=utc(),aliases=targets,deep_links=len(paths),fresh_chrome=observations)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("release",type=Path)
    cli.add_argument("--record",type=Path,required=True)
    args=cli.parse_args()
    report=verify(args.release)
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
