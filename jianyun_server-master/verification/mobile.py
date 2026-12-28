"""Local mobile browser acceptance checks. Only locally built assets, database and HTTP service."""

import argparse
import functools
import os
import re
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from application import ROOT, application
from business import APPS, F, make_water
from playwright.sync_api import expect, sync_playwright

ASSETS = ROOT.parent / "liyun-miniapp/dist/build/h5"
WEB = ROOT.parent / "liyun-admin-web/dist"
SHOTS = ROOT / "target/acceptance"
PAGE_TIMEOUT = 20000
HUB = "/pages/liyun-work/index"
PROFILE = "/pages/liyun-account/profile"


class MobileAssets(SimpleHTTPRequestHandler):
    def do_GET(self):
        # UniApp also exports subpackage media under /pages/. Only page routes need the SPA.
        if self.path.startswith("/pages/") and not os.path.splitext(urlparse(self.path).path)[1]:
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, *_):
        pass


class LocalAssetServer(ThreadingHTTPServer):
    # Parallel chunk and font requests can exhaust the five pending connections on Windows.
    request_queue_size = 128


@contextmanager
def local_site(assets=ASSETS):
    assert (assets / "index.html").is_file(), "Build the H5 package first"
    serve = functools.partial(MobileAssets, directory=str(assets))
    with LocalAssetServer(("127.0.0.1", 0), serve) as server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            t.join()


def hit(page, text):
    page.get_by_text(text, exact=True).filter(visible=True).first.click()


def visible(page, text):
    page.get_by_text(text, exact=True).filter(visible=True).first.wait_for(state="visible", timeout=PAGE_TIMEOUT)


def button(page, text):
    page.locator("uni-button:visible").filter(
        has_text=re.compile(r"^\s*" + re.escape(text) + r"\s*$")
    ).first.click()


def confirm(page):
    page.locator("uni-modal .uni-modal__btn_primary").click()


def capture(page, name):
    page.evaluate("document.fonts.ready")
    page.locator("uni-toast:visible").first.wait_for(state="hidden")
    page.wait_for_timeout(350)
    SHOTS.mkdir(exist_ok=True, parents=True)
    page.screenshot(path=SHOTS / (name + ".png"))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), "Horizontal overflow in " + name


@contextmanager
def handset(browser, origin, width=390, *, height=844, density=1):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        device_scale_factor=density,
        has_touch=True,
        is_mobile=True,
        geolocation={"latitude": 29.117, "longitude": 110.479},
        permissions=["geolocation"],
    )
    page = context.new_page()
    page.set_default_timeout(PAGE_TIMEOUT)
    failures = []

    def asset_handler(route):
        req = route.request
        url = urlparse(req.url)
        if url.hostname != "127.0.0.1":
            route.abort()
        elif url.path.startswith("/operations/"):
            file = (WEB / url.path[len("/operations/") :]).resolve()
            assert file.is_relative_to(WEB.resolve())
            if file.is_dir():
                file = file / "index.html"
            route.fulfill(path=file)
        elif req.resource_type == "document" and url.path.startswith("/pages/"):
            # Ordinary HTML5 history fallback. All API calls and chunks go to the local server.
            route.fulfill(path=ASSETS / "index.html", content_type="text/html; charset=utf-8")
        else:
            route.continue_()

    page.route("**/*", asset_handler)
    page.on("pageerror", lambda error: failures.append(str(error)[:150]))
    page.on("console", lambda msg: failures.append(
        msg.text.splitlines()[0][:130] + " " + urlparse(msg.location.get("url", "")).path
    ) if msg.type == "error" else None)
    page.on(
        "response",
        lambda result: (
            failures.append(str(result.status) + " " + urlparse(result.url).path) if result.status >= 400 else None
        ),
    )
    try:
        yield page
        assert not failures, failures
    except BaseException:
        print("At", urlparse(page.url).path, failures, flush=True)
        if not page.locator(".issued-code, .drawer, input[type=password], .el-dialog code").count():
            print(page.locator("body").inner_text(timeout=2000)[-550:], flush=True)
            SHOTS.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=SHOTS / "failure.png")
        raise
    finally:
        context.close()


def demo(browser, *, local_site=local_site, handset=handset):
    with local_site() as origin, handset(browser, origin) as p:
        p.goto(origin + PROFILE, wait_until="networkidle")
        visible(p, "岗位工作台")
        capture(p, "01-profile")
        hit(p, "岗位工作台")
        visible(p, "全部岗位")
        capture(p, "02-hub")
        hit(p, "骑手配送")
        visible(p, "立即接单")
        capture(p, "03-rider")
        hit(p, "立即接单")
        confirm(p)
        visible(p, "清点装车")
        capture(p, "04-owner")
        hit(p, "核销水票")
        hit(p, "取模拟票码")
        visible(p, "确认核销")
        capture(p, "05-ticket")
        hit(p, "确认核销")
        confirm(p)
        expect(p.get_by_text("已成功核销", exact=False)).to_be_visible()
        hit(p, "电子水票")
        hit(p, "取模拟票码")
        hit(p, "确认核销")
        confirm(p)
        expect(p.get_by_text("已成功核销", exact=False)).to_be_visible()
        print("PASS Mobile profile, rider acceptance and two types of coupon", flush=True)
        p.goto(origin + PROFILE)
        hit(p, "移动审批")
        visible(p, "年假申请 · 3 天")
        capture(p, "06-approvals")
        hit(p, "年假申请 · 3 天")
        visible(p, "审批意见")
        capture(p, "07-history")
        hit(p, "同意")
        confirm(p)
        expect(p.get_by_text("待人事复核", exact=True).first).to_be_visible()
        p.goto(origin + PROFILE)
        hit(p, "发起申请")
        visible(p, "申请内容")
        for name in ["请假", "报销", "用章", "采购", "合同", "出差", "外出"]:
            hit(p, name)
            visible(p, name + "申请")
        capture(p, "08-apply")
        p.goto(origin + PROFILE)
        hit(p, "调度仓储")
        visible(p, "指派骑手")
        capture(p, "09-station")
        print("PASS Profile shortcuts, approval history and seven forms", flush=True)


@contextmanager
def signed_in(browser, api, actor, width=390):
    with handset(browser, api.origin, width) as p:
        p.goto(api.origin + HUB, wait_until="networkidle")
        if p.get_by_text("登录同站业务后台", exact=True).count():
            hit(p, "登录同站业务后台")
        visible(p, "岗位账号登录")
        p.locator(".work input:visible").nth(0).fill(actor)
        p.locator(".work input:visible").nth(1).fill(api.password)
        hit(p, "登录工作台")
        visible(p, "已连接")
        assert p.get_by_text("切换身份", exact=False).count() == 0
        yield p


def queue(page, label, count=1):
    pill = page.locator(".queue:visible").filter(has_text=label)
    expect(pill.locator(".amount")).to_have_text(str(count))
    pill.click()


def return_cycle(browser, api):
    title = "申请补件 · 核对交接人"
    record = api.call(APPS, "employee", {"form": {**F, "title": title}, "idempotency_key": "mobile-revision-01"})
    with signed_in(browser, api, "manager", 340) as p:
        queue(p, "待我审批")
        expect(p.locator(".tab.active")).to_have_text("待我审批")
        hit(p, title)
        p.locator(".work textarea:visible").first.fill("请填写实际交接人")
        button(p, "退回补件")
        confirm(p)
        visible(p, "待补件")
    with signed_in(browser, api, "employee", 320) as p:
        expect(p.locator(".queue")).to_have_count(1)
        assert p.locator(".shop-entry").evaluate("el => getComputedStyle(el).display === 'flex'")
        capture(p, "36-revise-entry")
        queue(p, "待补件")
        expect(p.locator(".tab.active")).to_have_text("待补件")
        hit(p, title)
        button(p, "补件重提")
        visible(p, "补充材料")
        expect(p.get_by_text("请填写实际交接人", exact=False).first).to_be_visible()
        p.locator(".work input:visible").nth(1).fill("周伟")
        capture(p, "37-revise")
        button(p, "提交补件")
        confirm(p)
        visible(p, "待部门审批")
        visible(p, "周伟")
        p.locator(".work textarea:visible").first.fill("已调整计划")
        button(p, "撤回申请")
        confirm(p)
        visible(p, "已撤回")
    with signed_in(browser, api, "manager") as p:
        hit(p, "移动审批")
        visible(p, "暂时没有待办")
    changes = api.call(APPS + "/" + record["id"], "employee")["history"]
    assert [row["action"] for row in changes] == ["submit", "return", "resubmit", "withdraw"]
    api.passed("Role-scoped count links, manager return, employee correction, withdrawal and empty queue")


def live_office(browser, api):
    with signed_in(browser, api, "demo_admin") as p:
        hit(p, "岗位与预算")
        visible(p, "查找员工")
        p.locator(".work input:visible").first.fill("employee")
        hit(p, "查询")
        visible(p, "保存岗位")
        visible(p, "本月尚未设置预算")
        p.locator(".work input:visible").last.fill("30000.01")
        hit(p, "设置部门预算")
        confirm(p)
        visible(p, "¥30000.01")
        capture(p, "10-admin")
        assert api.scalar("SELECT limit_cents FROM work_budgets WHERE department='运营部'") == 3000001
        hit(p, "保存岗位")
        confirm(p)
        expect(p.get_by_text("岗位已更新", exact=True)).to_be_visible()
    api.passed("Admin role lookup, ledger limit in cents and duty grant from the phone")
    title = "年假申请 · 移动流程"
    with signed_in(browser, api, "employee", 320) as p:
        assert p.get_by_text("骑手配送", exact=True).count() == 0
        hit(p, "发起申请")
        visible(p, "申请内容")
        p.locator(".work input:visible").nth(0).fill(title)
        p.locator(".work input:visible").nth(1).fill("周伟")
        p.locator(".work textarea:visible").first.fill("订单已交接，本次申请一天年假。")
        capture(p, "11-employee-320")
        hit(p, "提交审批")
        confirm(p)
        visible(p, "办理进度")
        visible(p, "待部门审批")
        assert api.scalar("SELECT count(*) FROM work_applications WHERE title=%s", (title,)) == 1
    with signed_in(browser, api, "manager") as p:
        hit(p, "移动审批")
        hit(p, title)
        visible(p, "审批意见")
        p.locator(".work textarea:visible").first.fill("已核对交接安排")
        hit(p, "同意")
        confirm(p)
        visible(p, "已通过")
        assert api.scalar("SELECT status FROM work_applications WHERE title=%s", (title,)) == 2
        capture(p, "12-approved")
    with signed_in(browser, api, "employee") as p:
        hit(p, "移动审批")
        hit(p, title)
        visible(p, "已通过")
        expect(p.get_by_text("已核对交接安排", exact=False)).to_be_visible()
        assert p.get_by_text("审批意见", exact=True).count() == 0
    api.passed("Separate employee and manager logins, mobile submission and final decision history")


def order_card(p, api, order):
    number = api.scalar("SELECT number FROM orders WHERE id=%s", (order,))
    card = p.locator(".order-list .block:visible").filter(has_text="#" + number[-9:])
    expect(card).to_have_count(1)
    return card


def member_shop(p):
    hit(p, "商城与订水")
    visible(p, "门店可送")


def buy_water(p, kind, count):
    member_shop(p)
    if kind == "ticket":
        hit(p, "水票")
        visible(p, "出示核销码")
    for _ in range(count - 1):
        button(p, "＋")
    if kind == "water":
        capture(p, "22-buyer-water")
    button(p, "购买水票" if kind == "ticket" else "立即订水")
    visible(p, "提交订单")
    visible(p, "合计 " + str(count) + " 件 · 1 笔订单")
    if kind == "water":
        capture(p, "23-order-confirm")
    hit(p, "提交订单")
    visible(p, "收银台")
    visible(p, "支付宝（模拟）")
    assert "微信支付" not in p.locator("body").inner_text()
    assert "银行卡" not in p.locator("body").inner_text()
    if kind == "water":
        capture(p, "24-payment")
    button(p, "支付宝（模拟）")
    with p.expect_response(lambda r: urlparse(r.url).path.endswith("/payment/alipay/confirm")) as paid:
        confirm(p)
    assert paid.value.status == 200
    visible(p, "待核销" if kind == "ticket" else "待发货")


def choose_picture(page, label, file):
    with page.expect_file_chooser() as chooser:
        page.locator(".evidence .add-picture:visible").filter(has_text=label).first.click()
    chooser.value.set_files(file)
    expect(page.locator(".evidence .evidence-image")).to_have_count(1)
    visible(page, "移除")


def write_receipt(page, *, scroll=False):
    hit(page, "请收货人签名 ›")
    pad = page.locator(".receipt-pad").first
    if scroll:
        page.wait_for_timeout(410)
        before = pad.bounding_box()["y"]
        pad.evaluate("el=>el.scrollIntoView({block:'center'})")
        page.wait_for_timeout(380)
        assert before - pad.bounding_box()["y"] > 30, "The test did not actually move the canvas"
    else:
        pad.scroll_into_view_if_needed()
    page.wait_for_timeout(220)
    info = pad.bounding_box()
    assert info and info["width"] > 150 and info["height"] > 60
    touch = page.context.new_cdp_session(page)
    try:
        # Synthetic touch strokes on the real H5 canvas. No image is injected into the app.
        strokes = [
            [(0.2, 0.31), (0.196, 0.62), (0.36, 0.53)],
            [(0.32, 0.15), (0.31, 0.83)],
            [(0.54, 0.16), (0.49, 0.36), (0.42, 0.5)],
            [(0.47, 0.37), (0.69, 0.29), (0.61, 0.53), (0.54, 0.68), (0.39, 0.8)],
            [(0.5, 0.43), (0.56, 0.63), (0.69, 0.75), (0.81, 0.75)],
        ]
        for stroke in strokes:
            for i, (x, y) in enumerate(stroke):
                touch.send(
                    "Input.dispatchTouchEvent",
                    {
                        "type": "touchMove" if i else "touchStart",
                        "touchPoints": [{"x": info["x"] + x * info["width"], "y": info["y"] + y * info["height"]}],
                    },
                )
                page.wait_for_timeout(30)
            touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    finally:
        touch.detach()
    expect(page.locator(".sign-board .guide")).to_have_count(0)
    # Ink must follow the input coordinates, not merely be non-empty. On a
    # short screen the scrollable bottom sheet moves after opening the pad.
    left, top, right, bottom = pad.locator("canvas").evaluate("""el=>{
      const w=el.width,h=el.height,a=el.getContext('2d').getImageData(0,0,w,h).data
      let l=w,r=0,t=h,b=0
      for(let y=0;y<h;y++)for(let x=0;x<w;x++)if(a[(w*y+x)*4+3]>100){
        l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y)
      }
      return [l/w,t/h,r/w,b/h]
    }""")
    assert 0.14 < left < 0.25 and 0.10 < top < 0.2 and 0.75 < right < 0.88 and 0.78 < bottom < 0.9, (
        left,
        top,
        right,
        bottom,
    )


def short_signature(browser, *, local_site=local_site, handset=handset):
    with local_site() as origin:
        for density in (1, 2.5):
            with handset(browser, origin, height=676, density=density) as p:
                p.goto(origin + HUB + "?go=rider", wait_until="networkidle")
                hit(p, "立即接单")
                confirm(p)
                hit(p, "清点装车")
                sheet = p.locator(".sheet")
                units = re.search(r"应装 (\d+) 件", sheet.inner_text())[1]
                sheet.locator("input:visible").first.fill(units)
                hit(p, "确认清点装车")
                hit(p, "出发配送")
                confirm(p)
                button(p, "到户签到")
                confirm(p)
                hit(p, "签收回单")
                choose_picture(p, "拍照回单", ROOT.parent / "liyun-miniapp/static/liyun/water-refill-display.jpg")
                write_receipt(p, scroll=True)
    print("PASS Signature stays under the finger after scrolling the receipt sheet, 390x676 at DPR 1 and 2.5")


def live_rider(browser, api):
    api.query("UPDATE addresses SET coord_system='wgs84' WHERE id=%s", (api.address,))
    with signed_in(browser, api, "demo_user") as p:
        buy_water(p, "water", 2)
        rows = api.query("SELECT id,total_cents,payment_provider FROM orders WHERE kind='water' AND status='paid'")
        assert len(rows) == 1 and rows[0][1:] == (3200, "alipay_sim"), rows
        order = rows[0][0]
    with signed_in(browser, api, "demo_store") as p:
        hit(p, "门店履约")
        visible(p, "交接社区配送")
        capture(p, "13-store")
        hit(p, "交接社区配送")
        confirm(p)
        visible(p, "当前没有匹配的订单")
        assert api.scalar("SELECT status FROM orders WHERE id=%s", (order,)) == "shipped"
    with signed_in(browser, api, "demo_rider") as p:
        queue(p, "待接单")
        visible(p, "立即接单")
        assert "示范路" not in p.locator("body").inner_text()
        hit(p, "立即接单")
        confirm(p)
        visible(p, "清点装车")
        hit(p, "清点装车")
        p.locator(".sheet input:visible").first.fill("2")
        hit(p, "确认清点装车")
        hit(p, "出发配送")
        confirm(p)
        button(p, "到户签到")
        confirm(p)
        visible(p, "签收回单")
        capture(p, "14-checkin")
        hit(p, "签收回单")
        p.locator(".sheet input:visible").nth(0).fill("本人签收")
        p.locator(".sheet input:visible").nth(1).fill("1")
        choose_picture(p, "拍照回单", ROOT.parent / "liyun-miniapp/static/liyun/water-refill-display.jpg")
        write_receipt(p)
        capture(p, "39-signature")
        hit(p, "确认签收回单")
        visible(p, "已收回空桶 1 个")
        capture(p, "15-signed")
        hit(p, "查看签收回单 ›")
        expect(p.locator(".receipt-card .evidence-image")).to_have_count(2)
        assert api.scalar("SELECT COUNT(*) FROM work_attachments WHERE order_id=%s", (order,)) == 2
        assert api.query(
            "SELECT phase,returned_buckets,distance_m FROM delivery_proofs WHERE order_id=%s", (order,)
        )[0] == ("signed", 1, 0)
    with signed_in(browser, api, "demo_user") as p:
        member_shop(p)
        hit(p, "订单")
        card = order_card(p, api, order)
        card.get_by_text("确认收货", exact=True).click()
        confirm(p)
        card.get_by_text("评价订单", exact=True).click()
        p.locator(".drawer textarea:visible").last.fill("送水准时，回桶数量无误。")
        hit(p, "提交评价")
        expect(card.get_by_text("已评价 · 5 星", exact=True)).to_be_visible()
        capture(p, "25-buyer-completed")
        card.get_by_text("查看签收回单 ›", exact=True).click()
        expect(card.locator(".receipt-card .evidence-image")).to_have_count(2)
        visible(p, "现场照片与签名")
        card.locator(".receipt-card").scroll_into_view_if_needed()
        capture(p, "40-signed-images")
        assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (order,)) == 1
        assert (
            api.scalar("SELECT JSON_UNQUOTE(JSON_EXTRACT(review,'$.content')) FROM orders WHERE id=%s", (order,))
            == "送水准时，回桶数量无误。"
        )
    api.passed(
        "Phone customer order and test payment, store handoff, rider loading, geographic check-in, receipt and customer review"
    )


def scanned(image):
    # Read only displayed pixels. In particular do not fall back to an image URL or a stored ticket ID.
    import cv2
    import numpy as np
    import zxingcpp

    expect(image).to_be_visible()
    image.evaluate("el => el.tagName === 'IMG' ? el.decode() : Promise.resolve()")
    for _ in range(4):
        shot = image.screenshot(animations="disabled")
        pixels = cv2.imdecode(np.frombuffer(shot, np.uint8), cv2.IMREAD_GRAYSCALE)
        if pixels is not None:
            # ECI is present in the Java generator's UTF-8 symbols. Use an ECI-aware reader
            # on the actual screenshot, without injecting a synthetic white border.
            code = zxingcpp.read_barcode(pixels, formats=zxingcpp.BarcodeFormat.QRCode)
            if code and code.valid:
                return code.text
        image.page.wait_for_timeout(200)
    raise AssertionError("Visible QR code was not readable")


def print_variants(browser, api):
    """Each printed ticket must have one distinct code, identical across both paper layouts."""
    with desktop(browser, api, "demo_admin") as page:
        hit(page, "纸票管理")
        hit(page, "发放纸票")
        visible(page, "新建水票批次")
        field = page.locator(".el-dialog:visible .el-input-number input")
        field.fill("32")
        field.press("Tab")
        page.get_by_placeholder("仅后台可见").fill("打印版式临时核对")
        hit(page, "生成水票")
        hit(page, "确认发放")
        drawer = page.locator(".el-drawer:visible")
        expect(drawer).to_contain_text("未使用 32 张")
        drawer.locator(".el-drawer__close-btn").click()
        with page.expect_popup() as popup:
            hit(page, "双联打印")
        sheet = popup.value
        try:
            matched = {}
            for selector in ("main.sheet", "main.labels"):
                if matched:
                    sheet.get_by_text("只打二维码标签", exact=True).click()
                images = sheet.locator(selector + " img")
                expect(images).to_have_count(32)
                current = {}
                for image in images.all():
                    title = image.get_attribute("alt")
                    assert title and title.startswith("水票二维码 ") and title not in current
                    value = scanned(image)
                    assert value.startswith(api.origin + "/mall-api/qr/t/")
                    current[title] = value
                assert len(set(current.values())) == 32
                if matched:
                    assert current == matched, "Ticket serial and QR pairs differ between paper layouts"
                matched = current
        finally:
            sheet.close()
    api.passed("32 distinct paper QR codes scanned and matched by serial across 64 on-screen tickets and labels")


def scan_ticket_photo(page, png):
    """Decode the actual ticket image inside H5. Picking a file must never submit a redemption."""
    submissions = []

    def watch(request):
        if request.method == "POST":
            submissions.append(urlparse(request.url).path)

    page.on("request", watch)
    try:
        with page.expect_file_chooser() as chooser:
            hit(page, "拍照或选图")
        chooser.value.set_files({"name": "ticket.png", "mimeType": "image/png", "buffer": png})
        visible(page, "已识别票码，请查询水票，核对后再确认核销。")
        ticket_input = page.locator(".work input:visible").first
        expect(ticket_input).to_have_value(re.compile(r"^[th]=[A-Za-z0-9_-]{4,40}$"))
        # Uni keeps the preceding confirmation dialog title mounted but hidden.
        expect(page.locator(".work .voucher, uni-modal:visible")).to_have_count(0)
        assert not submissions, submissions
        return ticket_input.input_value()
    finally:
        page.remove_listener("request", watch)


def live_tickets(browser, api):
    with desktop(browser, api, "demo_admin") as p:
        hit(p, "纸票管理")
        hit(p, "发放纸票")
        visible(p, "新建水票批次")
        p.get_by_placeholder("仅后台可见").fill("澧水花园社区一批次")
        hit(p, "生成水票")
        hit(p, "确认发放")
        drawer = p.locator(".el-drawer:visible")
        expect(drawer).to_contain_text("未使用 1 张")
        capture(p, "33-paper-batch")
        drawer.locator(".el-drawer__close-btn").click()
        with p.expect_popup() as popup:
            hit(p, "双联打印")
        sheet = popup.value
        try:
            sheet.wait_for_load_state("load")
            visible(sheet, "客户联")
            visible(sheet, "核销联")
            expect(sheet.locator(".serial").first).to_have_text(sheet.locator(".serial").last.inner_text())
            assert sheet.evaluate("""['mascot','waves'].every(asset =>
                performance.getEntriesByType('resource').some(r=>r.name.endsWith('/art/'+asset)&&r.decodedBodySize>0))""")
            batch_id = urlparse(sheet.url).path.split("/")[-2]
            paper = scanned(sheet.locator("main img").first)
            paper_png = sheet.locator("main img").first.screenshot()
            assert paper.startswith(api.origin + "/mall-api/qr/t/")
            capture(sheet, "34-ticket-print")
        finally:
            sheet.close()
    with signed_in(browser, api, "demo_user") as p:
        buy_water(p, "ticket", 3)
        order = api.scalar(
            "SELECT id FROM orders WHERE kind='ticket' AND payment_provider='alipay_sim' AND status='paid'"
        )
        hit(p, "查看水票")
        visible(p, "3 桶")
        capture(p, "26-buyer-tickets")
        hit(p, "出示核销码")
        visible(p, "电子水票核销码")
        code = p.locator(".drawer .mono:visible").inner_text().strip()
        assert code.startswith("h=")
        hit(p, "更换核销码")
        expect(p.locator(".drawer .mono:visible")).not_to_have_text(code)
        code = p.locator(".drawer .mono:visible").inner_text().strip()
        assert code.startswith("h=") and len(code) > 10
        electronic = scanned(p.locator(".drawer .code:visible"))
        electronic_png = p.locator(".drawer .code:visible").screenshot()
        assert electronic == api.origin + "/mall-api/qr/h/" + code[2:]
    with signed_in(browser, api, "demo_rider") as p:
        hit(p, "水票核销")
        visible(p, "查询水票")
        assert scan_ticket_photo(p, paper_png) == "t=" + paper.rsplit("/", 1)[1]
        assert api.scalar("SELECT status FROM paper_tickets WHERE batch_id=%s", (batch_id,)) == "issued"
        hit(p, "查询水票")
        hit(p, "确认核销")
        p.locator("uni-modal .uni-modal__btn_default").click()
        assert api.scalar("SELECT status FROM paper_tickets WHERE batch_id=%s", (batch_id,)) == "issued"
        hit(p, "确认核销")
        confirm(p)
        expect(p.get_by_text("已成功核销 1 桶", exact=False)).to_be_visible()
        assert api.scalar("SELECT status FROM paper_tickets WHERE batch_id=%s", (batch_id,)) == "redeemed"
        # Change type via the image itself, without first selecting the electronic tab.
        assert scan_ticket_photo(p, electronic_png) == code
        assert api.scalar("SELECT COUNT(*) FROM ticket_redemptions WHERE order_id=%s", (order,)) == 0
        hit(p, "查询水票")
        visible(p, "确认核销")
        p.locator(".work input:visible").last.fill("2")
        hit(p, "确认核销")
        confirm(p)
        expect(p.get_by_text("已确认核销 2 桶 · 批次", exact=False)).to_be_visible()
        assert api.scalar("SELECT SUM(quantity) FROM ticket_redemptions WHERE order_id=%s", (order,)) == 2
        after = api.call("/orders/" + order, "demo_user")
        assert after["status"] == "paid" and after["ticket"]["remaining"] == 1
        capture(p, "16-vouchers")
    with signed_in(browser, api, "demo_user") as p:
        member_shop(p)
        hit(p, "水票")
        visible(p, "1 桶")
        visible(p, "最近核销")
        capture(p, "27-tickets-after")
        hit(p, "订单")
        card = order_card(p, api, order)
        card.get_by_text("申请退款", exact=True).click()
        visible(p, "只退尚未核销的水票。提交后暂不可核销，审核通过后未用水票作废。")
        sheet = p.locator(".drawer:visible")
        expect(sheet.get_by_text("假货赔付", exact=True)).to_have_count(0)
        expect(sheet.get_by_text("提交退款申请", exact=True)).to_be_visible()
        hit(p, "关闭")
    with desktop(browser, api, "demo_admin") as p:
        hit(p, "纸票管理")
        hit(p, "票据明细")
        drawer = p.locator(".el-drawer:visible")
        expect(drawer).to_contain_text("已核销 1 张")
        expect(drawer).to_contain_text("唐师傅")
        capture(p, "35-paper-history")
        drawer.locator(".el-drawer__close-btn").click()
    api.passed(
        "H5 reads both QR photos, admin print, simulated Alipay, code refresh, cancel without debit, rider redemptions and history"
    )


def recover_receipt(browser, api):
    """Drop only the first success payload after the local server commits. Retry from a fresh page."""
    order = make_water(api, "receipt-recovery-order", 3, "tickets")
    payment = "/orders/" + order + "/payment/alipay"
    trade = api.call(payment, "demo_user", {})
    assert trade["mode"] == "simulated"
    api.call(payment + "/confirm", "demo_user", {"trade_no": trade["trade_no"]})
    scene = api.call("/water/tickets/holder-code", "demo_user")["scene"]
    receipts = []

    def withhold_first(route):
        response = route.fetch(max_redirects=0)
        assert response.status == 200
        receipts.append(response.json()["data"]["batch_id"])
        if len(receipts) == 1:
            route.fulfill(json={"data": None})
        else:
            route.fulfill(response=response)

    with signed_in(browser, api, "demo_store", 350) as p:
        p.route(api.origin + "/mall-api/staff/water-tickets/redeem", withhold_first)
        hit(p, "水票核销")
        visible(p, "查询水票")
        p.locator(".work input:visible").first.fill(scene)
        hit(p, "查询水票")
        visible(p, "确认核销")
        p.locator(".work input:visible").last.fill("2")
        hit(p, "确认核销")
        confirm(p)
        visible(p, "电子票交付待核对 · 2 桶")
        assert len(receipts) == 1
        assert api.call("/orders/" + order, "demo_user")["ticket"]["remaining"] == 1
        # Reissue a new customer QR so a new delivery using the original code would be rejected.
        assert api.call("/water/tickets/holder-code?refresh=1", "demo_user")["scene"] != scene
        p.reload(wait_until="networkidle")
        visible(p, "电子票交付待核对 · 2 桶")
        visible(p, "批次 " + receipts[0])
        p.locator(".work input:visible").first.fill(scene)
        hit(p, "查询水票")
        visible(p, "已核对，用原编号重试")
        expect(p.locator(".work input:visible").last).to_be_disabled()
        hit(p, "已核对，用原编号重试")
        confirm(p)
        visible(p, "已确认核销 2 桶 · 批次 " + receipts[0])
        expect(p.get_by_text("电子票交付待核对 · 2 桶", exact=True)).to_have_count(0)
        assert len(receipts) == 2 and receipts[0] == receipts[1]
        assert api.query("SELECT COUNT(*),SUM(quantity) FROM ticket_redemptions WHERE order_id=%s",
                         (order,))[0] == (1, 2)
        assert api.call("/orders/" + order, "demo_user")["ticket"]["remaining"] == 1
        assert api.call("/staff/water-tickets/records", "demo_store")["total"] == 1
    api.passed("Store recovers a withheld receipt after page reload and QR rotation without a second debit")


def live_commerce(browser, api):
    with signed_in(browser, api, "demo_user", 350) as p:
        p.goto(api.origin + "/pages/liyun-shop/home", wait_until="networkidle")
        entry = p.locator("uni-button.specialty-entry:visible")
        expect(entry).to_contain_text("澧沄臻品商城")
        entry.evaluate("(button) => button.scrollIntoView({block:'center'})")
        entry.click()
        catalog = p.locator(".catalog-results:visible")
        expect(catalog).to_contain_text("武陵山百花蜜 · 500g")
        expect(catalog).to_contain_text("张家界莓茶 · 春芽")
        capture(p, "28-specialties")
        p.locator(".catalog-panel .search-pill:visible").click()
        p.locator(".search-field input:visible").fill("莓茶")
        p.locator(".search-action:visible").click()
        tea = p.locator(".catalog-results .ly-product-card:visible")
        expect(tea).to_have_count(1)
        expect(tea).to_contain_text("张家界莓茶 · 春芽")
        tea.click()
        expect(p.locator(".drawer:visible")).to_contain_text("张家界莓茶 · 春芽")
        with p.expect_response(api.origin + "/mall-api/cart/items") as added:
            button(p, "加入购物车")
        assert added.value.status == 200
        button(p, "查看购物车")
        visible(p, "共 1 种商品")
        visible(p, "去结算")
        button(p, "＋")
        visible(p, "¥136.00")
        capture(p, "29-customer-cart")
        hit(p, "去结算")
        visible(p, "合计 2 件 · 1 笔订单")
        hit(p, "提交订单")
        button(p, "支付宝（模拟）")
        confirm(p)
        visible(p, "待发货")
        order = api.scalar("SELECT id FROM orders WHERE kind='goods' AND total_cents=13600 AND status='paid'")
        assert not api.call("/cart", "demo_user")["items"]
    with signed_in(browser, api, "demo_merchant") as p:
        hit(p, "商家经营")
        hit(p, "填写发货信息")
        if p.get_by_text("快递发货", exact=True).count():
            hit(p, "快递发货")
        p.locator(".work input:visible").first.fill("ems")
        p.locator(".work input:visible").last.fill("EX12345678")
        hit(p, "确认发货")
        confirm(p)
        visible(p, "当前没有匹配的订单")
        hit(p, "已发货")
        visible(p, "ems · EX12345678")
        capture(p, "17-merchant")
        assert api.scalar("SELECT tracking_no FROM orders WHERE id=%s", (order,)) == "EX12345678"
    with signed_in(browser, api, "demo_user", 320) as p:
        p.goto(api.origin + PROFILE, wait_until="networkidle")
        hit(p, "我的订单")
        visible(p, "ems · EX12345678")
        card = order_card(p, api, order)
        for _ in range(2):
            card.get_by_text("查看物流", exact=True).click()
            visible(p, "模拟数据，仅展示订单履约进度")
            visible(p, "邮政 EMS")
            capture(p, "30-buyer-tracking")
            hit(p, "关闭")
            expect(p.get_by_text("物流进度", exact=True)).to_have_count(0)
        card.get_by_text("确认收货", exact=True).click()
        confirm(p)
        expect(card.get_by_text("评价订单", exact=True)).to_be_visible()
        capture(p, "30-buyer-goods")
        assert api.scalar("SELECT status FROM orders WHERE id=%s", (order,)) == "completed"
    with signed_in(browser, api, "demo_referrer") as p:
        hit(p, "城市与渠道")
        visible(p, "直属团队")
        visible(p, "推广业绩")
        capture(p, "18-channel")
    api.passed(
        "Homepage to specialty shop, search, real cart and checkout, Alipay simulation, merchant tracking and customer receipt, referrer performance"
    )


@contextmanager
def desktop(browser, api, actor):
    assert (WEB / "index.html").exists(), "Build liyun-admin-web first"
    with handset(browser, api.origin, 1440) as p:
        p.set_viewport_size({"width": 1440, "height": 920})
        p.set_default_timeout(max(PAGE_TIMEOUT, 11000))
        p.goto(api.origin + "/operations/#/work", wait_until="networkidle")
        visible(p, "登录岗位账号")
        p.get_by_placeholder("请输入登录账号").fill(actor)
        p.get_by_placeholder("请输入账号密码").fill(api.password)
        p.get_by_role("button", name="登录移动协同").click()
        visible(p, "业务后台已连接")
        yield p
        p.get_by_role("button", name="退出岗位账号").click()
        visible(p, "登录岗位账号")


def new_rider(browser, api):
    import secrets

    username = "rider_local"
    with desktop(browser, api, "demo_admin") as p:
        hit(p, "新增员工或骑手")
        dialog = p.locator(".el-dialog:visible")
        dialog.get_by_text("配送骑手", exact=True).click()
        dialog.get_by_placeholder("新登录账号，至少 3 个字符").fill(username)
        dialog.get_by_placeholder("员工姓名").fill("赵师傅")
        capture(p, "31-new-rider")
        dialog.get_by_role("button", name="创建账号").click()
        one_time = dialog.locator(".issued-code").inner_text().strip()
        dialog.get_by_role("button", name="已记录，查看账号").click()
        visible(p, "赵师傅")
        expect(p.locator(".issued-code:visible")).to_have_count(0)
    with handset(browser, api.origin) as p:
        p.goto(api.origin + HUB, wait_until="networkidle")
        if p.get_by_text("登录同站业务后台", exact=True).count():
            hit(p, "登录同站业务后台")
        inputs = p.locator(".work input:visible")
        inputs.nth(0).fill(username)
        inputs.nth(1).fill(one_time)
        hit(p, "登录工作台")
        visible(p, "修改临时密码")
        secret = secrets.token_hex(16) + "Aa!"
        inputs.nth(0).fill(one_time)
        inputs.nth(1).fill(secret)
        hit(p, "确认修改")
        visible(p, "密码已修改，请重新登录。")
        inputs.nth(0).fill(username)
        inputs.nth(1).fill(secret)
        hit(p, "登录工作台")
        visible(p, "骑手配送")
        visible(p, "水票核销")
        assert p.get_by_text("调度仓储", exact=True).count() == 0
        capture(p, "32-onboarded")
    with signed_in(browser, api, "demo_admin") as p:
        hit(p, "岗位与预算")
        hit(p, "新增员工或骑手")
        p.locator(".drawer input:visible").first.fill("local_colleague")
        p.locator(".drawer input:visible").last.fill("孙悦")
        hit(p, "创建账号")
        visible(p, "临时密码")
        hit(p, "已记录，查看账号")
        visible(p, "孙悦")
        p.locator(".work .field input:visible").first.fill("运营部")
        hit(p, "员工")
        hit(p, "保存岗位")
        confirm(p)
        visible(p, "运营部 · 部门预算")
        assert (
            api.scalar(
                "SELECT department FROM work_staff s JOIN users u ON s.user_id=u.id WHERE u.username='local_colleague'"
            )
            == "运营部"
        )
    api.passed(
        "Admin web creates a rider, mobile initial password change and correct duties; mobile admin adds employee and grants office role"
    )


def cross(browser, api):
    title = "出差申请 · 跨端联办"
    with signed_in(browser, api, "employee") as mobile:
        hit(mobile, "发起申请")
        hit(mobile, "出差")
        visible(mobile, "出差申请")
        inputs = mobile.locator(".work input:visible")
        inputs.nth(0).fill(title)
        inputs.nth(1).fill("长沙")
        inputs.nth(2).fill("5000.01")
        mobile.locator(".work textarea:visible").first.fill("对接长沙门店并复核合同")
        voucher = mobile.context.new_page()
        try:
            voucher.set_content("""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
            <div style="background:#f3faf7;color:#154f46;padding:20px;font:15px/1.85 Microsoft Yahei">
            <strong>澧沄臻品　·　差旅行程单</strong><span style="float:right;font-size:12px">模拟数据</span>
            <h2>张家界　→　长沙</h2>
            <hr>申请人　陈悦　　　运营部<br>事　由　长沙门店走访与合同复核<br>预　算　¥5,000.01</div>""")
            picture = voucher.locator("div").screenshot()
        finally:
            voucher.close()
        choose_picture(mobile, "添加图片", {"name": "trip.png", "mimeType": "image/png", "buffer": picture})
        mobile.locator(".evidence").scroll_into_view_if_needed()
        capture(mobile, "41-application-image")
        hit(mobile, "提交审批")
        confirm(mobile)
        visible(mobile, "办理进度")
        visible(mobile, "待部门审批")
        with desktop(browser, api, "manager") as web:
            hit(web, title)
            visible(web, "审批意见")
            thumbnail = web.locator(".el-drawer .el-image img:visible").first
            expect(thumbnail).to_be_visible()
            assert thumbnail.evaluate("el=>el.decode().then(()=>el.naturalWidth>100)")
            thumbnail.click()
            expect(web.locator(".el-image-viewer__img:visible")).to_be_visible()
            capture(web, "42-review-image")
            web.keyboard.press("Escape")
            expect(web.locator(".el-image-viewer__wrapper:visible")).to_have_count(0)
            web.get_by_placeholder("退回、驳回或撤回时请填写原因").fill("同意前往，费用请财务复核")
            capture(web, "19-web-approval")
            web.locator(".el-drawer:visible").get_by_role("button", name="同意", exact=True).click()
            hit(web, "确认办理")
            expect(web.get_by_text("办理成功", exact=False)).to_be_visible()
            assert api.scalar("SELECT stage FROM work_applications WHERE title=%s", (title,)) == "finance"
        with signed_in(browser, api, "finance") as reviewer:
            queue(reviewer, "待我审批")
            hit(reviewer, title)
            expect(reviewer.locator(".evidence .evidence-image")).to_have_count(1)
            expect(reviewer.get_by_text("同意前往", exact=False)).to_be_visible()
            hit(reviewer, "同意")
            confirm(reviewer)
            visible(reviewer, "已通过")
        mobile.reload(wait_until="networkidle")
        visible(mobile, "已通过")
        assert (
            api.scalar(
                "SELECT count(*) FROM work_actions x JOIN work_applications a ON a.id=x.application_id WHERE a.title=%s",
                (title,),
            )
            == 3
        )
    api.passed("Employee H5 -> manager web (cookie and CSRF) -> finance H5 -> applicant H5, one shared audit trail")
    with desktop(browser, api, "demo_admin") as p:
        p.get_by_placeholder("输入员工登录账号").fill("employee")
        hit(p, "查询员工")
        visible(p, "保存岗位")
        capture(p, "20-web-staff")
    key = make_water(api, "phone-station", 2)
    api.call("/orders/" + key + "/sandbox-pay", "demo_user", {})
    api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
    with desktop(browser, api, "dispatcher") as p:
        visible(p, "指派骑手")
        with p.expect_response(lambda res: "filter=pool" in res.url) as result:
            hit(p, "待派单")
        assert result.value.status == 200
        visible(p, "指派骑手")
        with p.expect_response(lambda res: "filter=all" in res.url):
            p.locator(".el-radio-group").get_by_text("全部", exact=True).click()
        hit(p, "指派骑手")
        p.locator(".el-dialog:visible .el-select").first.click()
        p.locator(".el-select-dropdown__item:visible").filter(has_text="彭师傅").first.click()
        hit(p, "确认指派骑手")
        visible(p, "撤销指派")
        capture(p, "21-web-dispatch")
    with signed_in(browser, api, "warehouse") as p:
        queue(p, "待装车")
        expect(p.locator(".tab.active")).to_have_text("待装车")
        hit(p, "清点装车")
        p.locator(".sheet input:visible").first.fill("2")
        hit(p, "确认清点装车")
        visible(p, "暂无符合条件的任务")
        hit(p, "全部")
        visible(p, "待出发")
    with signed_in(browser, api, "rider2") as p:
        expect(p.locator(".queue")).to_have_count(1)
        capture(p, "38-rider-entry")
        queue(p, "配送中")
        expect(p.locator(".tab.active")).to_have_text("配送中")
        visible(p, "出发配送")
    assert api.query("SELECT phase,loaded_units FROM delivery_proofs WHERE order_id=%s", (key,))[0] == ("loaded", 2)
    api.passed("Web staff lookup and Web dispatcher -> mobile warehouse -> assigned mobile rider")


def inbox_search(browser, api):
    title = "石门水站 · 调休交接"
    item = api.call(
        APPS, "employee", {"form": {**F, "title": title, "leave_type": "调休"}, "idempotency_key": "old-search-ui"}
    )
    # Place one item on the second page of both clients regardless of clock granularity.
    api.query("UPDATE work_applications SET updated_at=UNIX_TIMESTAMP()-86400 WHERE id=%s", (item["id"],))
    for n in range(32):
        api.call(
            APPS,
            "employee",
            {"form": {**F, "title": f"排班调整 · 第 {n + 1} 组"}, "idempotency_key": f"inbox-ui-{n:02d}"},
        )
    with signed_in(browser, api, "manager", 320) as phone:
        hit(phone, "移动审批")
        visible(phone, "加载更多")
        expect(phone.get_by_text(title, exact=True)).to_have_count(0)
        search = phone.locator(".work .search input:visible").first
        search.fill("石门水站")
        hit(phone, "搜索")
        visible(phone, title)
        expect(phone.locator(".work .banner-title")).to_have_text("待我审批 1")
        expect(phone.locator(".review-card")).to_have_count(1)
        capture(phone, "43-search-mobile")
        hit(phone, title)
        visible(phone, "审批意见")
        button(phone, "返回列表")
        visible(phone, title)
        expect(search).to_have_value("石门水站")
        hit(phone, "清空")
        visible(phone, "加载更多")
        expect(search).to_have_value("")
        search.fill("排班调整")
        hit(phone, "搜索")
        expect(phone.locator(".results")).to_contain_text("排班调整")
        hit(phone, "加载更多")
        expect(phone.locator(".work .banner-title")).to_have_text("待我审批 32")
        expect(phone.locator(".review-card")).to_have_count(32)
        expect(phone.get_by_text(title, exact=True)).to_have_count(0)
    with desktop(browser, api, "manager") as web:
        expect(web.locator(".el-table__body tr.el-table__row")).to_have_count(20)
        expect(web.get_by_text(title, exact=True)).to_have_count(0)
        query = web.get_by_placeholder("标题、申请人、部门或类型")
        query.fill("石门水站")
        query.press("Enter")
        visible(web, title)
        expect(web.locator(".el-table__body tr.el-table__row")).to_have_count(1)
        capture(web, "44-search-admin")
        query.fill("排班调整")
        web.get_by_role("button", name="搜索", exact=True).click()
        expect(web.locator(".el-table__body tr.el-table__row")).to_have_count(20)
        web.get_by_role("button", name="下一页", exact=True).click()
        expect(web.locator(".el-table__body tr.el-table__row")).to_have_count(12)
        expect(query).to_have_value("排班调整")
        hit(web, "待补件")
        expect(query).to_have_value("")
        visible(web, "没有符合条件的申请")
    api.passed("Mobile and Web find an older application beyond page one, preserve filters and clear on tab change")


def nav(page, expected, current):
    dock = page.locator(".crew-dock:visible").last
    expect(dock).to_be_visible()
    links = dock.locator(".crew-link")
    expect(links).to_have_count(len(expected))
    assert links.evaluate_all("nodes=>nodes.map(n=>n.getAttribute('aria-label'))") == expected
    expect(dock.locator(".crew-current")).to_have_attribute("aria-label", current)
    assert dock.evaluate("""e=>{const b=e.getBoundingClientRect();return b.width<=innerWidth+1 &&
      Math.abs(b.bottom-innerHeight)<2 && [...e.children].every(n=>n.clientWidth>=44&&n.clientHeight>=40)}""")


def bar(page, label):
    page.locator(".crew-dock:visible").last.locator('.crew-link[aria-label="' + label + '"]').click()


def check_map(page, cards, before):
    """Use real UI events, with location permission revoked and no trip data from a map service."""
    page.context.clear_permissions()
    external = []
    map_origin = urlparse(page.url)
    page.on("request", lambda req: external.append(req.resource_type)
            if urlparse(req.url).scheme in ("http", "https") and (urlparse(req.url).scheme, urlparse(req.url).netloc) != (map_origin.scheme, map_origin.netloc) else None)
    origin = page.url
    page.evaluate("""() => {
      window.beforeSketch=JSON.stringify(localStorage);
      window.mapLocationCount=0;
      for (const method of ['getCurrentPosition','watchPosition']) {
        navigator.geolocation[method]=()=>{window.mapLocationCount++; throw new Error('Unexpected map location')}
      }
    }""")
    cards.first.locator(".go-map").click()
    dialog = page.locator(".ride-dialog:visible")
    expect(dialog.locator(".ride-address")).to_have_text(before[1])
    expect(dialog.locator("a")).to_have_count(0)
    expect(dialog.locator(".ride-instruction")).to_have_text("准备出发")
    expect(dialog.locator(".map-flag")).to_have_text("模拟地图")
    assert dialog.locator(".map-base img").evaluate("async i=>{await i.decode();return i.naturalWidth>0}")
    expect(dialog.locator(".map-pin")).to_have_count(2)
    play = dialog.locator(".ride-play")
    play.click()
    rider = dialog.locator(".moving-courier")
    expect(rider).to_be_visible()
    assert rider.locator("img").evaluate("async i=>{await i.decode();return i.naturalWidth>0}")
    start = rider.bounding_box()
    expect(play).to_have_text("暂停模拟")
    # Wait for the courier to reach the bridge.
    meter = dialog.locator(".ride-meter > *")
    expect(meter).to_have_attribute("style", re.compile(r"width:\s*[45]\d%"), timeout=10500)
    mid = rider.bounding_box()
    assert mid["x"] > start["x"] + 75
    assert rider.evaluate("""el=>{
        const b=el.getBoundingClientRect()
        const top=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)
        return top===el || el.contains(top)
    }"""), "Rider hidden behind the route"
    capture(page, "49-map")
    play.click()
    expect(play).to_have_text("继续模拟")
    frozen = meter.get_attribute("style")
    page.wait_for_timeout(430)
    assert frozen == meter.get_attribute("style")
    play.click()
    expect(dialog).to_contain_text("模拟到达终点", timeout=11500)
    expect(play).to_have_text("重新模拟")
    expect(rider).to_have_count(0)
    play.click()
    expect(rider).to_be_visible()
    dialog.locator(".ride-exit").click()
    expect(dialog).to_have_count(0)
    page.locator(".start-first:visible").click()
    expect(dialog.locator(".ride-address")).to_have_text(before[1])
    expect(play).to_have_text("开始模拟")
    dialog.locator(".ride-close").click()
    cards.last.locator(".go-map").click()
    expect(dialog.locator(".ride-address")).to_have_text(before[0])
    dialog.locator(".ride-close").click()
    assert page.url == origin and len(page.context.pages) == 1 and not external
    assert page.evaluate("window.mapLocationCount===0 && window.beforeSketch===JSON.stringify(localStorage)")
    print("PASS Local map moves, pauses, resumes, arrives and replays without requests, GPS or task mutation", flush=True)


def local_navigation(browser, *, local_site=local_site, handset=handset):

    rider = ["工作台", "配送", "核销", "路线", "我的"]
    review = ["工作台", "审批", "申请", "进度", "我的"]
    with local_site() as origin, handset(browser, origin, 390) as page:
        page.goto(origin + HUB, wait_until="networkidle")
        nav(page, review, "工作台")
        hit(page, "切换身份")
        visible(page, "城市负责人")
        capture(page, "45-identities")
        hit(page, "配送与站点")
        page.locator(".role-item:visible").first.click()
        visible(page, "骑手工作台")
        nav(page, rider, "工作台")
        expect(page.locator(".action-row:visible")).to_have_count(3)
        expect(page.locator(".rider-today")).to_be_visible()
        capture(page, "46-rider-desk")
        bar(page, "配送")
        visible(page, "立即接单")
        nav(page, rider, "配送")
        expect(page.locator(".go-map:visible")).to_have_count(0)
        hit(page, "立即接单")
        confirm(page)
        visible(page, "清点装车")
        bar(page, "路线")
        visible(page, "送达清单")
        nav(page, rider, "路线")
        cards = page.locator(".stop-card:visible")
        expect(cards).to_have_count(2)
        before = cards.locator(".sub").all_text_contents()
        assert len(set(before)) == 2
        end_pin = page.locator(".overview-map:visible .destination")
        initial_pin = end_pin.get_attribute("style")
        initial_area = cards.first.locator(".main-stop").inner_text()
        expect(page.locator(".overview-title:visible")).to_contain_text(initial_area)
        cards.first.locator('[aria-label="下移一站"]').click()
        expect(cards.first.locator(".sub")).to_have_text(before[1])
        expect(page.locator(".overview-title:visible")).to_contain_text(cards.first.locator(".main-stop").inner_text())
        assert end_pin.get_attribute("style") != initial_pin
        capture(page, "47-stops")
        bar(page, "我的")
        visible(page, "当前岗位")
        nav(page, rider, "我的")
        capture(page, "48-rider-profile")
        bar(page, "路线")
        expect(cards.first.locator(".sub")).to_have_text(before[1])
        check_map(page, cards, before)
        hit(page, "恢复默认")
        expect(cards.first.locator(".sub")).to_have_text(before[0])
        cards.first.locator(".decision .btn").click()
        visible(page, "来自配送路线")
        expect(page.locator(".task:visible")).to_have_count(1)
        expect(page.locator(".task:visible")).to_contain_text(before[0])
        page.locator(".task:visible .go-map").click()
        expect(page.locator(".ride-dialog:visible .ride-address")).to_have_text(before[0])
        page.locator(".ride-dialog:visible .ride-play").click()
        expect(page.locator(".moving-courier:visible")).to_have_count(1)
        page.locator(".ride-dialog:visible .ride-exit").click()
        expect(page.locator(".ride-dialog:visible")).to_have_count(0)
        assert page.evaluate("window.mapLocationCount===0")
        hit(page, "查看全部在送订单 ›")
        expect(page.locator(".task:visible")).to_have_count(2)
        bar(page, "核销")
        visible(page, "查询水票")
        nav(page, rider, "核销")
        bar(page, "工作台")
        visible(page, "骑手工作台")
        nav(page, rider, "工作台")
        hit(page, "切换身份")
        hit(page, "员工与审批")
        hit(page, "财务复核员")
        visible(page, "社区水站对账交通费")
        nav(page, review, "工作台")
        hit(page, "社区水站对账交通费")
        visible(page, "票据已核对")
        button(page, "返回列表")
        visible(page, "社区水站对账交通费")
        hit(page, "请假")
        visible(page, "没有匹配的申请")
        hit(page, "报销")
        visible(page, "社区水站对账交通费")
        print("PASS Rider dock, independent stops, embedded ride simulation, focus and specialist filters", flush=True)
    with local_site() as origin, handset(browser, origin, 320, height=640) as page:
        page.goto(origin + HUB, wait_until="networkidle")
        hit(page, "年假申请 · 3 天")
        visible(page, "交接已确认")
        bar_buttons = page.locator(".opinions .dock .btn")
        expect(bar_buttons).to_have_count(3)
        assert bar_buttons.evaluate_all("""nodes=>nodes.every(n=>{let b=n.getBoundingClientRect();
          return b.y>=0&&b.bottom<=innerHeight+1&&b.width>=70&&b.right<=innerWidth+1})""")
        hit(page, "交接已确认")
        expect(page.locator("textarea:visible")).to_have_value("交接已确认")
        page.locator(".quick-notes").scroll_into_view_if_needed()
        button(page, "同意")
        modal = page.locator("uni-modal:visible")
        expect(modal).to_contain_text("陈悦")
        expect(modal).to_contain_text("2026-12-20")
        expect(modal).to_contain_text("交接已确认")
        confirm(page)
        visible(page, "查看下一单 ›")
        hit(page, "查看下一单 ›")
        visible(page, "门店巡检差旅报销")
        expect(page.locator("textarea:visible")).to_have_value("")
        expect(page.locator(".review-detail")).to_contain_text("¥328.00")
        button(page, "返回列表")
        nav(page, review, "审批")
        bar(page, "申请")
        visible(page, "申请内容")
        nav(page, review, "申请")
        bar(page, "进度")
        visible(page, "我的申请")
        nav(page, review, "进度")
        print(
            "PASS Small phone decision toolbar, confirmation, next pending request and application tabs", flush=True
        )


def live_navigation(browser, api):
    from preview import populate

    populate(api)
    review = ["工作台", "审批", "申请", "进度", "我的"]
    with signed_in(browser, api, "city_lead") as lead:
        visible(lead, "部门概览")
        nav(lead, review, "工作台")
        expect(lead.locator(".recent-row")).to_have_count(1)
        capture(lead, "50-city-desk")
        lead.goto(api.origin + PROFILE, wait_until="networkidle")
        expect(lead.locator(".quick-work")).to_contain_text("移动审批")
        expect(lead.locator(".quick-work")).to_contain_text("部门概览")
        expect(lead.locator(".quick-work")).not_to_contain_text("骑手配送")
        capture(lead, "51-connected-profile")
        hit(lead, "移动审批")
        visible(lead, "家庭事务")
        nav(lead, review, "审批")
        with lead.expect_response(lambda res: "kind=expenses" in res.url) as result:
            hit(lead, "报销")
        assert result.value.status == 200
        visible(lead, "没有匹配的申请")
        with lead.expect_response(lambda res: "kind=leave" in res.url):
            hit(lead, "请假")
        visible(lead, "家庭事务")
        hit(lead, "家庭事务")
        visible(lead, "审批意见")
        hit(lead, "交接已确认")
        expect(lead.locator("textarea:visible")).to_have_value("交接已确认")
        lead.locator(".quick-notes").evaluate("e=>e.scrollIntoView({block:'center'})")
        capture(lead, "52-opinion")
        button(lead, "同意")
        confirm(lead)
        visible(lead, "待人事复核")
        expect(lead.locator(".timeline")).to_contain_text("交接已确认")
    with signed_in(browser, api, "manager") as manager:
        expect(manager.locator(".queue:visible")).to_have_count(0)
        bar(manager, "审批")
        visible(manager, "暂时没有待办")
    with signed_in(browser, api, "observer") as reader:
        nav(reader, ["工作台", "概览", "我的"], "工作台")
        expect(reader.locator(".action-row")).to_have_count(1)
        expect(reader.locator(".action-row")).to_contain_text("部门概览")
        bar(reader, "概览")
        visible(reader, "审批进度")
        nav(reader, ["工作台", "概览", "我的"], "概览")
        expect(reader.locator(".banner-title")).to_have_text("本月 2 件")
        expect(reader.locator(".work")).not_to_contain_text("陈悦")
        capture(reader, "53-department")
    with desktop(browser, api, "observer") as reader:
        visible(reader, "刷新概览")
        expect(reader.locator(".department-stats .el-statistic").first).to_contain_text("2")
        expect(reader.locator(".live-area")).not_to_contain_text("陈悦")
        expect(reader.locator(".el-table__body tr.el-table__row")).to_have_count(2)
        capture(reader, "54-department-web")
    with desktop(browser, api, "demo_admin") as admin:
        admin.get_by_placeholder("输入员工登录账号").fill("observer")
        hit(admin, "查询员工")
        visible(admin, "保存岗位")
        grants = admin.locator(".mobile-grants")
        expect(grants.locator(".el-tag")).to_have_count(1)
        expect(grants).to_contain_text("部门概览")
        hit(admin, "城市负责人")
        expect(grants).to_contain_text("待我审批")
        expect(grants).to_contain_text("待补件")
        capture(admin, "55-permission-preview")
        # Deliberately leave this change unsaved. Only a permission preview was requested.
    assert api.call("/work/me", "observer")["duties"] == ["observer"]
    api.passed(
        "City lead from phone profile, scoped shared queue, read-only department board and Web grant preview"
    )


def live(browser, api):
    live_office(browser, api)
    return_cycle(browser, api)
    live_rider(browser, api)
    live_tickets(browser, api)
    live_commerce(browser, api)
    cross(browser, api)
    new_rider(browser, api)
    inbox_search(browser, api)
    print_variants(browser, api)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--only",
        choices=["local", "server", "cross", "rider", "inbox", "signature", "navigation", "dock", "grants", "print", "tickets", "receipt", "commerce"],
    )
    args = parser.parse_args()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            if args.only in (None, "local"):
                demo(browser)
            if args.only in (None, "local", "signature"):
                short_signature(browser)
            if args.only in (None, "navigation", "dock"):
                local_navigation(browser)
            if args.only in (None, "navigation", "grants"):
                with application(static_dir=ASSETS) as api:
                    live_navigation(browser, api)
            if args.only not in ("local", "signature", "navigation", "dock", "grants"):
                with application(static_dir=ASSETS) as api:
                    handler = {"rider": live_rider, "cross": cross, "inbox": inbox_search,
                               "print": print_variants, "tickets": live_tickets, "receipt": recover_receipt,
                               "commerce": live_commerce}
                    handler.get(args.only, live)(browser, api)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
