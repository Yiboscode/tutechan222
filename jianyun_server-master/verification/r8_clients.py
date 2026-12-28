"""Isolated browser checks for onboarding, refunds and approval routing in the built web clients."""

import argparse
import os

from playwright.sync_api import expect, sync_playwright

import mobile
from application import ROOT, application
from business import APPS
from mobile import ASSETS, WEB, button, capture, choose_picture, confirm, desktop, hit, signed_in, visible

BUYER = "demo_user"
CUSTOMER = "/pages/liyun-work/customer"
APPLICATIONS = "/merchant-applications/mine"


def inspect_license(web, dialog, license_id):
    link = dialog.locator("a")
    expect(link).to_have_attribute("href", "/mall-api/media/" + license_id)
    with web.expect_download() as response:
        link.click()
    download = response.value
    assert download.failure() is None
    assert download.suggested_filename.startswith(license_id + ".")
    with download.path().open("rb") as image:
        assert image.read(8).startswith((bytes.fromhex("89504e470d0a1a0a"), bytes.fromhex("ffd8ff")))


def onboarding(browser, api):
    name = "跨端验收模拟商店"
    number = "91430100TEST000001"
    note = "请补充完整门牌号和清晰执照"
    address = "模拟街道 125 号"
    picture = str(ROOT.parent / "liyun-miniapp/static/cart-empty.png")
    with signed_in(browser, api, BUYER) as buyer:
        buyer.goto(api.origin + CUSTOMER, wait_until="networkidle")
        hit(buyer, "商家入驻")
        button(buyer, "新建申请")
        visible(buyer, "填写入驻资料")
        fields = buyer.locator(".work input:visible")
        for i, value in enumerate([name, number, "测试申请人", "10000000001"]):
            fields.nth(i).fill(value)
        buyer.locator(".work textarea:visible").fill("模拟街道")
        choose_picture(buyer, "上传执照", picture)
        button(buyer, "提交入驻")
        confirm(buyer)
        visible(buyer, "待审核")
        visible(buyer, number)
        [first] = api.call(APPLICATIONS, BUYER)
        assert first["name"] == name and first["license_id"] and first["status"] == "pending"
        api.passed("Mobile: filed a merchant application with a license image")
    with desktop(browser, api, "demo_admin") as web:
        hit(web, "商家入驻")
        row = web.locator(".onboarding .el-table__row").filter(has_text=number)
        row.get_by_text("审核资料").click()
        dialog = web.locator(".el-dialog:visible")
        expect(dialog).to_contain_text(name)
        inspect_license(web, dialog, first["license_id"])
        dialog.locator("textarea").fill(note)
        hit(web, "确认退回补件")
        expect(dialog).to_have_count(0)
        expect(row).to_have_count(0)
        with signed_in(browser, api, BUYER) as buyer:
            buyer.goto(api.origin + CUSTOMER, wait_until="networkidle")
            hit(buyer, "商家入驻")
            visible(buyer, "待补件")
            visible(buyer, note)
            button(buyer, "补交材料")
            visible(buyer, "补充申请材料")
            expect(buyer.locator(".evidence .evidence-image")).to_have_count(1)
            buyer.locator(".work textarea:visible").fill(address)
            hit(buyer, "移除")
            choose_picture(buyer, "上传执照", picture)
            button(buyer, "提交补件")
            confirm(buyer)
            visible(buyer, "待审核")
            visible(buyer, "补件重提")
            [second] = api.call(APPLICATIONS, BUYER)
            assert second["id"] == first["id"] and second["license_id"] != first["license_id"]
            assert second["address"] == address and second["status"] == "pending"
            api.passed("Web -> new mobile session: returned materials, replaced license and corrected address")
            hit(web, "刷新申请")
            row.get_by_text("审核资料").click()
            expect(dialog).to_contain_text(address)
            inspect_license(web, dialog, second["license_id"])
            hit(web, "通过并开户")
            dialog.locator("input[type=text]").fill("r8_simulated_company")
            dialog.locator("textarea").fill("补充材料齐全")
            hit(web, "确认通过")
            visible(web, "商家账号已建立")
            hit(web, "已妥善交付")
            expect(dialog).to_have_count(0)
            hit(buyer, "刷新进度")
            visible(buyer, "已通过")
            [approved] = api.call(APPLICATIONS, BUYER)
            assert approved["status"] == "approved" and approved["merchant_id"]
            assert [item["action"] for item in approved["history"]] == ["submit", "return", "resubmit", "approve"]
            visible(buyer, "商户编号 " + approved["merchant_id"])
            capture(buyer, "merchant-approved")
    api.passed("Web -> mobile: approved, created merchant and verified four history entries")


def refund(browser, api):
    reason = "模拟订单取消配送"
    note = "已核对订单，批准原路退回"
    with signed_in(browser, api, BUYER) as buyer:
        buyer.goto(api.origin + CUSTOMER + "?tab=goods", wait_until="networkidle")
        product = buyer.locator(".offer").filter(has_text="张家界莓茶 · 春芽")
        product.get_by_text("加购").click()
        expect(buyer.locator(".market .tabs .tab:visible").nth(3)).to_contain_text("1")
        [saved] = api.call("/cart", BUYER)["items"]
        product.get_by_text("立即购买").click()
        visible(buyer, "合计 1 件 · 1 笔订单")
        with buyer.expect_response(lambda r: r.url == api.origin + "/mall-api/orders" and r.request.method == "POST") as submitted:
            hit(buyer, "提交订单")
        [created] = submitted.value.json()["data"]["orders"]
        path = "/orders/" + created["id"]
        visible(buyer, "收银台")
        pending = buyer.locator(".order-list .block").filter(has_text="#" + created["number"][-9:])
        expect(pending).to_contain_text("待付款")
        expect(pending.get_by_text("申请退款", exact=True)).to_have_count(0)
        expect(pending.get_by_text("售后进度", exact=True)).to_have_count(0)
        expect(buyer.get_by_text("微信支付")).to_have_count(0)
        button(buyer, "支付宝（模拟）")
        confirm(buyer)
        visible(buyer, "待发货")
        [retained] = api.call("/cart", BUYER)["items"]
        assert retained["id"] == saved["id"] and retained["quantity"] == saved["quantity"] == 1
        paid = api.call(path, BUYER)
        assert paid["status"] == "paid"
        number = paid["number"]
        item = buyer.locator(".order-list .block").filter(has_text="#" + number[-9:])
        item.get_by_text("申请退款").click()
        visible(buyer, "普通退款")
        buyer.locator(".drawer textarea:visible").fill(reason)
        button(buyer, "提交退款申请")
        confirm(buyer)
        expect(item).to_contain_text("待审核")
        item.get_by_text("售后进度").click()
        visible(buyer, "申请原因 · " + reason)
        assert api.call(path, BUYER)["refund"]["status"] == "requested"
        api.passed("Mobile: requested a refund and reopened the persisted application")
        with desktop(browser, api, "demo_admin") as web:
            hit(web, "退款审核")
            row = web.locator(".el-table__row").filter(has_text=number)
            row.get_by_text("审核", exact=True).click()
            dialog = web.locator(".el-dialog:visible")
            expect(dialog).to_contain_text(reason)
            dialog.locator("textarea").fill(note)
            hit(web, "同意退款")
            hit(web, "确认办理")
            expect(dialog).to_have_count(0)
            expect(row).to_have_count(0)
        hit(buyer, "刷新进度")
        details = buyer.locator(".drawer:visible")
        expect(details).to_contain_text(note)
        expect(details).to_contain_text("退款已完成")
        expect(item).to_contain_text("退款已完成")
        expect(item.get_by_text("申请退款", exact=True)).to_have_count(0)
        expect(details.locator("textarea")).to_have_count(0)
        result = api.call(path, BUYER)["refund"]
        assert result["status"] == "refunded" and result["amount_cents"] > 0
        capture(buyer, "refund-complete")
    api.passed("Web -> mobile: approved simulated payment refund, synchronized amount and decision")


def approval(browser, api):
    title = "出差审批联调"
    with desktop(browser, api, "demo_admin") as web:
        hit(web, "审批流程")
        web.locator(".flow-settings nav button").filter(has_text="出差").click()
        visible(web, "出差审批")
        hit(web, "法务复核")
        hit(web, "发布流程")
        hit(web, "发布")
        visible(web, "出差审批流程已发布")
    with signed_in(browser, api, "employee") as employee:
        hit(employee, "发起申请")
        hit(employee, "出差")
        visible(employee, "出差申请")
        inputs = employee.locator(".work input:visible")
        for i, text in enumerate([title, "长沙", "5000.01"]):
            inputs.nth(i).fill(text)
        employee.locator(".work textarea:visible").first.fill("走访门店与复核合同")
        hit(employee, "提交审批")
        expect(employee.locator("uni-modal")).to_contain_text("部门审批 → 法务复核 → 财务复核")
        capture(employee, "approval-preview")
        confirm(employee)
        visible(employee, "办理进度")
        visible(employee, "待部门审批")
        [item] = [row for row in api.call(APPS + "?tab=mine", "employee") if row["title"] == title]
        assert item["route"] == ["manager", "legal", "finance"]
    api.passed("Web -> mobile: newly published review step matched the preview and persisted trip route")


def main():
    checks = {"onboarding": onboarding, "refund": refund, "approval": approval}
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=checks)
    selected = parser.parse_args().only
    mobile.SHOTS = ROOT / "target/r8-clients"
    mobile.PAGE_TIMEOUT = 20000
    expect.set_options(timeout=mobile.PAGE_TIMEOUT)
    assert (WEB / "index.html").exists() and (ASSETS / "index.html").exists(), "Build both web clients first"
    with application(static_dir=ASSETS, flow=True) as api, sync_playwright() as driver:
        browser = driver.chromium.launch(
            channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True, args=["--disable-background-networking"]
        )
        try:
            failures = []
            for key, check in checks.items():
                if selected and key != selected:
                    continue
                try:
                    check(browser, api)
                except Exception as exc:
                    exc.add_note("Client scenario: " + key)
                    failures.append(exc)
            if failures:
                raise ExceptionGroup("Client scenarios failed", failures)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
