"""One local, disposable mall for both clients. Serves built files and proxies the fixture only."""

import argparse
import datetime
import http.client
import json
import mimetypes
import os
import threading
import urllib.parse
import webbrowser
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from accounts import ACCOUNT_GUIDE
from application import ROOT, application
from business import APPS, DEL, F, goods, make_water

MOBILE = ROOT.parent / "liyun-miniapp/dist/build/h5"
ADMIN = ROOT.parent / "liyun-admin-web/dist"
HUB = "/pages/liyun-work/index"
PHONE = "/phone"
GUIDE = ROOT / "verification/phone.html"
DESK = "/operations/#/work"


def phone_page():
    template = GUIDE.read_text(encoding="utf8")
    if template.count("__ROLES_JSON__") != 1:
        raise ValueError("Missing account guide in preview")
    roles = json.dumps(ACCOUNT_GUIDE, ensure_ascii=False).replace("</", "<\\/")
    return template.replace("__ROLES_JSON__", roles).encode("utf8")


class LocalPortal(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if self.headers.get("Host") != host or (origin and origin != "http://" + host):
            return self.send_error(403)
        if self.path.startswith("/mall-api/"):
            return self.proxy()
        if self.command not in ("GET", "HEAD"):
            return self.send_error(405)
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if path in ("/", "/operations"):
            self.send_response(302)
            self.send_header("Location", PHONE if path == "/" else DESK)
            self.end_headers()
            return
        if path in (PHONE, PHONE + "/"):
            content = phone_page()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path.startswith("/operations/"):
            root = ADMIN.resolve()
            relative = path[len("/operations/") :] or "index.html"
        else:
            root = MOBILE.resolve()
            # Subpackage images and videos live next to the extensionless UniApp routes.
            route = path.startswith("/pages/") and not os.path.splitext(path)[1]
            relative = "index.html" if route else path[1:]
        if any(s in relative for s in ("\\", ":", "\0")):
            return self.send_error(404)
        target = (root / relative).resolve()
        if not target.is_relative_to(root) or not target.is_file() or target.suffix.lower() == ".map":
            return self.send_error(404)
        content = target.read_bytes()
        mime = {".js": "application/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8"}.get(
            target.suffix
        )
        self.send_response(200)
        self.send_header("Content-Type", mime or mimetypes.guess_type(str(target))[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "connect-src 'self' blob:; img-src 'self' data: blob:; frame-ancestors "
            + ("'self'" if path.startswith("/pages/") else "'none'"),
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def proxy(self):
        if self.headers.get("Transfer-Encoding") or not self.headers.get("Content-Length", "0").isdigit():
            return self.send_error(400)
        size = int(self.headers.get("Content-Length", 0))
        if size > 16 * 1024 * 1024:
            return self.send_error(413)
        allowed = {"authorization", "content-type", "cookie", "x-csrf-token", "accept", "origin", "user-agent"}
        headers = {k: v for k, v in self.headers.items() if k.lower() in allowed}
        data = self.rfile.read(size) if size else None
        backend = http.client.HTTPConnection("127.0.0.1", self.server.backend_port, timeout=30)
        try:
            backend.request(self.command, self.path, data, headers)
            response = backend.getresponse()
            payload = response.read()
            self.send_response(response.status)
            for key, value in response.getheaders():
                if key.lower() in (
                    "content-type",
                    "content-disposition",
                    "set-cookie",
                    "cache-control",
                    "x-content-type-options",
                    "content-security-policy",
                    "x-frame-options",
                    "referrer-policy",
                ):
                    self.send_header(key, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(payload)
        finally:
            backend.close()

    do_HEAD = do_POST = do_DELETE = do_PATCH = do_PUT = do_GET


def populate(api):
    """Seed just this disposable preview with ready-to-use queues via the business API."""
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    api.call(
        "/work/budget",
        "demo_admin",
        {"department": "运营部", "city_id": api.city, "period": today.strftime("%Y-%m"), "limit_cents": 3000000},
        "PUT",
    )
    leave = {**F, "start": str(today + datetime.timedelta(days=2)), "end": str(today + datetime.timedelta(days=4))}
    api.call(APPS, "employee", {"idempotency_key": "starter-leave", "form": leave})
    bill = api.call(
        APPS,
        "employee",
        {
            "idempotency_key": "starter-expense",
            "form": {
                "kind": "expenses",
                "title": "澧水花园水站物料报销",
                "reason": "更新门店价签和订水指引",
                "category": "办公",
                "invoice": "LY-LOCAL-001",
                "payee": "陈悦",
                "date": str(today),
                "amount_cents": 16850,
            },
        },
    )
    api.call(
        APPS + "/" + bill["id"] + "/decision",
        "manager",
        {"action": "approve", "version": bill["version"], "note": "物料已验收"},
    )
    for index in range(3):
        key = make_water(api, f"starter-water-{index}", index + 1)
        api.call("/orders/" + key + "/sandbox-pay", "demo_user", {})
        if index:
            api.call("/store/orders/" + key + "/dispatch", "demo_store", {})
        if index == 2:
            api.call(DEL + "/" + key, "demo_rider", {"action": "accept"})
    specialty = api.call("/orders", "demo_user", goods(api, "starter-specialty"))["orders"][0]["id"]
    electronic = make_water(api, "starter-ticket", 3, "tickets")
    for key in (specialty, electronic):
        api.call("/orders/" + key + "/sandbox-pay", "demo_user", {})
    api.call(
        "/admin/paper-tickets/batches",
        "demo_admin",
        {
            "store_id": api.store,
            "product_id": api.water,
            "quantity": 2,
            "note": "澧水花园 · 本机模拟数据",
            "idempotency_key": "starter-paper",
        },
    )
    for reviewer in ("manager", "finance"):
        assert len(api.call(APPS, reviewer)) == 1
    for tab in ("mine", "pool"):
        assert len(api.call(DEL + "?tab=" + tab, "demo_rider")) == 1


def specialist_examples(api):
    """Prepare every professional inbox using ordinary submissions and decisions on temporary data."""
    day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    dates = {"start": str(day + datetime.timedelta(days=3)), "end": str(day + datetime.timedelta(days=5))}
    samples = [
        ("hr_staff", "轮休交接与年假", {**F, **dates, "leave_type": "年假"}, ["manager"]),
        (
            "buyer",
            "莓茶礼盒采购",
            {
                "kind": "purchase",
                "date": str(day),
                "category": "包装",
                "item": "莓茶双罐礼盒",
                "supplier": "武陵山包装厂",
                "quantity": 100,
                "price_cents": 980,
            },
            ["manager"],
        ),
        (
            "legal",
            "水站合作协议用章",
            {
                "kind": "seal",
                "date": str(day),
                "seal": "合同章",
                "document": "社区水站合作协议",
                "direction": "对外送达",
                "copies": 2,
            },
            ["manager"],
        ),
        (
            "risk",
            "城市经销合作协议",
            {
                "kind": "contracts",
                **dates,
                "category": "合作协议",
                "revision": "V2",
                "amount_cents": 12500000,
                "risk": "高",
                "counterparty": "永定经销服务部",
            },
            ["manager", "legal"],
        ),
        (
            "budget",
            "仓储货架采购超预算",
            {
                "kind": "purchase",
                "date": str(day),
                "category": "仓储设备",
                "item": "重型货架",
                "supplier": "澧水仓储设备厂",
                "quantity": 20,
                "price_cents": 160000,
            },
            [],
        ),
    ]
    for reviewer, title, sample, route in samples:
        form = {**sample, "title": title, "reason": "水站与特产仓备货及排班安排"}
        row = api.call(APPS, "employee", {"idempotency_key": "preview-" + reviewer, "form": form})
        for signer in route:
            assert row["stage"] == signer
            row = api.call(
                APPS + "/" + row["id"] + "/decision",
                signer,
                {
                    "action": "approve",
                    "version": row["version"],
                    "note": "合同条款已核对" if signer == "legal" else "部门已核对，转专业复核",
                },
            )
        assert row["stage"] == ("hr" if reviewer == "hr_staff" else reviewer)
    for actor in ("manager", "city_lead", "hr_staff", "finance", "buyer", "legal", "risk", "budget"):
        [pending] = api.call(APPS, actor)
        assert pending["can_review"] and pending["stage"] == {"hr_staff": "hr", "city_lead": "manager"}.get(
            actor, actor
        )


@contextmanager
def portal(port=0):
    for path in (GUIDE, MOBILE / "index.html", ADMIN / "index.html", ROOT / "target/mall-backend-1.0.0.jar"):
        if not path.is_file():
            raise FileNotFoundError(f"请先运行构建脚本。缺少 {path}")
    with (
        ThreadingHTTPServer(("127.0.0.1", port), LocalPortal) as server,
        application(client_port=server.server_port, flow=True) as api,
    ):
        # The browser supplies WGS84. Use an explicit synthetic WGS84 destination in
        # this disposable H5 portal only. WeChat's independent GCJ02 seed is unchanged.
        api.query(
            "UPDATE addresses SET latitude=29.117,longitude=110.479,coord_system='wgs84' WHERE id=%s",
            (api.address,),
        )
        populate(api)
        specialist_examples(api)
        server.backend_port = api.port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", api
        finally:
            server.shutdown()
            thread.join()


def smoke(origin, api):
    # Log in with the credentials shown by the launcher, not just the API fixture sessions.
    roles = {
        "demo_user": "user",
        "demo_admin": "admin",
        "demo_store": "store",
        "demo_rider": "rider",
        "rider2": "rider",
        "demo_merchant": "merchant",
        "demo_referrer": "user",
    }
    duties = {
        k: k
        for k in [
            "city_lead",
            "observer",
            "employee",
            "manager",
            "buyer",
            "legal",
            "finance",
            "budget",
            "risk",
            "warehouse",
            "dispatcher",
        ]
    }
    duties["hr_staff"] = "hr"
    assert {row[1] for row in ACCOUNT_GUIDE} == set(roles) | set(duties)
    for name in [*roles, *duties]:
        user = api.login(name)
        me = api.call("/work/me", name)
        assert me["id"] == user["id"] and me["role"] == roles.get(name, "user"), (name, me["role"])
        if name in duties:
            assert me["duties"] == [duties[name]], name
        if name == "demo_referrer":
            assert me["channel"]
    print(
        "PASS All",
        len(roles) + len(duties),
        "listed preview accounts authenticated with matching identities and duties",
    )

    # No mocked responses. Exercise same-origin deep links and both logins.
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            context = browser.new_context(
                geolocation={"latitude": 29.117, "longitude": 110.479}, permissions=["geolocation"]
            )
            context.route(
                "**/*",
                lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort(),
            )
            failures = []
            mobile = context.new_page()
            desktop = context.new_page()
            guide = context.new_page()
            for page in [mobile, desktop, guide]:
                page.on("response", lambda r: failures.append(r.status) if r.status >= 400 else None)
                page.on("pageerror", lambda e: failures.append(str(e)[:150]))
                page.set_default_timeout(12000)
            desktop.goto(origin + DESK)
            desktop.get_by_placeholder("请输入登录账号").fill("demo_admin")
            desktop.get_by_placeholder("请输入账号密码").fill(api.password)
            desktop.get_by_role("button", name="登录移动协同").click()
            desktop.get_by_placeholder("输入员工登录账号").fill("employee")
            desktop.get_by_text("查询员工", exact=True).click()
            expect(desktop.get_by_text("陈悦", exact=True)).to_be_visible()
            # Change a route in the disposable lab and check both the real API and the reloaded view.
            desktop.locator(".el-radio-button").filter(has_text="审批流程").click()
            settings = desktop.locator(".flow-settings")
            expect(settings.locator("nav button")).to_have_count(7)
            expect(settings.get_by_role("button", name="发布流程")).to_be_disabled()
            settings.get_by_role("button", name="人事复核", exact=True).click()
            settings.get_by_role("button", name="法务复核", exact=True).click()
            settings.get_by_role("button", name="上移").last.click()
            expect(settings.locator(".review").first).to_contain_text("法务复核")
            settings.get_by_role("button", name="发布流程").click()
            desktop.locator(".el-message-box").get_by_role("button", name="发布", exact=True).click()
            expect(settings.locator("nav button").first).to_contain_text("第 1 版")
            rules = api.call("/work/flows", "demo_admin")
            assert rules["enabled"] is True
            leave = next(item for item in rules["rules"] if item["kind"] == "leave")
            assert leave["roles"] == ["legal", "hr"] and leave["revision"] == 1
            desktop.reload(wait_until="networkidle")
            desktop.locator(".el-radio-button").filter(has_text="审批流程").click()
            expect(settings.locator(".review")).to_have_count(2)
            expect(settings.locator(".review").first).to_contain_text("法务复核")
            expect(settings.locator(".review").last).to_contain_text("人事复核")
            expect(settings.get_by_role("button", name="发布流程")).to_be_disabled()
            print("PASS Local admin reorders and publishes a Flowable approval chain, verified by API and reload")
            guide.set_viewport_size({"width": 1440, "height": 900})
            guide.goto(origin + "/", wait_until="networkidle")
            expect(guide).to_have_url(origin + PHONE)
            panel = guide.frame_locator("iframe")
            expect(panel.get_by_text("登录同站业务后台", exact=True)).to_be_visible()
            assert api.password not in guide.content()
            expect(guide.locator("#account")).to_have_value("demo_rider")
            expect(guide.locator(".right a[target]")).to_have_attribute("href", DESK)
            expect(guide.locator(".bar a")).to_have_attribute("href", HUB)
            preview = ROOT / "target/verification-results/phone-preview.png"
            preview.parent.mkdir(parents=True, exist_ok=True)
            guide.screenshot(path=preview)
            for label, actor, route, hint in ACCOUNT_GUIDE:
                guide.locator("#role").select_option(label=label)
                expect(guide.locator("#account")).to_have_value(actor)
                expect(guide.locator("#path")).to_have_text(route)
                expect(guide.locator("#hint")).to_have_text(hint)
            guide.locator("#role").select_option("demo_rider")
            for width in [320, 430, 390]:
                button = guide.locator(f"[data-width='{width}']")
                button.click()
                expect(button).to_have_attribute("aria-pressed", "true")
                assert guide.locator("iframe").evaluate("frame => frame.clientWidth") == width
            for width in [320, 390, 768, 1024, 1440]:
                guide.set_viewport_size({"width": width, "height": 900})
                assert guide.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
            panel.get_by_text("登录同站业务后台", exact=True).click()
            panel.locator(".work input:visible").first.fill("demo_rider")
            panel.locator(".work input:visible").last.fill(api.password)
            panel.get_by_text("登录工作台", exact=True).click()
            expect(panel.get_by_text("已连接", exact=True)).to_be_visible()
            panel.get_by_text("骑手配送", exact=True).click()
            expect(panel.locator(".tab.active")).to_have_text("待接单")
            expect(panel.get_by_text("永定社区服务站", exact=False).first).to_be_visible()
            guide.reload()
            expect(panel.get_by_text("已连接", exact=True)).to_be_visible()
            print("PASS Embedded phone preview, 19 role instructions, 320/390/430 widths, local sign-in and reload")
            mobile.set_viewport_size({"width": 390, "height": 844})
            mobile.goto(origin + "/pages/liyun-work/delivery", wait_until="networkidle")
            expect(mobile.locator(".tab.active")).to_have_text("待接单")
            mobile.reload()
            expect(mobile.locator(".tab.active")).to_have_text("待接单")
            expect(mobile.get_by_text("永定社区服务站", exact=False).first).to_be_visible()
            # Complete the handover for the rider's pre-accepted order in the actual
            # embedded preview. Use the browser geolocation API with test coordinates.
            panel.locator(".queue:visible").filter(has_text="配送中").click()
            expect(panel.locator(".tab.active")).to_have_text("配送中")
            panel.get_by_text("清点装车", exact=True).click()
            panel.locator(".sheet input:visible").first.fill("3")
            panel.get_by_text("确认清点装车", exact=True).click()
            panel.get_by_text("出发配送", exact=True).click()
            panel.locator("uni-modal .uni-modal__btn_primary").click()
            panel.locator("uni-button:visible").filter(has_text="到户签到").first.click()
            panel.locator("uni-modal .uni-modal__btn_primary").click()
            expect(panel.get_by_text("签收回单", exact=True)).to_be_visible()
            assert api.query("SELECT phase,distance_m,coord_system FROM delivery_proofs WHERE phase='checked'") == (
                ("checked", 0, "wgs84"),
            )
            print("PASS Embedded H5 browser location, matching coordinates, zero distance and receipt action")
            desktop.reload()
            expect(desktop.get_by_text("业务后台已连接", exact=True)).to_be_visible()
            assert not failures, failures
            print("PASS Local preview proxy, concurrent H5 bearer and web cookie logins, deep-link refresh")
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    try:
        with portal(args.port) as (origin, app):
            if args.smoke:
                smoke(origin, app)
            else:
                print("本机联调环境已启动。关闭时清除临时数据库。")
                print("手机端", origin + PHONE, "　请选择「登录同站业务后台」。")
                print("电脑端", origin + DESK)
                print("会员 demo_user　门店 demo_store　骑手 demo_rider / rider2　商家 demo_merchant")
                print("员工 employee　主管 manager　人事 hr_staff　财务 finance　法务 legal")
                print("采购 buyer　风控 risk　预算 budget　调度 dispatcher　仓管 warehouse")
                print("平台 demo_admin　渠道 demo_referrer")
                print("已备好可接订单、装车任务、待审请假和报销、待发货特产、纸票与电子水票。")
                print("示例地址在张家界，异地定位可测试异常上报。此窗口中的账号和密码仅供本次使用。")
                print("本次临时账号密码", app.password, flush=True)
                if args.open:
                    webbrowser.open(origin + DESK)
                    webbrowser.open_new_tab(origin + PHONE)
                input("按回车结束本机联调。")
    except KeyboardInterrupt:
        pass
