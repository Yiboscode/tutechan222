"""Build a single-file, portable Chinese QA report. Never include raw logs, settings or sessions."""

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import struct
from pathlib import Path

from accounts import ACCOUNT_GUIDE, CHAPTERS
from application import verify_test_build
from burst import validate as validate_burst
from office_load import validate as validate_office
from packages import WECHAT
from packages import verify as verify_package
from upstream import verify

BASE = Path(__file__).resolve().parent
TARGET = BASE.parent / "target"
OUTPUT = BASE.parents[1] / "澧沄臻品-新版骑手与移动办公验收.html"
TZ = dt.timezone(dt.timedelta(hours=8))
STAGES = {
    "java": "Java 单元测试与打包",
    "profiles": "生产模式隔离验证（本机配置）",
    "mini-tests": "UniApp 单元测试",
    "mini-build": "手机 H5 构建",
    "admin-tests": "管理端单元测试",
    "admin-build": "管理端构建",
    "mini-wechat": "微信小程序构建",
    "package": "页面、组件和分包检查",
    "business": "接口、数据库升级与并发冲突",
    "commerce": "商家入驻、交易履约与账本核对",
    "burst": "每组百人同时操作",
    "teams": "跨岗位并发与流水复核",
    "office": "共享预算与审批持续并发",
    "journeys": "手机与网页业务流程",
    "r8-clients": "手机与管理端入驻、退款与审批联调",
    "roles": "19 个账号在手机端逐一登录与导航",
    "preview": "启动入口与页面刷新",
    "wx-live": "微信工具连接本机 Java",
    "walk": "微信工具离线页面",
    "web-tests": "原 Web 单元测试",
    "web-build": "原 Web 构建",
    "contracts": "原小程序接口契约",
    "release": "原小程序发布前检查",
    "reference": "原 Python 服务全套回归",
    "reference-mysql": "原服务 MySQL 接口复测",
}
# id, caption and context for each actual Playwright screenshot. No generated interface mockups.
GALLERY = {
    "骑手与调度": [
        (46, "骑手工作台", "工作台、配送、核销、路线和我的五个入口常驻底部，待接单数和当日进度随操作更新。"),
        (47, "配送路线", "首站示意图按送达顺序更新。可从站点卡单独预览路线。顺序按账号保存在本机。"),
        (49, "模拟骑行", "骑手在本地街区图上从配送站出发，沿标线到达社区。可暂停、继续或重播。预览不请求定位，不触发签到。"),
        (48, "我的岗位", "查看当日送达、回桶记录和常用操作。"),
        (38, "骑手的待办入口", "点配送中数量，直接查看已分配给自己的任务。"),
        (3, "待接订单", "接单前显示站点、社区、商品及数量，接单后可查看详细地址。"),
        (4, "核对装车", "接单后核对装车件数。任务只能由指定岗位继续。"),
        (14, "到户签到", "定位校验通过，进入签收环节。"),
        (39, "照片与手写签收", "使用测试素材和触摸笔画，签收照片与手写内容随同一笔回单提交。"),
        (40, "顾客查看签收凭据", "顾客从已完成的订单读取现场照片、手写签名和空桶数量。"),
        (15, "签收与回桶", "记录签收回单和空桶数量，订单进度同步给顾客。"),
        (9, "站点调度", "查看站点配送任务并选择骑手。"),
        (21, "电脑端指派", "调度分派同城骑手，仓库及骑手在手机上接着处理。"),
        (13, "门店交接", "门店确认已付款订水单，交给社区配送。"),
        (31, "开通骑手账号", "平台管理员在网页上创建骑手，指定服务城市。"),
        (32, "新骑手登录", "完成首次改密，仅显示该骑手可用的工作入口。"),
    ],
    "岗位与权限": [
        (45, "选择模拟身份", "离线模式可按岗位分类体验不同工作台。联调登录后的权限由服务端给出。"),
        (50, "城市负责人工作台", "登录后显示当前岗位的待办和可用功能。"),
        (51, "登录后的「我的」", "从会员页回到当前岗位，保留当前账号可用的快捷入口。"),
        (53, "部门概览", "业务查阅员只看所在城市和部门的分类件数，没有审批按钮和申请人资料。"),
        (54, "电脑端汇总", "查阅员在电脑端同样只读，按相同范围查看状态和类型统计。"),
        (55, "授权预览", "平台管理员可以在保存前查看各岗位将开启的功能。"),
    ],
    "移动审批": [
        (52, "常用意见与审批", "点选意见后仍可改写，提交前再次确认。退回和驳回必须填写理由。"),
        (36, "待补件提醒", "员工可从工作台直接找到被退回的申请。"),
        (37, "原单补件", "保留原申请，修改信息后重新提交。"),
        (43, "手机搜索全部待办", "在 320 像素宽的手机上，通过标题找到原本排在第二页的调休申请。"),
        (44, "电脑查询同一张单据", "电脑端按相同权限查询，支持按标题、申请人、部门和申请类型搜索。"),
        (6, "主管待审批", "在手机查看部门待办，审批人不能审核本人申请。"),
        (7, "审批记录", "展开查看流程节点、审批意见及处理历史。"),
        (8, "发起申请", "请假、报销、用章、采购、合同、出差、外出。"),
        (11, "员工填写请假单", "在 320 像素宽的手机视口填写申请。"),
        (12, "审批完成", "主管处理后可查看结果及历史。"),
        (41, "手机添加申请凭证", "将本地生成的模拟行程单随出差申请上传。"),
        (42, "网页核对凭证图片", "主管打开员工提交的行程单预览大图，财务在手机上查看同一张凭证。"),
        (19, "跨端处理出差申请", "员工手机提交，主管网页审批，财务手机复核。"),
        (10, "岗位与预算", "管理员按员工账号查找职责，并设置部门月度额度。"),
        (20, "电脑端岗位分配", "网页端设置部门及职责，手机端读取同一份授权。"),
    ],
    "订水与水票": [
        (22, "选购桶装水", "使用业务后台的商品与库存，选择配送地址和数量。"),
        (23, "确认订水单", "下单前核对服务端报价。"),
        (24, "测试收银", "在隔离环境走支付流程，没有真实扣款。"),
        (25, "顾客确认并评价", "骑手签收后，顾客确认收货并给出评价。"),
        (33, "发放纸质水票", "平台按门店和商品创建批次，查看可用票数。"),
        (34, "双联票打印页", "浏览器生成票面，自动化从渲染后的像素识别测试二维码。"),
        (35, "追溯纸票核销", "核销后，后台显示对应操作者和已核销张数。"),
        (26, "顾客电子水票", "会员购买后查看可用桶数和核销码。"),
        (5, "水票查验", "支持两种水票，核对信息后再确认核销。"),
        (16, "骑手核销记录", "核销纸票及电子票，复查对应的数量和记录。"),
        (27, "顾客余额更新", "电子票扣减后刷新余额，顾客可查看最近核销。"),
    ],
    "商城与入口": [
        (1, "我的", "原有水务首页保持不变，从我的进入岗位工作台。"),
        (2, "岗位工作台", "离线状态下可以切换模拟身份，连接后台后按账号授权。"),
        (28, "土特产商城", "通过首页栏目进入特产选购。"),
        (29, "购物车", "增减商品数量，确认金额后进入结算。"),
        (17, "商家发货", "商家录入快递信息，订单显示已发货。"),
        (30, "确认收货", "顾客核对物流后确认收货，进入可评价状态。"),
        (18, "渠道业绩", "推广人员查看直属团队及推广业绩。"),
    ],
}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stamp(start):
    return dt.datetime.fromisoformat(start).astimezone(TZ)


def recording():
    """Only include the local test movie when both parts of its recording are present and match."""
    index = TARGET / "verification-results/role-tour-recording.json"
    movie = BASE.parents[1] / "澧沄臻品-19个账号手机实录.mp4"
    if not index.is_file() or not movie.is_file():
        return None
    meta = read(index)
    raw = movie.read_bytes()
    assert raw[4:8] == b"ftyp" and hashlib.sha256(raw).hexdigest() == meta["sha256"]
    starts = meta["starts"]
    assert meta["chapters"] == CHAPTERS and {x[0] for x in CHAPTERS} == {u[1] for u in ACCOUNT_GUIDE}
    assert len(starts) == len(CHAPTERS) and starts[0] == 0
    assert all(a < b for a, b in zip(starts, starts[1:] + [meta["duration"]], strict=True))
    return {
        "starts": starts,
        "chapters": CHAPTERS,
        "duration": meta["duration"],
        "mp4": base64.b64encode(raw).decode("ascii"),
    }


def results(without_ide=False):
    records = {}
    for name in STAGES:
        if without_ide and name in {"wx-live", "walk"}:
            continue
        state = read(TARGET / "verification-results" / (name + ".json"))
        assert state["name"] == name and state["ok"] is True and state["seconds"] > 0, name
        if "tests" in state:
            assert state["tests"] == state["pass"] > 0 and not any(
                state[x] for x in ["fail", "skipped", "cancelled", "todo"]
            )
        records[name] = state
    return records


def evidence(relative, step, rec):
    f = TARGET / relative
    start = stamp(rec[step]["start"]).timestamp()
    # Refuse mismatched artifacts left by an earlier run of a different stage.
    assert start - 2 <= f.stat().st_mtime <= start + rec[step]["seconds"] + 3, f
    return f


def gallery(records):
    cards = []
    for group, rows in GALLERY.items():
        for number, title, note in rows:
            (f,) = (TARGET / "acceptance").glob(f"{number:02d}-*.png")
            png = evidence(f.relative_to(TARGET), "journeys", records).read_bytes()
            assert png[:8] == b"\x89PNG\r\n\x1a\n"
            w, h = struct.unpack(">II", png[16:24])
            assert min(w, h) >= 320 and len(png) > 3000
            source = (
                "网页 · 联调"
                if number in (19, 20, 21, 31, 33, 34, 35, 42, 44, 54, 55)
                else "手机 · 模拟"
                if number <= 9 or 45 <= number <= 49
                else "手机 · 联调"
            )
            cards.append(
                {
                    "id": number,
                    "group": group,
                    "title": title,
                    "note": note,
                    "source": source,
                    "width": w,
                    "height": h,
                    "png": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
                }
            )
    assert sorted(c["id"] for c in cards) == list(range(1, 56))
    return cards


def metrics(rec, file, key, scenario, per_cycle, peak):
    smoke, data = read(evidence(file, key, rec))
    assert data["mode"] == scenario and data["peak_vus"] == peak
    for r in (smoke, data):
        assert r["failure_rate"] == 0 and r["check_rate"] == 1 and 0 < r["p95_ms"] < 1500
        assert r["cycles"] > 0 and r["cycles"] * per_cycle == r["requests"]
    return {
        key: data[key]
        for key in (
            "mode",
            "seconds",
            "peak_vus",
            "requests",
            "cycles",
            "p95_ms",
            "rps",
            "failure_rate",
            "check_rate",
        )
    }


def visible_pages(pack, walk, live):
    # Match evidence by the exact registered route so repeated visits cannot mask a missing page.
    config = json.loads((BASE.parents[1] / "liyun-miniapp/pages.json").read_text(encoding="utf-8-sig"))
    evidence_rows = []
    groups = [{"root": "", "pages": config["pages"]}, *config["subPackages"]]
    for group in groups:
        root = group["root"].rstrip("/")
        for info in group["pages"]:
            path = (root + "/" + info["path"]).lstrip("/")
            offline = [x for x in walk if x["path"] == path]
            connected = [x for x in live if "pages/liyun-work/" + x["route"] == path]
            if walk or live:
                assert offline or connected, path
            evidence_rows.append(
                {
                    "title": info["style"]["navigationBarTitleText"],
                    "offline": len(offline),
                    "connected": len(connected),
                    "empty": any(x.get("empty") for x in offline),
                    "populated": any(x.get("populated") for x in offline),
                }
            )
    assert len(evidence_rows) == pack["pages"]
    assert sum(x["offline"] for x in evidence_rows) == len(walk)
    assert sum(x["connected"] for x in evidence_rows) == len(live)
    return evidence_rows


def inspect_outputs(rec, pack):
    home = BASE.parents[1]
    jar = verify_test_build()
    assert verify_package(WECHAT, False) == pack, "WeChat files changed after the recorded build"
    entries = [
        ("java", jar),
        ("mini-wechat", WECHAT / "app.json"),
        ("mini-build", home / "liyun-miniapp/dist/build/h5/index.html"),
        ("admin-build", home / "liyun-admin-web/dist/index.html"),
    ]
    for key, artifact in entries:
        evidence(artifact, key, rec)
    for folder in [item.parent for key, item in entries if key != "java"]:
        for file in folder.rglob("*.js"):
            content = file.read_bytes()
            assert not any(
                key in content for key in (b"testWorkEvent", b"testReceiptEvent", b"https://127.0.0.1:")
            ), file.name
    with jar.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def warning_notes(rec):
    # Only allow listed summaries into a portable file. Never include the command output itself.
    known = [
        ("reference", "StarletteDeprecationWarning", "旧 Python 测试客户端使用的 httpx 适配方式已标记弃用。"),
        ("mini-tests", "MODULE_TYPELESS_PACKAGE_JSON", "Node 在单元测试中按 ES 模块重新解析了部分 UniApp 文件。"),
        ("web-build", "Some chunks are larger", "原 Web 构建中有资源块超出打包器的建议体积。"),
        ("java", "bootstrap classpath", "Java 测试进程提示部分类型无法使用类数据共享。"),
    ]
    notes = []
    for stage, key, message in known:
        if stage in rec:
            file = evidence("verification-results/" + stage + ".log", stage, rec)
            if key in file.read_text(encoding="utf8"):
                notes.append(message)
    return notes


def build(without_ide=False):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    locked = verify()
    rec = results(without_ide)
    pack = read(evidence("package-check.json", "package", rec))
    assert pack["pages"] == len(pack["routes"]) and all(v < 2 * 1024 * 1024 for v in pack["groups"].values())
    walk, live = [], []
    if not without_ide:
        walk = read(evidence("wechat-walk.json", "walk", rec))
        live = read(evidence("wechat-live.json", "wx-live", rec))
        visited = {row["path"] for row in walk} | {"pages/liyun-work/" + row["route"] for row in live}
        assert visited == set(pack["routes"]), set(pack["routes"]).symmetric_difference(visited)
        assert sum(1 for row in walk if row.get("empty")) == 2
        filled = {row["path"] for row in walk if row.get("populated")}
        assert filled == {
            "pages/liyun-shop/flow/" + part for part in ("cart", "checkout", "orders", "order-detail")
        }
        assert all(row["path"] in filled for row in walk if row.get("empty"))
        assert {x["path"] for x in walk} == set(pack["routes"])
        assert len(walk) >= pack["pages"] and all(x["ok"] and min(x["rect"]["width"], x["rect"]["height"]) > 0 for x in walk)
        assert len(live) >= 34 and all(x["box"]["width"] > 0 and x["box"]["height"] > 0 for x in live)
        assert all(
            any(x["name"].startswith(prefix) for x in live)
            for prefix in (
                "manager index",
                "demo_rider index",
                "warehouse delivery?station=1&filter=accepted",
                "demo_rider route",
                "demo_rider mine",
                "city_lead approval",
                "observer board",
            )
        )
    assert rec["java"]["legacy_routes"] == 156 and rec["java"]["additional_routes"] == 30
    assert any("Ledger CLI detects" in check for check in rec["commerce"]["checks"])
    assert any("verified four history entries" in check for check in rec["r8-clients"]["checks"])
    assert any(f"{rec['java']['pass']} repeated tests" in step for step in rec["profiles"]["checks"])
    burst = read(evidence("burst-results.json", "burst", rec))
    validate_burst(burst)
    assert len(rec["burst"]["checks"]) == 4
    business = rec["business"]
    assert business["groups"] >= 32 and len(business["checks"]) == business["groups"] + 2
    assert any("Additive startup" in s for s in business["checks"])
    assert len(rec["journeys"]["checks"]) >= 18
    assert any("Local map moves, pauses" in s for s in rec["journeys"]["checks"])
    assert any("32 distinct paper QR codes" in s for s in rec["journeys"]["checks"])
    assert any("Signature stays under the finger" in s for s in rec["journeys"]["checks"])
    for check in (
        "16 mixed decisions by city lead",
        "Read-only department dashboard",
        "City lead shares",
        "Rider dashboard signed orders",
    ):
        assert any(check in step for step in business["checks"]), check
    assert any("Full inbox search" in s for s in business["checks"])
    for label in (
        "19 listed preview accounts",
        "Embedded phone preview",
        "Embedded H5 browser location",
        "Local preview proxy",
    ):
        assert any(label in s for s in rec["preview"]["checks"]), label
    assert len(rec["profiles"]["checks"]) == 2 and any(
        "disabled sandbox payments" in s for s in rec["profiles"]["checks"]
    )
    if not without_ide:
        for key in ("rider2 signed", "manager decided", "hr_staff decided", "employee approved"):
            assert any(x["name"] == key for x in live)
        for category in ("WeChat touch signature", "WeChat manager and HR decisions"):
            assert any(category in s for s in rec["wx-live"]["checks"])
    loads = [
        metrics(rec, "k6-summary.json", "business", "mixed", 7, 24),
        metrics(rec, "k6-teams.json", "teams", "teams", 14, 16),
    ]
    assert loads[1]["cycles"] == 64
    trial, office = read(evidence("k6-office.json", "office", rec))
    validate_office(trial, True)
    validate_office(office, False)
    assert any("office k6 same departmental budgets" in s for s in rec["office"]["checks"])
    loads.append(office)
    counts = {
        "profiles": "隔离打包与付款拦截",
        "preview": "19 个账号及双端登录",
        "roles": "19 张工作台 · 8 个审批账号",
        "business": str(business["groups"]) + " 组 + 商城 k6",
        "burst": f"{len(burst)} 组 · {sum(x['actors'] for x in burst)} 次",
        "teams": "64 组全流程",
        "office": f"{office['cycles']:,} 张申请",
        "journeys": str(len(rec["journeys"]["checks"])) + " 组",
        "package": str(pack["pages"]) + " 页 · " + str(pack["components"]) + " 组件",
        "wx-live": str(len(live)) + " 项",
        "walk": str(len(walk)) + " 项",
    }
    stages = []
    for key, label in STAGES.items():
        if key not in rec:
            continue
        state = rec[key]
        stages.append(
            {
                "label": label,
                "key": key,
                "result": counts.get(key, f"{state['pass']} 项" if "pass" in state else "通过"),
                "seconds": state["seconds"],
                "at": stamp(state["start"]).strftime("%m-%d %H:%M"),
            }
        )
    latest = max(stamp(x["start"]) + dt.timedelta(seconds=x["seconds"]) for x in rec.values())
    data = {
        "checked": latest.strftime("%Y.%m.%d  %H:%M"),
        "date": latest.strftime("%Y.%m.%d"),
        "ideVerified": not without_ide,
        "stages": stages,
        "cases": business["groups"],
        "loads": loads,
        "bursts": burst,
        "webChecks": len(rec["journeys"]["checks"]),
        "wxLocal": len(walk),
        "wxLive": len(live),
        "coverage": visible_pages(pack, walk, live),
        "groups": list(GALLERY),
        "images": gallery(rec),
        "pages": pack["pages"],
        "components": pack["components"],
        "subpackages": len(pack["groups"]) - 1,
        "bytes": pack["groups"]["main"],
        "revision": locked["commit"],
        "sourceCount": len(locked["files"]),
        "jarChecksum": inspect_outputs(rec, pack),
        "notes": warning_notes(rec),
        "recording": recording(),
    }
    assert len({row[1] for row in ACCOUNT_GUIDE}) == 19
    guide = (BASE / "README.md").read_text(encoding="utf8")
    assert all(chr(96) + row[1] + chr(96) in guide for row in ACCOUNT_GUIDE)
    data["accounts"] = ACCOUNT_GUIDE
    data["desks"] = {}
    for _, login, _, _ in ACCOUNT_GUIDE:
        assert any(line.startswith(f"PASS H5 desk {login} ") for line in rec["roles"]["checks"])
        desk = evidence("role-desks/" + login + ".png", "roles", rec).read_bytes()
        assert desk[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", desk[16:24]) == (390, 844)
        data["desks"][login] = "data:image/png;base64," + base64.b64encode(desk).decode("ascii")
    assert len(set(data["desks"].values())) == 19
    assert any("8 reviewer accounts" in line for line in rec["roles"]["checks"])
    assert any("Small screens keep the desk cards aligned" in line for line in rec["roles"]["checks"])
    for login in ("employee", "demo_user", "demo_admin", "demo_merchant", "observer"):
        narrow = evidence("role-desks/" + login + "-320.png", "roles", rec).read_bytes()
        assert struct.unpack(">II", narrow[16:24]) == (320, 844)
    screenshot = evidence("verification-results/phone-preview.png", "preview", rec).read_bytes()
    assert struct.unpack(">II", screenshot[16:24]) == (1440, 900)
    data["portal"] = "data:image/png;base64," + base64.b64encode(screenshot).decode("ascii")
    template = (BASE / "report.html").read_text(encoding="utf8")
    assert template.count("__QA_DATA__") == 1
    html = template.replace(
        "__QA_DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    )
    OUTPUT.write_text(html, encoding="utf8")
    validate_browser(data["recording"] is not None, without_ide, len(data["coverage"]))
    print("PASS", len(stages), "stages,", len(data["images"]), "screenshots;", OUTPUT)


def validate_browser(has_recording, without_ide, page_count):
    from playwright.sync_api import expect, sync_playwright

    group_counts = [len(g) for g in GALLERY.values()]
    total = sum(group_counts)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            for width, height in ((1440, 980), (390, 844), (320, 720)):
                page = browser.new_page(
                    viewport={"width": width, "height": height}, reduced_motion="reduce", offline=True
                )
                page.set_default_timeout(7500)
                errors = []
                page.on("pageerror", lambda error, target=errors: target.append(str(error)[:120]))
                page.on(
                    "console",
                    lambda msg, target=errors: target.append(msg.text[:120]) if msg.type == "error" else None,
                )
                page.goto(OUTPUT.as_uri())
                if has_recording:
                    page.locator("#film-heading").click()
                    marks = page.locator("#chapters button")
                    expect(marks).to_have_count(len(CHAPTERS))
                    video = page.locator("#video")
                    # Evaluate in the page world; the offline template deliberately disallows eval.
                    for i in (2, 1, 0, *range(3, len(CHAPTERS))):
                        expect(marks.nth(i)).to_contain_text(CHAPTERS[i][1])
                        marks.nth(i).click()
                        video.evaluate(
                            """async (v, i) => {
                            const since=performance.now()
                            while (performance.now()-since<12000) {
                                if (v.error) throw Error(v.error.message)
                                const delta=v.currentTime-data.recording.starts[i]
                                if (!v.paused && !v.seeking && v.readyState>=2 && delta>.07 && delta<5 &&
                                    v.videoWidth===1080 && v.videoHeight===1920 &&
                                    Math.abs(v.duration-data.recording.duration)<.1) return
                                await new Promise(resolve=>setTimeout(resolve,65))
                            }
                            throw Error('No playback at chapter '+i+' time '+v.currentTime)
                        }""",
                            i,
                        )
                        expect(marks.nth(i)).to_have_attribute("aria-current", "true")
                        assert page.evaluate("document.documentElement.scrollWidth") <= width
                    assert video.evaluate("v=>v.src.startsWith('blob:') && v.src.length<200")
                    page.locator("#film-heading").click()
                    expect(video).to_have_js_property("paused", True)
                    print("PASS Offline chapter playback", width, "px")
                else:
                    expect(page.locator("#recording")).to_be_hidden()
                expect(page.locator("#loads article")).to_have_count(3)
                expect(page.locator("#burst-data tr")).to_have_count(6)
                expect(page.locator("#burst-data tr").first).to_contain_text("骑手接单")
                expect(page.locator("#burst-data tr").last).to_contain_text("库存不足")
                expect(page.locator("#burst-data tr").last.locator("td").nth(1)).to_have_text("20")
                expect(page.locator("#loads article").last).to_contain_text("48 个并发用户")
                expect(page.locator("#loads article").last).to_contain_text("补件后通过")
                for i, count in enumerate([*group_counts, total]):
                    page.locator("#filters button").nth(i).click()
                    expect(page.locator("#shots button")).to_have_count(count)
                    assert page.evaluate("document.documentElement.scrollWidth") <= width
                assert page.evaluate("""async()=>{
                    for(const el of document.querySelectorAll('#shots img')){
                        el.loading='eager'; await el.decode(); if(el.naturalWidth<320)return false;
                    }
                    return true;
                }""")
                page.locator("#shots button").first.click()
                expect(page.locator("dialog")).to_be_visible()
                page.keyboard.press("ArrowLeft")
                expect(page.locator("#position")).to_have_text(f"{total} / {total}")
                page.locator("#next").click()
                expect(page.locator("#position")).to_have_text(f"01 / {total}")
                page.locator("#zoom").click()
                expect(page.locator("#zoom")).to_have_text("适应")
                page.keyboard.press("Escape")
                expect(page.locator("dialog")).not_to_be_visible()
                page.get_by_role("button", name="放大查看双联票打印页").click()
                page.locator("#large").evaluate("el=>el.decode()")
                page.locator("#close").click()
                expect(page.locator("#rows tr")).to_have_count(len(STAGES) - (2 if without_ide else 0))
                page.locator("#routes-heading").click()
                expect(page.locator("#routes li")).to_have_count(page_count)
                expect(page.locator("#routes")).to_contain_text("配送任务")
                expect(page.locator("#routes")).to_contain_text("移动审批")
                expect(page.locator("#routes li").filter(has_text="空状态")).to_have_count(0 if without_ide else 2)
                expect(page.locator("#routes li").filter(has_text="含商品")).to_have_count(0 if without_ide else 4)
                expect(page.locator("#routes li").filter(has_text="仅构建")).to_have_count(page_count if without_ide else 0)
                for title in ("部门概览", "配送路线", "我的岗位"):
                    expect(page.locator("#routes")).to_contain_text(title)
                if without_ide:
                    expect(page.locator("#status-label")).to_contain_text("微信模拟器待测")
                    expect(page.locator("#list-title")).to_contain_text("待测")

                assert page.evaluate("document.documentElement.scrollWidth") <= width
                page.locator("#outputs-heading").click()
                expect(page.locator("#jar-checksum")).to_have_text(re.compile(r"[0-9a-f]{64}"))
                page.locator("#preview-heading").click()
                expect(page.locator("#phone-preview")).to_be_visible()
                page.locator("#phone-preview").evaluate("el=>el.decode()")
                expect(page.locator("#accounts option")).to_have_count(len(ACCOUNT_GUIDE))
                active_job = page.locator('.role-shortcuts [aria-pressed="true"]')
                for title, login in (
                    ("总部管理员", "demo_admin"),
                    ("城市负责人", "city_lead"),
                    ("财务复核员", "finance"),
                    ("业务查阅员", "observer"),
                ):
                    page.locator(".role-shortcuts").get_by_role("button", name=title, exact=True).click()
                    expect(active_job).to_have_count(1)
                    expect(active_job).to_have_text(title)
                    expect(page.locator("#account")).to_have_text(login)
                    expect(page.locator("#accounts")).to_have_value(login)
                page.locator("#accounts").select_option("demo_rider")
                expect(active_job).to_have_count(0)
                for label, account, route, _ in ACCOUNT_GUIDE:
                    page.locator("#accounts").select_option(label=label)
                    expect(page.locator("#account")).to_have_text(account)
                    expect(page.locator("#route")).to_have_text(route)
                    phone = page.locator("#role-desk")
                    expect(phone).to_have_attribute("alt", label + "工作台实际截图")
                    assert phone.evaluate(
                        """async (i,account)=>{await i.decode()
                    return i.src===data.desks[account] && i.naturalWidth===390 && i.naturalHeight===844}""",
                        account,
                    )
                    assert page.evaluate("document.documentElement.scrollWidth") <= width
                page.locator("#next-role").click()
                expect(page.locator("#account")).to_have_text(ACCOUNT_GUIDE[0][1])
                page.locator("#prev-role").click()
                expect(page.locator("#account")).to_have_text(ACCOUNT_GUIDE[-1][1])
                if has_recording:
                    for label, login, _, _ in ACCOUNT_GUIDE:
                        page.locator("#accounts").select_option(login)
                        watch = page.locator("#watch-role")
                        expect(watch).to_contain_text(label)
                        chapter_index = next(i for i, (a, _) in enumerate(CHAPTERS) if a == login)
                        watch.click()
                        expect(video).to_have_js_property("paused", False)
                        expect(marks.nth(chapter_index)).to_have_attribute("aria-current", "true")
                        assert video.evaluate(
                            "(v, i)=>v.currentTime>=data.recording.starts[i] && "
                            "v.currentTime<(data.recording.starts[i+1] ?? v.duration)",
                            chapter_index,
                        ), login
                        page.locator("#film-heading").click()
                        expect(video).to_have_js_property("paused", True)
                    print("PASS Playback from all 19 role shortcuts", width, "px")
                assert not errors, errors[:3]
                page.close()
                print("PASS Offline report, all image previews, gallery controls and metrics", width, "px")
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--without-ide",
        action="store_true",
        help="Explicitly mark both simulator stages as untested and exclude all old IDE evidence.",
    )
    build(parser.parse_args().without_ide)
