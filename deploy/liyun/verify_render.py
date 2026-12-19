"""Small, read-only cold-render sample. Browser timings are local observations, not field RUM."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import os

from playwright.sync_api import sync_playwright
from ip_harness import BrowserProbe, client_target, utc
from verify_mobile import ready_images

OBSERVE = """() => {
    const n = performance.getEntriesByType('navigation')[0];
    const resources = performance.getEntriesByType('resource')
      .filter(r=>r.name.startsWith(location.origin+'/')).map(r=>({
      path:new URL(r.name).pathname, start:Math.round(r.startTime),
      end:Math.round(r.responseEnd), bytes:r.encodedBodySize, protocol:r.nextHopProtocol}));
    // Chrome's cold connect includes local proxy negotiation and TLS. Keep phases separate.
    const phase = (from, to) => Math.max(0, Math.round(to - from))
    const navigation = {
      dns:phase(n.domainLookupStart,n.domainLookupEnd),
      connect:phase(n.connectStart,n.connectEnd),
      tls:n.secureConnectionStart>0 ? phase(n.secureConnectionStart,n.connectEnd) : 0,
      beforeRequest: Math.round(n.requestStart),
      requestToFirstByte: phase(n.requestStart,n.responseStart),
      firstByteToLcp: phase(n.responseStart,window.renderMeasurements.lcp),
      protocol:n.nextHopProtocol
    };
    return {navigation, ttfb: Math.round(n.responseStart), dcl:Math.round(n.domContentLoadedEventEnd),
      fcp:Math.round(performance.getEntriesByName('first-contentful-paint')[0]?.startTime||0),
      lcp:Math.round(window.renderMeasurements.lcp), cls:window.renderMeasurements.cls,
      largest:window.renderMeasurements.url, ready:Math.round(performance.now()), resources};
}"""
INIT = """(() => {
  const record=window.renderMeasurements={lcp:0,cls:0,url:''};
  new PerformanceObserver(list=>{
    for (const e of list.getEntries()) {
      record.lcp=e.startTime;
      record.url=e.url && e.url.startsWith(location.origin+'/')?new URL(e.url).pathname:'text';
    }
  }).observe({type:'largest-contentful-paint',buffered:true});
  new PerformanceObserver(list=>{
    for(const e of list.getEntries()) if(!e.hadRecentInput) record.cls+=e.value;
  }).observe({type:'layout-shift',buffered:true});
})();"""


def prime_connection(page, site):
    # No app subresources are preloaded. The navigation observer below tells us
    # whether Chrome actually reused this connection for the document request.
    response = page.goto(site + "/mall-api/health", wait_until="load")
    assert response and response.status == 200, "Could not prime the preview connection"


def render_summary(samples, count):
    assert count > 0 and len(samples) == count * 2, "Incomplete run"
    position = math.ceil(0.75 * count) - 1
    result = {}
    for name in ("home", "shop"):
        rows = [s for s in samples if s["page"] == name]
        assert len(rows) == count, "Incomplete page measurements"
        result[name] = {key: sorted(s[key] for s in rows)[position]
                        for key in ("ttfb", "fcp", "lcp", "images_ms", "cls")}
        for key in ("dns", "connect", "tls", "beforeRequest",
                    "requestToFirstByte", "firstByteToLcp"):
            result[name][key] = sorted(s["navigation"][key] for s in rows)[position]
    return result


def measure(release, record, public=False, count=4, prime=False):
    if prime and not public:
        raise ValueError("--prime requires --public and an HTTPS preview target")
    assert __debug__ and 1 <= count <= 10 and not record.exists()
    samples=[]
    report=dict(archive=hashlib.sha256(release.read_bytes()).hexdigest(), started=utc(), connection_primed=prime, samples=samples)
    with client_target(release,public) as (site, known), sync_playwright() as driver:
        browser=driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL","chrome"),headless=True)
        probe=BrowserProbe(site,record.with_suffix(""))
        try:
            for i in range(count):
                for path, name in [("/", "home"),("/pages/liyun-shop/flow/specialties","shop")]:
                    page=probe.new_page(browser,390,844,phone=True)
                    try:
                        if prime:
                            prime_connection(page, site)
                        page.add_init_script(INIT)
                        r=page.goto(site+path,wait_until="domcontentloaded")
                        assert r and r.status==200
                        page.locator("uni-page-body:visible uni-image").first.wait_for(state="attached")
                        images=ready_images(page,3)
                        ready=round(page.evaluate("performance.now()"))
                        # Measure the initial stable viewport. Excludes autoplay changes later on.
                        page.wait_for_function("() => window.renderMeasurements.lcp>0")
                        page.wait_for_load_state("networkidle",timeout=22000)
                        row=page.evaluate(OBSERVE)
                        row.update(page=name, iteration=i+1, images=images, images_ms=ready)
                        assert row["lcp"] and row["fcp"] and not probe.issues
                        print(name, i+1, {k:v for k,v in row.items() if k not in ("resources","page","iteration")},flush=True)
                        if not i:
                            probe.shot(page,name)
                        samples.append(row)
                        record.write_text(json.dumps(report,indent=2),encoding="utf8")
                    finally:
                        page.context.close()
            report["network"]=probe.finish()
        finally:
            browser.close()
    report["p75"] = render_summary(samples, count)
    report["completed"]=utc()
    record.write_text(json.dumps(report,indent=2),encoding="utf8")
    print("PASS initial rendering observed. Inspect latency and layout separately.",report["p75"])


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("release",type=Path)
    args.add_argument("--record",type=Path,required=True)
    args.add_argument("--public",action="store_true")
    args.add_argument("--count",type=int,default=4)
    args.add_argument("--prime", action="store_true",
                      help="With --public, open the site health endpoint first to separate connection startup from rendering.")
    opts=args.parse_args()
    measure(opts.release, opts.record, opts.public, opts.count, opts.prime)
