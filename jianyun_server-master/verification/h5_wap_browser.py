"""Mobile web checkout in a loopback-only fixture. Capture (never forward) signed WAP POSTs."""

import base64
import hashlib
import json
import os
from pathlib import Path
import socket
from urllib.parse import parse_qsl, urlsplit

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from playwright.sync_api import expect, sync_playwright

from application import ROOT, application
from checkout_payments import ALIPAY_TEST, callback, local_checkout, message
from mobile import ASSETS as MOBILE_BUILD, HUB, button, confirm, hit, order_card, visible


BUYER = "demo_user"
REPORT = ROOT / "target" / "h5-wap-browser"
ASSETS = Path(os.getenv("LIYUN_H5_WAP_BUILD", MOBILE_BUILD)).resolve()
CUSTOMER = "/pages/liyun-work/customer"
LIVE = "https://openapi.alipay.com/gateway.do"


def homepage_checkout(page, api, origin, kind):
    """Exercise the current storefront routes, not a direct cashier URL."""
    page.goto(origin + "/pages/liyun-shop/home", wait_until="networkidle")
    if kind == "goods":
        page.screenshot(path=REPORT / "storefront.png", animations="disabled")
        page.locator("uni-button.specialty-entry:visible").click()
        title = api.call("/catalog/products/" + api.goods, BUYER)["name"]
        page.locator(".catalog-results .ly-product-card:visible").filter(has_text=title).click()
        expect(page.locator(".drawer:visible")).to_contain_text(title)
        page.wait_for_load_state("networkidle")
        product = page.locator(".drawer:visible img").first
        assert product.evaluate("async img => { await img.decode(); return img.naturalWidth > 0 }")
        page.screenshot(path=REPORT / "goods-detail.png", animations="disabled")
        with page.expect_response(origin + "/mall-api/cart/items") as added:
            button(page, "加入购物车")
        assert added.value.status == 200
        assert added.value.request.post_data_json == {"product_id": api.goods, "quantity": 1}
        button(page, "查看购物车")
        visible(page, "共 1 种商品")
        button(page, "去结算")
    elif kind == "water":
        page.locator("uni-button.entry-water:visible").click()
        visible(page, "立即订水")
        page.wait_for_load_state("networkidle")
        page.screenshot(path=REPORT / "water-detail.png", animations="disabled")
        button(page, "立即订水")
    else:
        page.locator("uni-button.entry-tickets:visible").click()
        plan = page.locator(".annual-plan:visible").first
        expect(plan).to_contain_text("去门店选购水票")
        plan.click()
        button(page, "购买水票")
    assert urlsplit(page.url).path == CUSTOMER


def exercise(page, api, accounts, kind, forms):
    origin = f"http://127.0.0.1:{api.port}"
    endpoint = {"goods": "/orders", "water": "/water/orders", "ticket": "/water/tickets"}[kind]
    homepage_checkout(page, api, origin, kind)
    visible(page, "合计 1 件 · 1 笔订单")
    expect(page.locator(".drawer:visible")).to_contain_text("¥0.01")
    with page.expect_response(origin + "/mall-api" + endpoint) as placed:
        button(page, "提交订单")
    assert placed.value.status == 200
    [order] = placed.value.json()["data"]["orders"]
    assert order["status"] == "pending_payment" and order["total_cents"] == 1
    order_id = order["id"]
    path = "/orders/" + order_id
    detail = api.call(path, BUYER)
    assert detail["kind"] == kind
    issuer = accounts[detail["merchant_id"]]
    sheet = page.locator(".drawer:visible")
    visible(page, "支付宝（沙箱）")
    expect(sheet).not_to_contain_text("微信支付")
    expect(sheet).not_to_contain_text("模拟付款")
    expect(sheet).to_contain_text("¥0.01")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
    expect(page.get_by_text("已加入购物车", exact=True)).not_to_be_visible()
    page.screenshot(path=REPORT / f"{kind}-cashier.png", animations="disabled")
    if kind == "goods":
        # Cancel at the confirmation dialog then reopen from this buyer's pending order.
        button(page, "支付宝（沙箱）")
        page.locator("uni-modal .uni-modal__btn_default").click()
        page.goto(origin + CUSTOMER + "?tab=orders", wait_until="networkidle")
        assert not api.scalar("SELECT COUNT(*) FROM payment_trades WHERE order_id=%s", (order_id,))
        order_card(page, api, order_id).get_by_text("去付款", exact=True).click()
    button(page, "支付宝（沙箱）")
    expect(page.locator("uni-modal")).to_contain_text("¥0.01")
    expect(page.locator("uni-modal")).to_contain_text("不会扣款")
    payment_url = origin + "/mall-api" + path + "/payment/alipay"
    with page.expect_response(payment_url) as created, page.expect_response(ALIPAY_TEST) as captured:
        confirm(page)
    assert captured.value.status == 204 and created.value.status == 200
    assert created.value.request.post_data_json == {"channel": "wap"}
    receipt = created.value.json()["data"]
    assert receipt["order_id"] == order_id and receipt["sandbox"] is True
    assert receipt["channel"] == "wap" and receipt["amount_cents"] == 1
    assert len(forms) == 1
    fields = forms.pop()
    assert fields == receipt["form"]["fields"]
    signature = base64.b64decode(fields.pop("sign"))
    issuer[2].verify(signature, message(fields), padding.PKCS1v15(), hashes.SHA256())
    assert fields["method"] == "alipay.trade.wap.pay" and fields["app_id"] == issuer[0]
    assert fields["notify_url"] == "https://shop.example/mall-api/payments/alipay/notify"
    back = CUSTOMER + "?tab=orders&orderId=" + order_id
    assert fields["return_url"] == "https://shop.example" + back
    business = json.loads(fields["biz_content"])
    assert business["total_amount"] == "0.01" and business["product_code"] == "QUICK_WAP_WAY"
    assert business["quit_url"] == fields["return_url"] and business["seller_id"] == issuer[1]
    assert business["out_trade_no"] == receipt["trade_no"]
    assert callback(api, receipt, issuer, "0.02")[0] == 400
    assert api.call(path, BUYER)["status"] == "pending_payment"
    # A return with success-looking fields and a failed refresh does not prove payment.
    # Intercept this first refresh before it reaches any backend or provider.
    refresh = payment_url + "/refresh"
    page.route(refresh, lambda route: route.fulfill(status=503, json={
        "error": {"code": "TEST_UNAVAILABLE", "message": "暂时无法查询付款结果"}
    }), times=1)
    with page.expect_response(refresh) as unavailable:
        page.goto(origin + back + "&trade_status=TRADE_SUCCESS&total_amount=9.99", wait_until="networkidle")
    assert unavailable.value.status == 503
    unpaid = order_card(page, api, order_id)
    expect(unpaid).to_contain_text("待付款")
    unpaid.get_by_text("去付款", exact=True).click()
    expect(sheet).to_contain_text("查询付款结果")
    expect(sheet).not_to_contain_text("继续使用")
    assert not forms
    assert api.scalar("SELECT COUNT(*) FROM payment_trades WHERE order_id=%s", (order_id,)) == 1
    assert api.scalar("SELECT COUNT(*) FROM ledgers WHERE event_key=%s", ("payment:" + order_id,)) == 0
    for _ in range(2):
        assert callback(api, receipt, issuer) == (200, "success")
    # Only a locally settled order may be refreshed. No external provider query is needed.
    assert api.call(path, BUYER)["paid_cents"] == 1
    with page.expect_response(payment_url + "/refresh") as checked:
        page.goto(origin + back, wait_until="networkidle")
    assert checked.value.status == 200 and checked.value.request.method == "POST"
    result = checked.value.json()["data"]
    assert result["id"] == order_id and result["payment_provider"] == "alipay" and result["paid_cents"] == 1
    assert result["status"] == "paid"
    expect(order_card(page, api, order_id)).to_contain_text("待核销" if kind == "ticket" else "待发货")
    expect(sheet).to_have_count(0)
    assert api.query("SELECT COUNT(*),MIN(amount_cents),MAX(amount_cents) FROM ledgers WHERE event_key=%s",
                     ("payment:" + order_id,))[0] == (2, -1, 1)
    api.passed(f"H5 homepage to {kind} CNY 0.01 sandbox: WAP POST intercepted and verified, bad amount rejected, "
               "failed refresh keeps order unpaid and blocks retry, duplicate callback credited once, "
               "browser return verified by server.")


def run(browser, api, accounts):
    origin = f"http://127.0.0.1:{api.port}"
    assert api.scalar("SELECT DATABASE()") == "mall_test" and api.base.name.startswith("liyun-isolated-")
    api.query("UPDATE products SET price_cents=1 WHERE id IN (%s,%s,%s)", (api.goods, api.other, api.water))
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
        user_agent="Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36",
        locale="zh-CN", timezone_id="Asia/Shanghai", service_workers="block",
    )
    page = context.new_page()
    page.set_default_timeout(30000)
    forms, errors = [], []

    def intercept(route):
        req = route.request
        url = urlsplit(req.url)
        if req.url == ALIPAY_TEST:
            assert req.method == "POST" and req.is_navigation_request()
            pairs = parse_qsl(req.post_data or "", keep_blank_values=True, strict_parsing=True)
            assert len(dict(pairs)) == len(pairs)
            forms.append(dict(pairs))
            return route.fulfill(status=204)
        if not req.url.startswith(origin + "/"):
            errors.append("Non-local request " + ("LIVE" if req.url.startswith(LIVE) else url.hostname or "unknown"))
            return route.abort()
        if url.path.startswith("/mall-api/"):
            if "/payment/" in url.path and not url.path.endswith(("/payment/alipay", "/payment/alipay/refresh")):
                errors.append("Unexpected payment route")
                return route.abort()
            return route.continue_()
        resource = ASSETS / "index.html" if req.resource_type == "document" else (ASSETS / url.path.lstrip("/")).resolve()
        assert resource.is_relative_to(ASSETS.resolve()) and resource.is_file(), url.path
        return route.fulfill(path=resource)

    context.route("**/*", intercept)
    page.on("pageerror", lambda e: errors.append(str(e)[:80]))
    try:
        page.goto(origin + HUB, wait_until="networkidle")
        if page.get_by_text("登录同站业务后台", exact=True).count():
            hit(page, "登录同站业务后台")
        visible(page, "岗位账号登录")
        page.locator(".work input:visible").nth(0).fill(BUYER)
        page.locator(".work input:visible").nth(1).fill(api.password)
        hit(page, "登录工作台")
        visible(page, "已连接")
        for kind in ("goods", "water", "ticket"):
            exercise(page, api, accounts, kind, forms)
            assert not errors, errors
    finally:
        context.close()


def main():
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    REPORT.mkdir(exist_ok=True, parents=True)
    expect.set_options(timeout=15000)
    report = {"passed": False, "real_payment": False, "checks": []}
    try:
        report["h5_index_sha256"] = hashlib.sha256((ASSETS / "index.html").read_bytes()).hexdigest()
        with application() as api, socket.socket() as sink, sync_playwright() as driver:
            report["checks"] = api.assertions
            with (api.base / "mall.jar").open("rb") as jar:
                report["jar_sha256"] = hashlib.file_digest(jar, "sha256").hexdigest()
            # Block HTTPS on the secondary fixture even if an unexpected provider query is attempted.
            sink.bind(("127.0.0.1", 0))
            api.env["JAVA_TOOL_OPTIONS"] = (api.env.get("JAVA_TOOL_OPTIONS", "") +
                f" -Dhttps.proxyHost=127.0.0.1 -Dhttps.proxyPort={sink.getsockname()[1]}")
            with local_checkout(api) as accounts:
                browser = driver.chromium.launch(
                    channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True,
                    args=["--disable-background-networking", "--no-proxy-server",
                          "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
                )
                try:
                    run(browser, api, accounts)
                finally:
                    browser.close()
        report["passed"] = True
    finally:
        (REPORT / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
