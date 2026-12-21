"""Exercise the signed APK's bundled pages in mobile Chromium. No API or external network."""
import mimetypes
from pathlib import Path
from urllib.parse import urlparse, unquote
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect

OUT = Path(__file__).resolve().parents[1] / "dist/android-review"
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
    page.screenshot(path=OUT / (name + ".png"), animations="disabled")


def buy(wallet):
    page.goto(HOST + "/pages/liyun-shop/flow/product?id=berry-tea")
    page.locator(".product-dock uni-button").nth(1).click()
    page.locator(".sku-options .ly-chip").first.click()
    page.locator(".sku-sheet uni-button").nth(1).click()
    page.locator(".auth-consent .ly-check").click()
    page.locator(".auth-button").click()
    page.locator(".checkout-address").click()
    hit("新增收货地址")
    for i, value in enumerate(["体验用户", "13800000000", "湖南省", "张家界市", "永定区", "2栋301室"]):
        page.locator(".field input").nth(i).fill(value)
    page.locator(".field textarea").fill("清泉社区模拟路12号")
    page.locator(".save-address").click()
    expect(page.locator(".checkout-address")).to_contain_text("清泉社区")
    hit(wallet + "支付（模拟）")
    screen("checkout-" + ("alipay" if wallet == "支付宝" else "wechat"))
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
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    screen("home-" + str(page.viewport_size["width"]))
    page.locator(".entry-water").click()
    expect(page.locator(".community-hero")).to_be_visible()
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


with ZipFile(OUT / "Liyun-Android-Preview.apk") as apk, sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=True,
        args=["--disable-background-networking", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
    for width, height, method in [(360, 740, "微信"), (412, 855, "支付宝")]:
        context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True,
            locale="zh-CN", service_workers="block", timezone_id="Asia/Shanghai")
        page = context.new_page()
        if width == 360:
            page.add_init_script('delete Array.prototype.at;')
        page.set_default_timeout(6500)
        page.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(str(e)[:140]))
        try:
            water(method)
            print(width, "water OK", flush=True)
            buy(method)
            print(width, "shop", method, "OK", flush=True)
            assert not errors and not blocked
        except BaseException:
            print(errors[:5], blocked[:5], page.locator("body").inner_text()[-370:])
            screen("test-failure")
            raise
        finally:
            context.close()
    browser.close()
