"""Check first-screen resource discovery and route isolation against a local preview."""
import argparse
import os
from collections import Counter
from pathlib import Path
from playwright.sync_api import sync_playwright
from ip_harness import BrowserProbe, client_target
from verify_mobile import ready_images

SHOP = "/static/liyun/figma/tea-leaves.jpg"
PROBE = """() => ({
    parsed: performance.getEntriesByType("navigation")[0].domInteractive,
    preloads: [...document.head.querySelectorAll('link[data-ly-start]')].map(x => ({
      path:new URL(x.href).pathname,rel:x.rel,as:x.as,priority:x.fetchPriority})),
    fetched:performance.getEntriesByType("resource").filter(x => x.name.startsWith(location.origin+'/'))
       .map(x=>({path:new URL(x.name).pathname, initiator:x.initiatorType,
                 start:x.startTime, finish: Math.round(x.responseEnd)}))
})"""


def check(release):
    with client_target(release, False) as (site, files), sync_playwright() as driver:
        prefix = "liyun-1215/public"
        [home] = [key[len(prefix):] for key in files if key.startswith(prefix + "/assets/member-wave-") and key.endswith(".jpg")]
        browser = driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        probe = BrowserProbe(site)
        try:
            for path, hero, phone in [("/", home, True), ("/pages/liyun-shop/home", home, True),
                                      ("/pages/liyun-shop/flow/specialties", SHOP, True),
                                      ("/pages/liyun-work/index", None, True), ("/", None, False)]:
                page = probe.new_page(browser, 390 if phone else 1440, 844, phone=phone)
                try:
                    page.goto(site + path)
                    if phone:
                        page.locator("uni-page-body:visible").first.wait_for()
                        if hero:
                            ready_images(page, 3)
                    else:
                        page.locator(".ly-desk iframe").wait_for()
                    page.wait_for_load_state("networkidle")
                    result = page.evaluate(PROBE)
                    hints = result["preloads"]
                    fetched = result["fetched"]
                    actual = Counter(x["path"] for x in fetched)
                    hinted = {x["path"] for x in hints}
                    print(path, "phone" if phone else "desktop", len(hinted), "hints", flush=True)
                    assert hinted and len(hinted) == len(hints)
                    for key in hinted:
                        assert "liyun-1215/public" + key in files
                        assert actual[key] == 1, (key, actual[key])
                    if phone:
                        assert any(x["rel"] == "modulepreload" and x["path"].startswith("/assets/index-") for x in hints)
                        assert not any(x.startswith("/desktop") for x in hinted)
                    else:
                        assert hinted == {"/desktop.js", "/desktop.css"}
                    assert {home, SHOP} & hinted == ({hero} if hero else set())
                    if hero:
                        container = ".member-banner" if hero == home else ".hero-image"
                        assert hero in page.locator(container + " img").first.get_attribute("src")
                    if hero:
                        [image] = [x for x in hints if x["path"] == hero]
                        assert image["as"] == "image" and image["priority"] == "high"
                        assert any(x["as"] == "style" for x in hints)
                        assert any(x.startswith("/assets/pages-liyun-shop-") for x in hinted)
                    # In Chromium a modulepreload has initiator "script". Verify discovery
                    # before parsing completes and before the deferred bootstrap can run.
                    early = {v["path"] for v in fetched if v["start"] <= result["parsed"]}
                    assert hinted <= early, hinted - early
                    assert not probe.issues, probe.issues
                finally:
                    page.context.close()
        finally:
            browser.close()
    print("PASS route-specific entry, hero and styles preloaded once, no unrelated hero on the desk")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    check(parser.parse_args().release)
