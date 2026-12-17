"""Record 19 authenticated accounts and their actions in an isolated, seeded local service.

All clicks, signing strokes and state changes take place in the real H5 build.
The surrounding frame adds only the labels and tap marker. Authentication happens
before recording starts and no sessions, passwords or external services are filmed.
"""

import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import cv2
import numpy as np
from accounts import ACCOUNT_GUIDE, CHAPTERS
from materials import read_image
from mobile import PROFILE, order_card, visible
from playwright.sync_api import expect, sync_playwright
from preview import HUB, ROOT, portal

BASE = Path(__file__).resolve().parent
SHELL = (BASE / "phone-film.html").read_text(encoding="utf8")
OUTPUT = ROOT.parent / "澧沄臻品-19个账号手机实录.mp4"
TITLE = "长沙门店走访与合同复核"
FPS = 25


class Section:
    def __init__(self, page, directory):
        self.page = page
        self.frame = page.frame(name="app")
        self.session = page.context.new_cdp_session(page)
        self.images = []
        self.directory = directory
        directory.mkdir()
        self.finish = None

    def capture(self):
        # Keep the device viewport unchanged. A forced CDP crop briefly changes
        # browser dimensions during every stroke and resets UniApp's H5 canvas.
        data = self.page.screenshot(type="jpeg", quality=96, scale="device")
        if data != self.last:
            stamp = time.monotonic()
            p = self.directory / f"{len(self.images):05d}.jpg"
            p.write_bytes(data)
            self.images.append((stamp, p))
            self.last = data

    def begin(self):
        self.page.evaluate("document.fonts.ready")
        self.last = None
        self.wait(1050)
        assert self.images
        sample = cv2.imread(str(self.images[0][1]))
        print("Recording", self.directory.name, "pixels", sample.shape[:2], flush=True)
        assert sample.shape[:2] == (1920, 1080), sample.shape

    def stop(self):
        self.finish = time.monotonic()
        self.last = None
        self.session.detach()
        assert len(self.images) > 10 and self.finish > self.images[0][0] + 3
        print(
            "Section",
            self.directory.name,
            len(self.images),
            "changes",
            round(self.finish - self.images[0][0], 1),
            "s",
            flush=True,
        )

    def timed_images(self):
        # Retain the on-screen duration of each frame, including pauses between taps.
        current = 0
        for i in range(math.ceil((self.finish - self.images[0][0]) * FPS)):
            now = self.images[0][0] + i / FPS
            while current + 1 < len(self.images) and self.images[current + 1][0] <= now:
                current += 1
            yield self.images[current][1]

    def wait(self, ms):
        if not hasattr(self, "last"):
            self.page.wait_for_timeout(ms)
            return
        deadline = time.monotonic() + ms / 1000
        while time.monotonic() < deadline:
            self.capture()

    def label(self, text):
        self.page.locator("#caption").evaluate("(el, text)=>{el.textContent=text}", text)
        assert self.page.locator("footer").evaluate("el=>el.scrollWidth<=el.clientWidth")
        self.wait(440)

    def ready(self, needle):
        visible(self.frame, needle)

    def center(self, element, force=False):
        element.wait_for(state="visible")
        element.evaluate(
            """(el,force)=>{
            const r=el.getBoundingClientRect()
            if(force || r.top<57 || r.bottom>window.innerHeight-16)
                el.scrollIntoView({block:'center',behavior:'smooth'})
        }""",
            force,
        )
        self.wait(530)

    def indicate(self, element):
        self.center(element)
        element.scroll_into_view_if_needed()
        self.wait(120)
        box = element.bounding_box()
        assert box
        self.page.locator("#touch").evaluate(
            """(marker, box)=>{
            marker.classList.remove('pulse')
            marker.style.left=(box.x+box.width/2)+'px'
            marker.style.top=(box.y+box.height/2)+'px'
            void marker.offsetWidth
            marker.classList.add('pulse')
        }""",
            box,
        )
        self.wait(148)

    def tap(self, target, after=700):
        element = (
            self.frame.get_by_text(target, exact=True).filter(visible=True).first
            if isinstance(target, str)
            else target
        )
        self.indicate(element)
        element.click()
        self.wait(after)

    def confirm(self):
        self.tap(self.frame.locator("uni-modal .uni-modal__btn_primary"), 880)

    def type(self, locator, text, incremental=True):
        self.indicate(locator)
        locator.fill("")
        if incremental:
            for ch in text:
                locator.press_sequentially(ch)
                self.wait(31)
        else:
            locator.fill(text)
        expect(locator).to_have_value(text)
        locator.blur()
        self.wait(320)

    def attach(self, label, picture):
        element = self.frame.locator(".evidence .add-picture:visible").filter(has_text=label).first
        self.indicate(element)
        with self.page.expect_file_chooser() as event:
            element.click()
        event.value.set_files(picture)
        expect(self.frame.locator(".evidence .evidence-image")).to_have_count(1)
        self.ready("移除")
        self.wait(650)

    def sign(self):
        self.tap("请收货人签名 ›")
        pad = self.frame.locator(".receipt-pad").first
        self.center(pad, True)
        box = pad.bounding_box()
        assert box and box["width"] > 150 and box["height"] > 60
        for stroke in [
            [(0.25, 0.32), (0.241, 0.63), (0.40, 0.56)],
            [(0.34, 0.12), (0.33, 0.81)],
            [(0.55, 0.13), (0.50, 0.36), (0.43, 0.49)],
            [(0.50, 0.36), (0.69, 0.27), (0.62, 0.52), (0.53, 0.67), (0.42, 0.78)],
            [(0.51, 0.42), (0.59, 0.64), (0.69, 0.76), (0.81, 0.74)],
        ]:
            for n, (x, y) in enumerate(stroke):
                self.session.send(
                    "Input.dispatchTouchEvent",
                    {
                        "type": "touchStart" if n == 0 else "touchMove",
                        "touchPoints": [{"x": box["x"] + x * box["width"], "y": box["y"] + y * box["height"]}],
                    },
                )
                self.wait(71)
            self.session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            self.wait(100)
        expect(self.frame.locator(".sign-board .guide")).to_have_count(0)
        assert pad.locator("canvas").evaluate(
            "el=>el.getContext('2d').getImageData(0,0,el.width,el.height).data.some(v=>v>0)"
        )
        self.wait(1030)


@contextmanager
def screen(browser, origin, api, home, clips, actor, label, caption, path=HUB):
    assert path in (HUB, PROFILE)
    context = browser.new_context(
        viewport={"width": 432, "height": 768},
        device_scale_factor=2.5,
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        has_touch=True,
        is_mobile=True,
        geolocation={"latitude": 29.117, "longitude": 110.479},
        permissions=["geolocation"],
    )
    page = context.new_page()
    page.set_default_timeout(8500)
    errors = []
    frame_url = origin + "/record-mobile"

    def local(route):
        url = route.request.url
        if url == frame_url:
            route.fulfill(content_type="text/html; charset=utf-8", body=SHELL.replace("__APP_ROUTE__", path))
        elif url.startswith(origin + "/"):
            route.continue_()
        else:
            route.abort()

    context.route("**/*", local)
    page.on("pageerror", lambda e: errors.append(str(e)[:85]))
    page.on("response", lambda r: errors.append((r.status, urlsplit(r.url).path)) if r.status >= 400 else None)
    try:
        page.goto(origin + HUB, wait_until="networkidle")
        page.get_by_text("登录同站业务后台", exact=True).click()
        page.locator(".work input:visible").first.fill(actor)
        page.locator(".work input:visible").last.fill(api.password)
        page.get_by_text("登录工作台", exact=True).click()
        visible(page, "已连接")
        page.goto(frame_url, wait_until="networkidle")
        section = Section(page, home / f"part-{len(clips) + 1}")
        section.ready("岗位工作台" if path == PROFILE else "已连接")
        assert not section.frame.locator("input[type=password]").count()
        page.locator("#step").evaluate("(el,t)=>{el.textContent=t}", f"{len(clips) + 1:02d} / {len(CHAPTERS)}")
        page.locator("#actor").evaluate("(el,t)=>{el.textContent=t}", label)
        section.label(caption)
        section.begin()
        yield section
        assert not errors, errors
        section.wait(1350)
        section.stop()
        clips.append(section)
    except BaseException:
        print("Check failed in", label, errors[:2], flush=True)
        if not any(f.locator("input[type=password]").count() for f in page.frames):
            page.screenshot(path=ROOT / "target" / "film-review.png")
        raise
    finally:
        context.close()


def travel_attachment(browser):
    page = browser.new_page(viewport={"width": 630, "height": 400}, device_scale_factor=1.5)
    try:
        page.set_content("""<!doctype html><meta charset="utf-8">
        <style>*{box-sizing:border-box}body{margin:0}article{width:630px;color:#0b4743;background:#ebf5f0;
        padding:35px;font:18px/1.8 'Microsoft YaHei'}small{color:#456761;float:right}
        h2{margin:24px 0 19px;border-bottom:1px solid #abd5c5;line-height:2}</style>
        <article><small>模拟数据</small><b>澧沄臻品　·　差旅行程单</b><h2>张家界　 →　 长沙</h2>
        部　门　 运营部　　　申请人　陈悦<br>事　由　 长沙门店走访与合同复核<br>预　算　 ¥ 5,200.00</article>""")
        return {"name": "trip.png", "mimeType": "image/png", "buffer": page.locator("article").screenshot()}
    finally:
        page.close()


def film(browser, origin, api, folder):
    clips = []
    assert {who for who, _ in CHAPTERS} == {row[1] for row in ACCOUNT_GUIDE}

    def shot(actor, role, caption, path=HUB):
        assert CHAPTERS[len(clips)][0] == actor, (len(clips), actor)
        return screen(browser, origin, api, folder, clips, actor, role, caption, path)

    order = api.scalar(
        "SELECT id FROM orders WHERE status='shipped' AND rider_id IS NULL AND carrier_code='community'"
    )
    with shot("rider2", "骑手 · 彭师傅", "从「我的」进入岗位工作台", PROFILE) as c:
        c.tap("岗位工作台", 1000)
        c.ready("已连接")
        c.label("从底栏一键进入接单大厅")
        c.tap(c.frame.locator('.crew-link[aria-label="配送"]:visible'), 1020)
        c.ready("立即接单")
        c.label("先看站点与桶数，接单后查看送货地址")
        c.tap("立即接单")
        c.confirm()
        c.ready("清点装车")
        c.label("查看首站的模拟地图和送达清单")
        c.tap(c.frame.locator('.crew-link[aria-label="路线"]:visible'), 980)
        c.ready("送达清单")
        c.tap(c.frame.locator(".stop-card .go-map").first)
        c.ready("开始模拟")
        c.label("在小程序内模拟骑行，不读取定位")
        c.tap("开始模拟", 4000)
        c.tap("暂停模拟", 640)
        c.ready("继续模拟")
        c.label("继续骑行，查看模拟剩余里程")
        c.tap("继续模拟", 7350)
        c.ready("模拟到达终点")
        c.label("模拟到达不会替骑手签到或签收")
        c.wait(740)
        c.tap(c.frame.locator(".ride-dialog .ride-exit"))
        assert api.scalar("SELECT phase FROM delivery_proofs WHERE order_id=%s", (order,)) == "accepted"
        c.tap(c.frame.locator(".stop-card .decision .btn").first)
        c.ready("来自配送路线")
        c.label("清点装车，核对两桶饮用水")
        c.tap("清点装车")
        c.type(c.frame.locator(".sheet input:visible").first, "2")
        c.tap("确认清点装车", 840)
        c.tap("出发配送")
        c.confirm()
        c.label("到户后签到，核对与收货点的距离")
        c.tap(c.frame.locator("uni-button:visible").filter(has_text="到户签到").first)
        c.confirm()
        c.ready("签收回单")
        c.label("收回一个空桶，留存照片与手写签名")
        c.tap("签收回单")
        c.type(c.frame.locator(".sheet input:visible").nth(0), "本人签收")
        c.type(c.frame.locator(".sheet input:visible").nth(1), "1")
        c.attach("拍照回单", ROOT.parent / "liyun-miniapp/static/liyun/water-refill-display.jpg")
        c.sign()
        c.tap("确认签收回单", 1050)
        c.ready("已收回空桶 1 个")
        c.label("回单已送达顾客，等待确认收货")
        assert api.query(
            "SELECT rider_id,phase,returned_buckets,distance_m FROM delivery_proofs WHERE order_id=%s", (order,)
        ) == (("rider2", "signed", 1, 0),)
        assert api.scalar("SELECT COUNT(*) FROM work_attachments WHERE order_id=%s", (order,)) == 2

    with shot("demo_user", "顾客 · 林悦", "在订单里核对骑手提交的回单") as c:
        c.tap("商城与订水")
        c.ready("门店可送")
        c.tap("订单")
        card = order_card(c.frame, api, order)
        proof = card.get_by_text("查看签收回单 ›", exact=True)
        c.tap(proof)
        thumbnails = card.locator(".receipt-card .evidence-image")
        expect(thumbnails).to_have_count(2)
        c.center(card.locator(".receipt-card"), True)
        c.wait(1700)
        receipt = api.call("/work/deliveries/" + order + "/receipt", "demo_user")
        raw = read_image(api, "demo_user", receipt["signature_id"], 200)
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        assert image is not None and image.ndim == 3 and image.shape[1] >= 200
        strokes = (image[:, :, 1] < 160) & (image[:, :, 1].astype(int) - image[:, :, 2] > 18)
        if image.shape[2] == 4:
            strokes &= image[:, :, 3] > 100
        assert int(strokes.sum()) > 80
        ys, xs = np.where(strokes)
        height, width = strokes.shape
        assert 0.19 < xs.min() / width < 0.3 and 0.76 < xs.max() / width < 0.86
        assert 0.06 < ys.min() / height < 0.16 and 0.75 < ys.max() / height < 0.87
        print("Verified visible ink in customer's downloaded receipt", int(strokes.sum()), flush=True)
        c.label("确认收货后，查看配送评价入口")
        c.tap(card.get_by_text("确认收货", exact=True))
        c.confirm()
        expect(card.get_by_text("评价订单", exact=True)).to_be_visible()
        assert api.scalar("SELECT COUNT(*) FROM settlements WHERE order_id=%s", (order,)) == 1

    with shot("rider2", "骑手 · 彭师傅", "纸质水票先查验，再确认核销") as c:
        c.tap(c.frame.locator('.crew-link[aria-label="核销"]:visible'))
        c.ready("查询水票")
        ticket, code = api.query("SELECT id,code FROM paper_tickets ORDER BY seq LIMIT 1")[0]
        c.type(c.frame.locator(".work input:visible").first, code, incremental=False)
        c.tap("查询水票", 1200)
        c.ready("确认核销")
        c.tap("确认核销", 700)
        c.confirm()
        c.label("一票一桶，核销后可查记录")
        expect(c.frame.get_by_text("已成功核销 1 桶", exact=False).first).to_be_visible()
        assert api.scalar("SELECT status FROM paper_tickets WHERE id=%s", (ticket,)) == "redeemed"

    picture = travel_attachment(browser)
    with shot("employee", "员工 · 陈悦", "在手机上发起出差申请") as c:
        c.tap("发起申请")
        c.ready("申请内容")
        c.tap("出差")
        c.ready("出差申请")
        fields = c.frame.locator(".work input:visible")
        c.type(fields.nth(0), TITLE)
        c.type(fields.nth(1), "长沙")
        c.type(fields.nth(2), "5200")
        c.type(c.frame.locator(".work textarea:visible").first, "走访长沙门店，复核供货合同。")
        c.label("附上行程单，提交给部门主管")
        c.attach("添加图片", picture)
        c.tap("提交审批")
        c.confirm()
        c.ready("待部门审批")
        c.center(c.frame.locator(".timeline"), True)
        c.label("提交完成，可在「我的申请」追踪进度")
        application_id = api.scalar("SELECT id FROM work_applications WHERE title=%s", (TITLE,))

    for login, label, note, caption, status, stage in [
        (
            "manager",
            "部门主管 · 周宁",
            "同意前往，费用请财务复核",
            "打开待办，核对申请内容和行程单",
            "待财务复核",
            "finance",
        ),
        ("finance", "财务 · 程敏", "差旅预算已核对，同意出差", "查看主管意见，复核差旅预算", "已通过", ""),
    ]:
        with shot(login, label, caption) as c:
            c.ready("待我审批")
            c.tap(c.frame.locator(".queue:visible").filter(has_text="待我审批").first, 1080)
            c.tap(c.frame.locator(".kind-filter:visible").filter(has_text="出差"))
            expect(c.frame.locator(".review-card")).to_have_count(1)
            c.tap(TITLE, 1050)
            expect(c.frame.locator(".evidence .evidence-image")).to_have_count(1)
            c.ready("审批意见")
            c.center(c.frame.locator(".evidence"), True)
            c.wait(1040)
            if login == "manager":
                c.label("预算 5,200 元，主管同意后转财务复核")
            else:
                c.label("确认审批意见，完成财务复核")
            c.type(c.frame.locator(".work textarea:visible").first, note)
            c.tap("同意")
            c.confirm()
            c.ready(status)
            assert api.scalar("SELECT stage FROM work_applications WHERE id=%s", (application_id,)) == stage
            c.center(c.frame.locator(".timeline"), True)
            c.wait(440)

    with shot("employee", "员工 · 陈悦", "回到「我的申请」查看审批结果") as c:
        c.tap("移动审批")
        c.ready("我的申请")
        c.tap(TITLE, 1080)
        c.ready("已通过")
        c.center(c.frame.locator(".timeline"), True)
        c.label("审批已通过，主管与财务的意见均可追溯")
        for text in ("同意前往", "差旅预算已核对"):
            expect(c.frame.get_by_text(text, exact=False).first).to_be_visible()
        c.wait(1780)
        assert api.scalar("SELECT COUNT(*) FROM work_actions WHERE application_id=%s", (application_id,)) == 3
    with shot("city_lead", "城市负责人 · 高晴", "在工作台打开本部门的待办") as c:
        c.ready("家庭事务")
        c.tap(c.frame.locator(".recent-row:visible").filter(has_text="家庭事务"))
        c.ready("交接已确认")
        c.label("核对请假日期，选择常用意见")
        c.tap("交接已确认")
        expect(c.frame.locator("textarea:visible")).to_have_value("交接已确认")
        c.center(c.frame.locator(".opinions"), True)
        c.wait(760)
        c.tap("同意")
        c.confirm()
        c.ready("待人事复核")
        c.center(c.frame.locator(".timeline"), True)
        c.label("主管环节已处理，转交人事复核")
        assert not api.call("/work/applications?tab=pending", "manager")
    for actor, label, keyword, phrase, action, status, caption, completion in [
        (
            "hr_staff",
            "人事 · 吴林",
            "家庭事务",
            "交接已确认",
            "同意",
            "已通过",
            "查看城市负责人的审批意见",
            "请假复核通过，员工可查看结果",
        ),
        (
            "buyer",
            "采购 · 唐湘",
            "莓茶礼盒采购",
            "数量已核对",
            "同意",
            "待财务复核",
            "核对礼盒数量、单价和供应商",
            "采购已核对，转交财务复核",
        ),
        (
            "legal",
            "法务 · 罗黎",
            "水站合作协议用章",
            "用印文件已核对",
            "同意",
            "已通过",
            "核对合同章、份数和送达方式",
            "用章审核通过，保留审批记录",
        ),
        (
            "risk",
            "风控 · 李欣",
            "城市经销合作协议",
            "请补充相关凭证",
            "退回补件",
            "待补件",
            "查看经销合同金额和法务意见",
            "退回补件，等待申请人补充凭证",
        ),
        (
            "budget",
            "预算 · 何宁",
            "仓储货架采购超预算",
            "请补充本月预算调整说明",
            "退回补件",
            "待补件",
            "核对采购金额和本月预算余额",
            "预算不足，附说明退回调整",
        ),
    ]:
        with shot(actor, label, caption) as c:
            selected = next(
                item for item in api.call("/work/applications?tab=pending", actor) if item["title"] == keyword
            )
            c.tap(c.frame.locator(".recent-row:visible").filter(has_text=keyword))
            c.ready("审批意见")
            c.wait(750)
            c.center(c.frame.locator(".timeline"), True)
            c.wait(490)
            if actor == "budget":
                c.type(c.frame.locator("textarea:visible"), phrase)
            else:
                c.tap(c.frame.locator(".quick-note:visible").filter(has_text=phrase))
            expect(c.frame.locator("textarea:visible")).to_have_value(phrase)
            c.tap(c.frame.locator(".dock:visible").get_by_text(action, exact=True).first)
            c.confirm()
            c.ready(status)
            c.label(completion)
            c.center(c.frame.locator(".timeline"), True)
            after = api.call("/work/applications/" + selected["id"], "employee")
            assert after["version"] == selected["version"] + 1 and after["history"][-1]["note"] == phrase
            assert (after["stage"] == "revision") == (action == "退回补件")
    with shot("observer", "业务查阅员 · 秦阳", "查阅员只看本城、本部门的汇总件数") as c:
        c.tap(c.frame.locator('.crew-link[aria-label="概览"]:visible'))
        c.ready("审批进度")
        expect(c.frame.locator(".work")).not_to_contain_text("陈悦")
        c.wait(1050)
        c.center(c.frame.locator(".work .hint"), True)
        c.label("按类型看进度，不展示个人资料和金额")
        c.wait(1040)
    store_order = api.call("/store/orders?status=paid&fulfillment_only=true", "demo_store")["items"][0]
    marker = "#" + store_order["number"][-9:]
    dispatch_id = store_order["id"]
    with shot("demo_store", "门店 · 永定服务站", "从待交接清单打开社区订水单") as c:
        c.tap(c.frame.locator(".stock-card .order-count").first)
        c.ready("交接社区配送")
        c.tap("交接社区配送")
        c.confirm()
        c.label("核对数量后，把本单交给社区配送")
        c.tap("已发货")
        c.ready("已交接社区配送")
        assert api.scalar("SELECT status FROM orders WHERE id=%s", (dispatch_id,)) == "shipped"
    with shot("dispatcher", "配送调度 · 朱调度", "查看待派订单与同城骑手的在途单量") as c:
        c.tap(c.frame.locator(".queue").filter(has_text="待派单"))
        task = c.frame.locator(".task").filter(has_text=marker)
        c.tap(task.get_by_text("指派骑手", exact=True))
        c.tap(c.frame.locator(".sheet .pair").filter(has_text="唐师傅"))
        c.label("选中唐师傅，把这笔订单指派给他")
        c.tap("确认指派骑手", 1200)
        assert (
            api.scalar(
                "SELECT COUNT(*) FROM orders o JOIN users u ON u.id=o.rider_id WHERE o.id=%s AND u.username='demo_rider'",
                (dispatch_id,),
            )
            == 1
        )
        c.tap("全部")
        c.ready("撤销指派")
    with shot("warehouse", "仓库 · 杨建", "根据商品数量现场清点装车") as c:
        c.tap(c.frame.locator(".queue").filter(has_text="待装车"))
        task = c.frame.locator(".task").filter(has_text=marker)
        c.tap(task.get_by_text("清点装车", exact=True))
        units = sum(item["quantity"] for item in store_order["items"])
        c.type(c.frame.locator(".sheet input:visible").first, str(units))
        c.tap("确认清点装车", 1100)
        c.label("装车件数已核对，骑手可出发")
        assert api.scalar("SELECT phase FROM delivery_proofs WHERE order_id=%s", (dispatch_id,)) == "loaded"
    with shot("demo_rider", "骑手 · 唐师傅", "在路线页查看两笔已接订单") as c:
        c.tap(c.frame.locator('.crew-link[aria-label="路线"]:visible'))
        cards = c.frame.locator(".stop-card:visible")
        expect(cards).to_have_count(2)
        target = cards.filter(has_text=marker)
        c.label("按送达顺序调整站点，本机保存")
        first = cards.first.locator(".sort").last
        c.tap(first, 860)
        c.tap(target.get_by_text("出发配送", exact=False).first)
        c.ready("出发配送")
        c.label("对照单号和装车状态，确认出发")
        c.tap("出发配送")
        c.confirm()
        c.ready("到户签到")
        assert api.scalar("SELECT phase FROM delivery_proofs WHERE order_id=%s", (dispatch_id,)) == "departed"
    with shot("demo_merchant", "商家 · 湘西山货铺", "查看待发货的莓茶订单") as c:
        c.tap(c.frame.locator(".stock-card .order-count").first)
        c.tap("填写发货信息")
        if c.frame.get_by_text("快递发货", exact=True).count():
            c.tap("快递发货")
        c.type(c.frame.locator(".work input:visible").first, "sf")
        c.type(c.frame.locator(".work input:visible").last, "LY20261214082")
        c.tap("确认发货")
        c.confirm()
        c.label("提交模拟物流信息，回到已发货列表")
        c.tap("已发货")
        expect(c.frame.locator(".work:visible").last).to_contain_text("LY20261214082")
    with shot("demo_referrer", "渠道 · 张琳", "从工作台打开推广业绩") as c:
        c.tap(c.frame.locator(".channel-card"))
        c.ready("直属团队")
        c.center(c.frame.get_by_text("直属团队", exact=True), True)
        c.label("按渠道授权查看业绩和直属团队")
        c.wait(630)
    with shot("demo_admin", "平台管理 · 管理员", "查看员工与骑手的账号开通入口") as c:
        c.tap("开通配送骑手")
        c.ready("配送骑手")
        c.wait(770)
        c.tap(c.frame.locator(".drawer").get_by_text("关闭", exact=True))
        c.label("查询员工所属城市、部门与当前职责")
        c.type(c.frame.locator(".work input:visible").first, "employee")
        c.tap("查询", 950)
        c.ready("城市负责人")
        c.center(c.frame.get_by_text("城市负责人", exact=True), True)
        c.label("按岗位分配可用功能，当前仅查看")
        c.wait(1200)
    assert len(clips) == len(CHAPTERS)
    return clips


def executable(key):
    path = shutil.which(os.getenv(key, key.lower()))
    if not path:
        raise RuntimeError(f"Set {key} to the executable path")
    return path


def with_chapters(source, starts, duration, folder):
    """Embed named MP4 chapters for players that support them; copy the original video stream."""
    assert len(starts) == len(CHAPTERS)
    times = [round(t * 1000) for t in (*starts, duration)]
    text = [";FFMETADATA1"]
    for i, (_, title) in enumerate(CHAPTERS):
        assert times[i] < times[i + 1] and all(ch not in title for ch in "=#;\\\n")
        text.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={times[i]}", f"END={times[i + 1]}", "title=" + title])
    sidecar = folder / "times.ffmeta"
    sidecar.write_text("\n".join(text) + "\n", encoding="utf8", newline="\n")
    film = folder / "tour.mp4"
    subprocess.run(
        [
            executable("FFMPEG"),
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-f",
            "ffmetadata",
            "-i",
            str(sidecar),
            "-map",
            "0:v:0",
            "-map_chapters",
            "1",
            "-c:v",
            "copy",
            "-movflags",
            "+faststart",
            str(film),
        ],
        check=True,
        timeout=80,
    )
    info = json.loads(
        subprocess.check_output(
            [
                executable("FFPROBE"),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "chapter=start_time,end_time:chapter_tags=title:stream=codec_name,nb_frames",
                "-of",
                "json",
                str(film),
            ]
        )
    )
    assert int(info["streams"][0]["nb_frames"]) == round(duration * FPS)
    for i, (item, (_, label)) in enumerate(zip(info["chapters"], CHAPTERS, strict=True)):
        assert item["tags"]["title"] == label and abs(float(item["start_time"]) - starts[i]) < 0.01
        assert abs(float(item["end_time"]) - times[i + 1] / 1000) < 0.01
    print("PASS", len(CHAPTERS), "named MP4 chapters across", len(ACCOUNT_GUIDE), "H5 accounts", flush=True)
    return film


def render(clips, folder):
    destination = folder / "mobile.mp4"
    command = [
        executable("FFMPEG"),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "fast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-vf",
        "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,setsar=1",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=澧沄臻品 · 骑手导航与多岗审批",
        str(destination),
    ]
    starts = []
    total = 0
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            previous = None
            for clip in clips:
                starts.append(total / FPS)
                for filename in clip.timed_images():
                    if previous != filename:
                        previous = filename
                        frame = filename.read_bytes()
                    encoder.stdin.write(frame)
                    total += 1
        finally:
            encoder.stdin.close()
        assert encoder.wait(timeout=150) == 0
    info = json.loads(
        subprocess.check_output(
            [
                executable("FFPROBE"),
                "-v",
                "error",
                "-show_entries",
                "stream=width,height,nb_frames,codec_name,avg_frame_rate:format=duration",
                "-of",
                "json",
                str(destination),
            ]
        )
    )
    (stream,) = info["streams"]
    assert (stream["width"], stream["height"], stream["codec_name"]) == (1080, 1920, "h264")
    assert int(stream["nb_frames"]) == total and abs(float(info["format"]["duration"]) - total / FPS) < 0.1
    print("Verified", total, "video frames;", total / FPS, "seconds; segments", starts, flush=True)
    assert not OUTPUT.exists(), "Existing video preserved. Move it aside before recording a new version."
    with_chapters(destination, starts, total / FPS, folder).rename(OUTPUT)
    save_index(starts, total / FPS)
    print(OUTPUT, flush=True)


def save_index(starts, duration):
    """Allow the standalone report to embed just this local, test-only clip."""
    assert len(starts) == len(CHAPTERS) and starts[0] == 0
    assert all(a < b for a, b in zip(starts, starts[1:] + [duration], strict=True))
    index = ROOT / "target/verification-results/role-tour-recording.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    index.write_text(
        json.dumps({"sha256": checksum, "starts": starts, "duration": duration, "chapters": CHAPTERS}, indent=2),
        encoding="utf8",
    )


def main():
    if not __debug__ or OUTPUT.exists():
        raise RuntimeError("Assertions required. Preserve the existing video before running.")
    executable("FFMPEG")
    executable("FFPROBE")
    with tempfile.TemporaryDirectory(prefix="film-", dir=ROOT / "target") as tmp:
        folder = Path(tmp)
        with portal() as (origin, api), sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
            try:
                clips = film(browser, origin, api, folder)
            finally:
                browser.close()
        render(clips, folder)


if __name__ == "__main__":
    main()
