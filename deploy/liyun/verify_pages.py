"""Check all administrative lists locally, or read the fixed preview IP with --public-ip."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import unquote, urlsplit
from playwright.sync_api import expect, sync_playwright
from ip_harness import BrowserProbe, client_target
from ui_delta import WEB

ROOT = Path(__file__).resolve().parents[2]


def registry():
    # Read exactly the same five source modules as the administration client.
    js = """
    const resources=[]
    for (const source of ['commerce', 'fulfillment', 'partners', 'office', 'system']) {
      const groups = (await import('./src/liyun/modules/'+source+'.ts'))[source]
      for (const group of groups) for (const item of group.resources)
        resources.push({section:group.title,slug:item.slug,title:item.title})
    }
    console.log(JSON.stringify(resources))
    """
    data = subprocess.check_output(
        ["node", "--experimental-strip-types", "--disable-warning=ExperimentalWarning", "--input-type=module", "-e", js],
        cwd=ROOT / "liyun-admin-web", timeout=45,
    )
    pages = json.loads(data)
    assert len(pages) == len(set(p["slug"] for p in pages)) == 128
    assert len(set(p["section"] for p in pages)) == 16
    return pages


def check(release, *, public=False, screens=None, thorough=False):
    pages = registry()
    with client_target(release, public) as (site, known):
        probe = BrowserProbe(site, screens)
        failures = probe.issues
        with sync_playwright() as driver:
            browser = driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", None if public else "chrome"), headless=True)
            probe.browser_version=browser.version
            try:
                page = probe.new_page(browser, 1536, 810, reduced_motion="reduce")
                page.goto(site + "/mall/", wait_until="networkidle")
                expect(page.get_by_text("经营工作台",exact=True).first).to_be_visible()
                probe.shot(page, "admin-home")
                for index, dest in enumerate(pages):
                    if index % 16 == 0:
                        print("Checking", index+1, dest["section"], dest["title"], flush=True)
                    route = site + "/mall/#/workspace/" + dest["slug"]
                    try:
                        page.goto(route, wait_until="commit")
                        expect(page.locator("h1")).to_have_text(dest["title"])
                        expect(page.locator(".list-label span")).to_have_text("100 条记录")
                        rows = page.locator(".el-table__body .el-table__row")
                        expect(rows).to_have_count(10)
                        assert page.url == route and page.url.startswith(site+"/mall/")
                        dest["records"] = 100
                        first_id = rows.first.locator(".record-id").inner_text().strip()
                        assert first_id
                        if dest["slug"] in ("water-paper-batches", "water-redemption-counter", "mall-products", "merchant-skus"):
                            probe.shot(page, dest["slug"])
                        rows.first.get_by_role("button", name="查看", exact=True).click()
                        detail = page.locator(".el-drawer:visible")
                        expect(detail.locator(".detail-top span").last).to_have_text(first_id)
                        expect(detail.locator(".row-detail")).to_be_visible()
                        dest["detail"] = True
                        links = detail.get_by_test_id("record-media-download")
                        if detail.get_by_test_id("record-media").count():
                            expect(links.first).to_be_attached()
                        media = links.evaluate_all("links => links.map(a => a.href)")
                        for url in media:
                            key = WEB + unquote(urlsplit(url).path).lstrip("/")
                            assert url.startswith(site + "/") and key in known, key
                        dest["images"] = sum(urlsplit(s).path.lower().endswith((".jpg",".jpeg",".webp",".png")) for s in media)
                        dest["documents"] = sum(urlsplit(s).path.lower().endswith(".pdf") for s in media)
                        if dest["slug"] in ("water-paper-batches","water-redemption-counter","merchant-skus"):
                            probe.shot(page,dest["slug"]+"-detail")
                        page.keyboard.press("Escape")
                        expect(detail).to_have_count(0)
                        if thorough:
                            ids = set()
                            pager = page.locator(".pagination-row .btn-next")
                            for sheet in range(10):
                                if sheet:
                                    head = rows.first.locator(".record-id")
                                    previous = head.inner_text()
                                    pager.click()
                                    expect(head).not_to_have_text(previous)
                                    expect(rows).to_have_count(10)
                                batch = rows.locator(".record-id").all_inner_texts()
                                assert len(batch)==10 and all(x.strip() for x in batch), dest["slug"]
                                ids.update(batch)
                            assert len(ids)==100, (dest["slug"], len(ids))
                            expect(pager).to_be_disabled()
                            dest["distinct_ids"] = len(ids)
                            dest["pagination"] = 10
                        assert not failures, failures[:3]
                    except Exception as exc:
                        print("Failed page", index+1, dest["slug"], dest["title"], str(exc)[:500], flush=True)
                        raise
            finally:
                browser.close()
    totals = dict(sections=len(set(p["section"] for p in pages)), pages=len(pages),
                  records=sum(p["records"] for p in pages), details=sum(p["detail"] for p in pages),
                  pages_with_photos=sum(bool(p["images"]) for p in pages),
                  pages_with_pdfs=sum(bool(p["documents"]) for p in pages))
    print("PASS", totals)
    return dict(sha256=sha256(release.read_bytes()).hexdigest(), totals=totals, pages=pages, network=probe.finish())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--public-ip", action="store_true")
    parser.add_argument("--all-records", action="store_true")
    parser.add_argument("--screens", type=Path)
    args = parser.parse_args()
    report = check(args.release, public=args.public_ip, screens=args.screens, thorough=args.all_records)
    args.record.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf8")
