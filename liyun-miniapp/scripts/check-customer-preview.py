"""Check the customer file directly in a separate headless browser, including saved QR pixels."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import zxingcpp
from playwright.sync_api import expect, sync_playwright

FILE = Path(__file__).resolve().parents[2] / "澧沄臻品-小程序交互预览.html"


def visible(view, label):
    return view.get_by_text(label, exact=True).filter(visible=True).first


def one(view, selector):
    return view.locator(selector).filter(visible=True).first


def check_code(raw, expected):
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), 0)
    codes = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
    assert [hit.text for hit in codes if hit.valid] == ["LYZP-MOCK:" + expected]


def download(page, button, destination, expected):
    with page.expect_download() as dl:
        button.click()
    dl.value.save_as(destination)
    check_code(destination.read_bytes(), expected)


def all_codes(page, app, folder):
    for label, payload in (("客户码", "S:LYZP0108"), ("推荐码", "R:LYZP0108"), ("公司码", "C:HOME")):
        visible(app, label).click()
        qr = one(app, ".qr-image")
        expect(qr).to_be_visible()
        check_code(qr.screenshot(), payload)
        qr.click()
        check_code(one(app, ".large-qr").screenshot(), payload)
        one(app, ".sheet-close").click()
        download(page, visible(app, "保存二维码"), folder / "code.png", payload)
        visible(app, "分享海报").click()
        poster = one(app, ".poster-preview")
        check_code(poster.screenshot(), payload)
        download(page, visible(app, "保存海报图片"), folder / "poster.png", payload)
        one(app, ".sheet-close").click()
        visible(app, "模拟扫码").click()
        if label == "客户码":
            visible(app, "确认绑定").click()
            visible(app, "模拟首单").click()
            visible(app, "查看我的客户").click()
            visible(app, "周晓雨").click()
            expect(one(app, ".detail")).to_contain_text("¥25.00")
            one(app, ".sheet-close").click()
            one(app, ".search-field input").fill("0619")
            expect(visible(app, "共 1 人")).to_be_visible()
            one(app, ".icon-button-left").click()
            expect(one(app, ".figures")).to_contain_text("25")
        elif label == "推荐码":
            visible(app, "确认注册并加入").click()
            visible(app, "查看直属团队").click()
            visible(app, "宋嘉禾").click()
            expect(one(app, ".detail")).to_contain_text("推荐码注册")
            one(app, ".sheet-close").click()
            one(app, ".icon-button-left").click()
            expect(one(app, ".figures")).to_contain_text("9")
        else:
            expect(one(app, ".visit")).to_contain_text("不计提")
            visible(app, "进入商城").click()
            expect(one(app, ".home-promo")).to_be_visible()
        print(label, "screen, zoom, PNG, poster, customer flow OK", flush=True)


def run(browser, width, height, folder):
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2,
                              has_touch=True, locale="zh-CN", timezone_id="Asia/Shanghai")
    failures = []
    try:
        ctx.route("http://**/*", lambda route: route.abort())
        ctx.route("https://**/*", lambda route: route.abort())
        page = ctx.new_page()
        page.on("pageerror", lambda error: failures.append(str(error)[:180]))
        page.on("requestfailed", lambda request: failures.append(request.url[:90]))
        page.on("console", lambda msg: failures.append(msg.text[:180]) if msg.type == "error" else None)
        page.set_default_timeout(9000)
        page.goto(FILE.as_uri(), wait_until="networkidle")
        buttons = page.locator(".picks button")
        assert buttons.count() == 12
        for i in range(buttons.count()):
            if i:
                with page.expect_event("framenavigated", predicate=lambda f: f"entry={i}&at=" in f.url) as target:
                    if width > 850:
                        buttons.nth(i).click()
                    else:
                        page.locator("select").select_option(str(i))
                app = target.value
            else:
                # The self-contained preview briefly creates a nested empty
                # iframe while parsing. Only the direct child hosts the app.
                app = page.main_frame.child_frames[0]
            one(app, "uni-page").wait_for()
            expect(app.locator("body")).not_to_be_empty()
            app.wait_for_load_state("networkidle")
            text = app.locator("body").inner_text()
            assert len(text.strip()) > 15, (i, text[:60])
            assert "演示" not in text and "登录同站业务后台" not in text
            assert "加载失败" not in text and "登录服务" not in text
            assert not app.evaluate("Array.from(document.images).some(i=>i.src && !i.naturalWidth)")
            entry = buttons.nth(i).text_content()
            if i == 0:
                assert entry == "商城首页"
                expect(one(app, ".entry-water")).to_be_visible()
                expect(one(app, ".entry-tickets")).to_be_visible()
            if entry == "我要推广":
                all_codes(page, app, folder)
            elif entry == "推广明细":
                visible(app, "我的客户").click()
                expect(visible(app, "周晓雨")).to_be_visible()
                visible(app, "直属团队").click()
                expect(visible(app, "宋嘉禾")).to_be_visible()
            elif entry == "商城首页":
                mascot = one(app, "uni-tabbar .uni-tabbar__icon:has(img[src*='discover-mascot'])")
                expect(mascot).to_have_css("width", "54px")
        assert not failures, failures[:4]
        print(width, "12 shortcuts, local state, no network or page errors OK", flush=True)
    finally:
        ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="chrome", choices=("chrome", "msedge", "chromium"))
    options = parser.parse_args()
    with TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = pw.chromium.launch(channel=options.channel, headless=True)
        try:
            run(browser, 1320, 930, Path(folder))
            run(browser, 375, 812, Path(folder))
        finally:
            browser.close()
