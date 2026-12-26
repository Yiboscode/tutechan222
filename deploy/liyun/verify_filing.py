"""Verify the public filing link in a rendered page, including normal phone navigation."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from ip_harness import BrowserProbe, PUBLIC, client_target

ICP = "湘ICP备2026063227号-1"
MIIT = "https://beian.miit.gov.cn/"


def check(screens, site=PUBLIC):
    probe = BrowserProbe(site, screens)
    observations = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        try:
            for path, width, height in [("/", 320, 640), ("/", 390, 844), ("/", 430, 932),
                                        ("/", 1366, 768), ("/ui/", 1366, 768)]:
                phone = width < 890
                page = probe.new_page(browser, width, height, phone=phone)
                try:
                    result = page.goto(site + path, wait_until="domcontentloaded")
                    assert result and result.status == 200
                    if path == "/":
                        page.locator(".reference-home" if phone else ".ly-desk").first.wait_for()
                    link = page.get_by_role("link",name=ICP,exact=True)
                    expect(link).to_have_count(1)
                    expect(link).to_have_attribute("href",MIIT)
                    page.wait_for_load_state("networkidle")
                    link.scroll_into_view_if_needed()
                    link.click(trial=True, timeout=4500)
                    bounds = link.bounding_box()
                    assert bounds and 0 <= bounds["y"] <= height - bounds["height"] + 1, bounds
                    assert link.evaluate("e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2))}")
                    observations.append(dict(path=path, viewport=[width,height], visible=True, clickable=True, bounds=bounds))
                    probe.shot(page,("ui-" if path=="/ui/" else "home-")+str(width))
                    print("PASS filing link visible and accepts a pointer",path,width,height,flush=True)
                finally:
                    page.context.close()
        finally:
            browser.close()
    return dict(filing=ICP, url=MIIT, checks=observations, network=probe.finish())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    cli = argparse.ArgumentParser()
    cli.add_argument("--screens", type=Path, required=True)
    cli.add_argument("--record", type=Path, required=True)
    cli.add_argument("--release", type=Path, help="Check a merged web archive on loopback")
    args = cli.parse_args()
    if args.release:
        with client_target(args.release) as (origin, _):
            data = check(args.screens, origin)
    else:
        data = check(args.screens)
    args.record.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
