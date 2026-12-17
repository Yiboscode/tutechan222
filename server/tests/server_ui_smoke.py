"""Chromium smoke against an isolated backend and the deployed Web build."""

import argparse
import os

from playwright.sync_api import expect, sync_playwright


ROUTES = {
    "admin": {
        "dashboard": "经营总览",
        "products": "商品审核",
        "merchants": "商家与供应商",
        "stores": "社区门店",
        "orders": "订单与售后",
        "paper-tickets": "纸质水票",
        "finance": "分账与提现",
        "reports": "经营报表",
        "users": "用户与账户",
        "tiers": "营销与执照",
        "cities": "城市与小区",
        "settings": "经营规则",
        "audit": "操作审计",
    },
    "merchant": {
        "dashboard": "经营概览",
        "products": "商品管理",
        "video": "商品视频",
        "inventory": "库存台账",
        "orders": "订单发货",
        "finance": "财务收益",
        "reviews": "顾客评价",
        "settings": "店铺资料",
    },
}


def heading(page, label):
    expect(page.get_by_role("heading", name=label, exact=True, level=1)).to_be_visible(timeout=15000)


def check(browser, sandbox, public, password):
    for role, routes in ROUTES.items():
        with browser.new_context(viewport={"width": 1366, "height": 900}) as context:
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(sandbox + "/mall/#/login", wait_until="domcontentloaded")
            heading(page, "账号登录")
            page.locator('input[name="username"]').fill("demo_" + role)
            page.locator('input[name="password"]').fill(password)
            page.get_by_role("button", name="登录", exact=True).click()
            heading(page, routes["dashboard"])

            for route, label in routes.items():
                page.goto(sandbox + "/mall/#/" + role + "/" + route, wait_until="domcontentloaded")
                heading(page, label)
                page.wait_for_load_state("networkidle", timeout=15000)
                assert not page.get_by_role("button", name="重新加载", exact=True).count(), (role, route)
                assert not errors, (role, route, errors)
                print(f"{role}/{route}: OK", flush=True)

            page.goto(sandbox + "/mall/#/account")
            heading(page, "账户与安全")
            other_role = "merchant" if role == "admin" else "admin"
            page.goto(sandbox + "/mall/#/" + other_role + "/dashboard")
            heading(page, "请使用对应账号登录")
            if role == "admin":
                page.goto(sandbox + "/mall-api/console/dashboard", wait_until="domcontentloaded")
                expect(page.locator("canvas")).to_have_count(9, timeout=15000)
                print("Standalone dashboard: nine charts OK", flush=True)

    with browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True) as mobile:
        page = mobile.new_page()
        page.goto(sandbox + "/mall/#/mobile/home")
        heading(page, "请使用微信小程序")
        assert not page.locator("body").evaluate("(body) => body.scrollWidth > window.innerWidth")
        print("Narrow-screen H5 deployment gate: OK", flush=True)

    with browser.new_context(viewport={"width": 1366, "height": 900}) as visitor:
        page = visitor.new_page()
        page.goto(public + "/mall/#/login", wait_until="domcontentloaded", timeout=45000)
        heading(page, "账号登录")
        print("Public login page: OK", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sandbox_origin")
    parser.add_argument("public_origin")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-gpu", "--renderer-process-limit=1"])
        try:
            print(f"Chromium {browser.version}", flush=True)
            check(browser, args.sandbox_origin, args.public_origin, os.environ["MALL_SEED_PASSWORD"])
        finally:
            browser.close()
