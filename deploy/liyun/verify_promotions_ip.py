"""Validate simulated referral codes using only the IP preview and temporary browser data."""
import argparse
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright,expect
from ip_harness import BrowserProbe, PUBLIC

ROOT=Path(__file__).resolve().parents[2]


def check(screens):
    probe=BrowserProbe(PUBLIC,screens)
    flows=runpy.run_path(str(ROOT/"liyun-miniapp/scripts/check-customer-preview.py"))
    all_codes=flows["all_codes"]
    raw_check=flows["check_code"]
    decoded=[]
    def record(image,expected):
        raw_check(image,expected)
        decoded.append(expected.split(":")[0])
    all_codes.__globals__["check_code"]=record
    sizes=[(375,812),(430,932)]
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try:
            expect.set_options(timeout=14000)
            for width,height in sizes:
                page=probe.new_page(browser,width,height,phone=True,device_scale_factor=2,timezone_id="Asia/Shanghai")
                try:
                    page.goto(PUBLIC+"/pages/liyun-account/extra/promotion",wait_until="networkidle")
                    expect(page.locator(".qr-image").first).to_be_visible()
                    if width==375:
                        probe.shot(page,"ip-promotion")
                    all_codes(page,page,Path(folder))
                    expect(page.locator(".home-promo").first).to_be_visible()
                    page.goto(PUBLIC+"/pages/liyun-account/extra/promotion",wait_until="networkidle")
                    for link,item in [("我的客户","周晓雨"),("直属团队","宋嘉禾")]:
                        flows["visible"](page,link).click()
                        expect(flows["visible"](page,item)).to_be_visible()
                    print("PASS",width,"customer and team preserved after reload")
                finally:
                    page.context.close()
        finally:
            browser.close()
    assert decoded==list("SSSSSRRRRRCCCCC")*len(sizes),decoded
    return dict(network=probe.finish(),sizes=sizes,types=["客户码","推荐码","公司码"],decodes=len(decoded),
                formats=["原图","放大图","下载图片","海报预览","下载海报"],simulated_customer=True,simulated_team=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path)
    args=cli.parse_args()
    result=check(args.screens)
    args.record.parent.mkdir(parents=True,exist_ok=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
