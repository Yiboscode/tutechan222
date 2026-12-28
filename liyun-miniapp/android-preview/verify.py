"""Exercise the signed APK's bundled pages in mobile Chromium. No API or external network."""
import argparse
import mimetypes
from pathlib import Path
import re
from urllib.parse import urlparse, unquote
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parent
APK = "Liyun-Android-Preview.apk"
OUT = HERE if (HERE / APK).is_file() else HERE.parent / "dist/android-review"
HOST = "https://appassets.androidplatform.net"
blocked = []
errors = []


def local(route):
    req = route.request
    if not req.url.startswith(HOST + "/") or req.method != "GET":
        blocked.append((req.method, urlparse(req.url).hostname))
        route.abort()
        return
    path = unquote(urlparse(req.url).path)
    if path == "/" or (req.resource_type == "document" and path.startswith("/pages/") and "." not in path):
        path = "/index.html"
    try:
        body = apk.read("assets/site" + path)
    except KeyError:
        errors.append("missing " + path)
        route.abort()
        return
    content = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml",
               ".html": "text/html; charset=utf-8"}.get(Path(path).suffix) or mimetypes.guess_type(path)[0]
    route.fulfill(body=body, content_type=content or "application/octet-stream")


def hit(label):
    page.get_by_text(label, exact=True).filter(visible=True).last.click()


def screen(name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), name
    page.screenshot(path=OUT / (name + ".png"), animations="disabled")


def navigate_and_play(width):
    page.goto(HOST + "/")
    tab = page.locator("uni-tabbar .uni-tabbar")
    expect(tab).to_be_visible()
    routes = ["liyun-shop/home", "liyun-shop/water-shop", "liyun-shop/market",
              "liyun-account/membership", "liyun-account/profile"]
    expect(tab.locator(".uni-tabbar__item")).to_have_count(5)
    expect(page.locator(".video-card")).to_have_count(10)
    for index in (0, 9):
        page.locator(".video-card").nth(index).scroll_into_view_if_needed()
        assert tab.evaluate("t => Math.abs(t.getBoundingClientRect().bottom-innerHeight)<2")
    filters = page.locator(".video-filter")
    for i in (0, 1):
        filters.nth(i).click()
        expect(page.locator(".video-card")).to_have_count(5)
        expect(page.locator(".video-card .clip-number").first).to_contain_text(["企业宣传", "健康视频"][i])
    filters.nth(1).click()
    expect(page.locator(".video-card")).to_have_count(10)
    # Check actual playback, not just the video poster, and enforce one active player.
    for i in range(10):
        page.locator(".video-card").nth(i).locator(".video-cover").click()
        expect(page.locator(".video-card video")).to_have_count(1)
        player = page.locator(".video-card").nth(i).locator("video")
        expect(player).to_be_visible()
        page.wait_for_function("v => v.currentTime > 0.05 && !v.paused", arg=player.element_handle())
    filters.first.click()
    expect(page.locator(".video-card video")).to_have_count(0)
    filters.first.click()
    for i in (1, 2, 3, 4, 0):
        tab.locator(".uni-tabbar__item").nth(i).click()
        route = "/pages/" + routes[i]
        expect(page).to_have_url(re.compile(re.escape(HOST) + ("(?:" + route + "|/)" if i == 0 else route) + r"(?:[?#].*)?$"))
        expect(tab).to_be_visible()
        if i:
            screen(f"tab-{width}-{i}")
    print(width, "fixed tabs, 10 videos, 5+5 filters, playback, 5 routes OK", flush=True)


def search_and_cart(width):
    page.goto(HOST + "/")
    page.locator(".action-cart").click()
    expect(page.locator(".cart-empty-state")).to_be_visible()
    page.goto(HOST + "/")
    page.locator(".reference-search").click()
    field = page.locator(".search-field input")
    field.fill("没有这个商品998")
    page.locator(".search-action").click()
    expect(page.locator("body")).to_contain_text("没有找到相关商品")
    page.locator(".search-clear").click()
    field.fill("莓茶")
    page.locator(".search-action").click()
    item = page.locator(".ly-product-card").filter(has_text="莓茶").first
    item.click()
    page.locator(".product-dock uni-button").first.click()
    page.locator(".sku-options .ly-chip").first.click()
    page.locator(".sku-sheet uni-button").first.click()
    page.locator(".product-shortcut").filter(has_text="购物车").click()
    expect(page.locator(".cart-title")).to_contain_text("莓茶")
    page.locator(".cart-item .cicon-add-round").click()
    action = page.locator(".cart-action")
    expect(action).to_contain_text("（2）")
    page.reload()
    expect(action).to_contain_text("（2）")
    page.locator(".cart-item .cicon-move-round").click()
    expect(action).to_contain_text("（1）")
    page.locator(".cart-select-all").click()
    expect(action).to_have_attribute("disabled", "true")
    page.locator(".cart-select-all").click()
    screen(f"cart-{width}")
    page.locator(".cart-edit").click()
    action.click()
    hit("取消")
    expect(page.locator(".cart-item")).to_have_count(1)
    action.click()
    page.locator(".uni-modal__btn_primary").click()
    expect(page.locator(".cart-empty-state")).to_be_visible()
    print(width, "search miss/hit, SKU, cart persistence, quantity, selection and delete OK", flush=True)


def buy(wallet):
    page.goto(HOST + "/pages/liyun-shop/flow/product?id=berry-tea")
    page.locator(".product-dock uni-button").nth(1).click()
    page.locator(".sku-options .ly-chip").first.click()
    page.locator(".sku-sheet uni-button").nth(1).click()
    page.locator(".auth-button").click()
    expect(page.locator(".auth-error")).to_be_visible()
    page.locator(".auth-consent .ly-check").click()
    page.locator(".auth-button").click()
    page.locator(".checkout-address").click()
    hit("新增收货地址")
    for i, value in enumerate(["体验用户", "123", "湖南省", "张家界市", "永定区", "2栋301室"]):
        page.locator(".field input").nth(i).fill(value)
    page.locator(".field textarea").fill("清泉社区模拟路12号")
    phone = page.locator(".field input").nth(1)
    expect(phone).to_have_value("123")
    page.locator(".save-address").click()
    validation = page.get_by_text("请输入正确的手机号", exact=True)
    expect(validation).to_be_visible()
    expect(validation).to_be_hidden()
    phone.scroll_into_view_if_needed()
    phone.click()
    phone.press("Control+a")
    phone.press_sequentially("13800000000", delay=45)
    phone.blur()
    expect(phone).to_have_value("13800000000")
    page.locator(".save-address").click()
    expect(page.locator(".checkout-address")).to_contain_text("清泉社区")
    hit(wallet + "支付（模拟）")
    screen("checkout-" + str(page.viewport_size["width"]))
    hit("模拟支付")
    expect(page.locator(".order-hero-status")).to_contain_text("待发货")
    expect(page.locator("body")).to_contain_text(wallet + "支付（模拟）")
    page.reload()
    expect(page.locator(".order-hero-status")).to_contain_text("待发货")


def water(method):
    page.goto(HOST + "/")
    expect(page.locator(".store-header")).to_be_visible()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("window.__LIYUN_OFFLINE_PREVIEW__===true")
    assert page.evaluate("window.__LIYUN_ANDROID_REVIEW__===true")
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    screen("home-" + str(page.viewport_size["width"]))
    page.locator(".entry-water").click()
    expect(page.locator(".community-hero")).to_be_visible()
    expect(page.locator(".wallet-option")).to_have_count(2)
    page.locator(".water-input input").first.fill("体验社区 2 栋 101 室")
    page.locator(".wallet-option").filter(has_text=method + "支付（模拟）").click()
    expect(page.locator(".wallet-option.selected")).to_contain_text(method)
    screen("water-" + str(page.viewport_size["width"]))
    hit("提交订水订单")
    hit("同意并继续")
    hit("取消")
    page.locator(".water-actions uni-button").filter(has_text="模拟支付").first.click()
    hit("确认")
    expect(page.get_by_text("模拟支付完成", exact=True)).to_be_visible()
    expect(page.locator(".water-actions uni-button").filter(has_text="模拟支付")).to_have_count(0)
    expect(page.locator(".order.water-rule").first).to_contain_text(method + "支付（模拟）")


def preview(browser, check_only):
    context = browser.new_context(viewport={"width": 390, "height": 700}, is_mobile=True,
                                  has_touch=True, locale="zh-CN", service_workers="block")
    context.route("**/*", local)
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)[:140]))
    page.goto(HOST + "/")
    expect(page.locator(".store-header")).to_be_visible()
    assert page.evaluate("window.__LIYUN_ANDROID_REVIEW__ && window.__LIYUN_OFFLINE_PREVIEW__")
    page.evaluate('document.title = "澧沄臻品 · 离线演示 · 模拟支付"')
    if check_only:
        page.locator(".entry-water").click()
        expect(page.locator(".wallet-option")).to_have_count(2)
        assert not errors and not blocked
        print("Desktop preview OK")
    else:
        print("仅供电脑体验。请使用虚构信息，订单不会扣款或配送。关闭窗口后清除本次数据。", flush=True)
        page.wait_for_event("close", timeout=0)


parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--preview", action="store_true", help="Open a temporary interactive Chrome window")
mode.add_argument("--check-preview", action="store_true", help="Verify the desktop launcher without opening a window")
args = parser.parse_args()
with ZipFile(OUT / APK) as apk, sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=not args.preview,
        args=["--disable-background-networking", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
    if args.preview or args.check_preview:
        preview(browser, args.check_preview)
        browser.close()
        raise SystemExit(0)
    for width, height, method in [(320, 615, "支付宝"), (360, 740, "微信"),
                                  (412, 855, "支付宝"), (480, 906, "微信")]:
        context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True,
            locale="zh-CN", service_workers="block", timezone_id="Asia/Shanghai")
        page = context.new_page()
        if width == 360:
            page.add_init_script('delete Array.prototype.at;')
        page.set_default_timeout(6500)
        context.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(str(e)[:140]))
        try:
            navigate_and_play(width)
            search_and_cart(width)
            water(method)
            print(width, "water OK", flush=True)
            buy(method)
            print(width, "shop", method, "OK", flush=True)
            assert not errors and not blocked
        except BaseException:
            print(errors[:5], blocked[:5], page.locator("body").inner_text()[-370:])
            page.screenshot(path=OUT / "test-failure.png", animations="disabled")
            raise
        finally:
            context.close()
    browser.close()
