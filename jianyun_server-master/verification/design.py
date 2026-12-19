"""Rebuild the grouped mobile design board. Only synthetic copy and the app's own vectors are used."""

import argparse
import base64
import json
import re
import struct
from contextlib import contextmanager
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[2]
ART = BASE / "liyun-miniapp/pages/liyun-work/static"
TITLE = "澧沄臻品-骑手与移动审批设计稿"
FOLDER = BASE / "移动设计稿"
WHITE = "#ffffff"
INK = "#133e3a"
BRAND = "#047765"
DARK = "#005649"
TEXT = "#355a56"
MUTED = "#57736f"
PALE = "#ddf6ec"
LINE = "#deede9"
BG = "#f0f6f4"
SUN = "#ffe394"
GOLD = "#a75b0b"
BLUE = "#2867ac"
INDIGO = "#6555b9"
WARM = "#fff0d8"
CORAL = "#b84831"
PINK = "#fff0eb"
SKY = "#e5f1ff"
LILAC = "#f1edff"
GRAY = "#92aaa3"
CHIP = "#f1f6f5"
BOARD = "#e7f1ed"
W, H = 390, 844
SX, SY = 430, 928
PAD = 58
BW = 5 * SX - 40 + 2 * PAD
BH = 2184
DEFS = '<linearGradient id="channel" x1="0" y1="0" x2="1" y2=".36"><stop stop-color="#045451"/><stop offset=".53" stop-color="#007e6c"/><stop offset="1" stop-color="#21af91"/></linearGradient><linearGradient id="index" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#d3f1e7"/><stop offset=".5" stop-color="#eef6f2"/><stop offset="1" stop-color="#f1f6f4"/></linearGradient>'
ICONS = {
    "home": "M3 10L12 3L21 10V21H15V14H9V21H3Z",
    "send": "M2 10L22 2L14 22L10 14L2 10ZM10 14L22 2",
    "scan": "M3 8V5Q3 3 5 3H9M15 3H19Q21 3 21 5V8M3 16V19Q3 21 5 21H9M15 21H19Q21 21 21 19V16M2 12H22",
    "map": "M3 6L9 3L15 6L21 3V18L15 21L9 18L3 21ZM9 3V18M15 6V21",
    "user": "M7 8A5 5 0 1 0 17 8A5 5 0 1 0 7 8M3 22Q4 15 12 15Q20 15 21 22",
    "check": "M2 12A10 10 0 1 0 22 12A10 10 0 1 0 2 12M7.5 12L10.5 15L16.5 9",
    "add": "M12 4V20M4 12H20",
    "pen": "M12 4H5Q3 4 3 6V19Q3 21 5 21H18Q20 21 20 19V11M9 15L10 11L19 2L22 5L13 14Z",
    "cal": "M5 5H19Q21 5 21 7V19Q21 21 19 21H5Q3 21 3 19V7Q3 5 5 5ZM8 3V7M16 3V7M3 10H21M9 15L11 17L15 13",
    "pin": "M12 22Q4 15 4 10A8 8 0 1 1 20 10Q20 15 12 22ZM9.5 10A2.5 2.5 0 1 0 14.5 10A2.5 2.5 0 1 0 9.5 10",
    "paste": "M8 12L14 6Q20 2 21 8L20 11L10 21Q4 24 2 17L3 14L14 3M7 15L14 8Q17 7 16 10L9 17",
    "bag": "M5 8H19L21 21H3ZM8 9V6A4 4 0 0 1 16 6V9",
    "shop": "M3 9L5 3H19L21 9Q19 15 15 10Q12 14 9 10Q5 14 3 9ZM5 14V21H19V14M9 21V16H15V21",
    "chart": "M4 20V11H7V20ZM11 20V4H14V20ZM18 20V9H21V20Z",
    "eye": "M2 12Q12 -2 22 12Q12 26 2 12ZM9 12A3 3 0 1 0 15 12A3 3 0 1 0 9 12",
    "lock": "M5 10H19V21H5ZM8 10V7A4 4 0 0 1 16 7V10M12 14V17",
    "coin": "M5 5H18V3L5 5Q3 6 3 8V18Q3 20 5 20H20V8H5M20 12H15A2 2 0 1 0 15 16H20Z",
    "right": "M9 5L16 12L9 19",
    "arrow": "M3 12H21M14 5L21 12L14 19",
    "down": "M12 4V20M5 13L12 20L19 13",
    "up": "M12 4V20M5 11L12 4L19 11",
    "close": "M5 5L19 19M5 19L19 5",
    "search": "M3 10A7 7 0 1 0 17 10A7 7 0 1 0 3 10M15 15L21 21",
    "phone": "M5 3L10 8L8 12L12 16L16 14L21 19L18 22Q5 19 2 6Z",
    "box": "M3 7L12 3L21 7V18L12 22L3 18ZM3 7L12 11L21 7M12 11V22M8 5L16 9V14",
}


class Art:
    def __init__(self, key):
        self.key = key
        self.n = 0
        self.nodes = []

    def add(self, s):
        self.nodes.append(s)

    @contextmanager
    def group(self, name, x=0, y=0):
        self.n += 1
        self.add(f'<g id="{self.key}-{self.n:02}-{escape(name)}" transform="translate({x} {y})">')
        yield
        self.add("</g>")

    def rect(self, x, y, w, h, c=WHITE, r=12, stroke="", alpha=1):
        edge = f' stroke="{stroke}"' if stroke else ""
        opacity = f' opacity="{alpha}"' if alpha != 1 else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"{edge}{opacity}/>')

    def disk(self, x, y, r, c):
        self.add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>')

    def path(self, d, c=INK, t=1):
        self.add(
            f'<path d="{d}" stroke="{c}" stroke-width="{t}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        )

    def rule(self, x, y, w, c=LINE):
        self.path(f"M{x} {y}h{w}", c)

    def label(self, x, y, value, size=14, weight=400, color=INK, anchor="start"):
        self.add(
            f'<text x="{x}" y="{y}" font-family="Noto Sans SC" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{color}">{escape(str(value))}</text>'
        )

    def mid(self, x, y, s, size=14, w=500, c=INK):
        self.label(x, y, s, size, w, c, "middle")

    def end(self, x, y, s, size=14, w=500, c=MUTED):
        self.label(x, y, s, size, w, c, "end")

    def icon(self, key, x, y, size=20, c=BRAND, weight=1.8):
        self.add(f'<g transform="translate({x - size / 2} {y - size / 2}) scale({size / 24})">')
        self.path(ICONS[key], c, weight)
        self.add("</g>")

    def button(self, x, y, w, h, copy, bg=BRAND, fg=WHITE, size=14, r=10, icon=None, weight=700):
        self.rect(x, y, w, h, bg, r)
        shift = 0
        if icon:
            shift = 11
            self.icon(icon, x + w / 2 - len(copy) * size / 2 - 3, y + h / 2, 17, fg, 2)
        self.mid(x + w / 2 + shift, y + h / 2 + 0.36 * size, copy, size, weight, fg)

    def pill(self, x, y, w, copy, c=BRAND, bg=PALE):
        self.button(x, y, w, 25, copy, bg, c, 12, 13, weight=500)

    def card(self, y, h, x=12, w=366):
        self.rect(x, y + 2, w, h, "#d9e9e3", 15, alpha=0.52)
        self.rect(x, y, w, h, WHITE, 15)

    def image(self, file, x, y, width):
        self.n += 1
        art = BASE / "liyun-miniapp/static/ly-map" if file in ("neighborhood", "courier") else ART
        code = (art / (file + ".svg")).read_text(encoding="utf-8")
        sw, _height = map(int, re.search('viewBox="0 0 (\\d+) (\\d+)"', code).groups())
        code = code.split(">", 1)[1].split("</svg>")[0]
        wheel = re.search(r'<g id="wheel">(.+?)</g>', code, re.DOTALL)
        if wheel:
            code = code.replace(wheel.group(0), "")
            code = re.sub(
                r'<use href="#wheel" x="(\d+)" y="(\d+)"/>',
                lambda m: f'<g transform="translate({m[1]} {m[2]})">{wheel[1]}</g>',
                code,
            )
        for name in set(re.findall('id="([^"]+)"', code)):
            ref = f"{self.key}_{self.n}_{name}"
            code = code.replace('id="' + name + '"', 'id="' + ref + '"').replace(
                "url(#" + name + ")", "url(#" + ref + ")"
            )
        self.add(
            f'<g id="{self.key}-{self.n:02}-{file}" transform="translate({x} {y}) scale({width / sw:.5f})">{code}</g>'
        )

    def hero(self, y, kicker, title, art="rider", cta=None, note="", compact=False):
        h = 114 if compact else 136
        with self.group("主视觉", 12, y):
            self.rect(0, 0, 366, h, "url(#channel)", 18)
            self.add(f'<path d="M18 {h}Q210 {h - 37} 362 {h - 12}Q358 {h} 346 {h}Z" fill="#00584f" opacity=".26"/>')
            self.disk(20, 24, 3, SUN)
            self.label(30, 28, kicker, 12, 500, "#dcfff4")
            self.label(17, 53 if compact and cta else 61, title, 21 if compact else 24, 700, WHITE)
            if cta:
                bw = 112 if len(cta) > 5 else 98
                self.button(17, h - 52, bw, 36, cta, SUN, INK, 13, 20)
            if note:
                self.label(18, 88, note, 13, 500, "#e0fff5")
            w = 155 if compact else 184
            self.image(
                art,
                366 - w - 1,
                (h - w * ({"rider": 218 / 350, "office": 210 / 316, "voucher": 218 / 330}[art])) / 2,
                w,
            )

    def header(self, title, person="配送员小周 · 配送员", desk=False):
        self.rect(0, 0, W, H, "url(#index)" if desk else BG, 22)
        with self.group("小程序导航栏"):
            self.rect(0, 0, W, 44, WHITE, 0)
            self.rect(14, 8, 69, 29, WHITE, 16, LINE)
            self.path("M34 18L29 23L34 28", INK, 1.8)
            self.path("M48 17V28", LINE)
            for i in [19, 23, 27]:
                self.rule(59, i, 10, INK)
            self.mid(195, 29, title, 17, 600)
        if desk:
            with self.group("个人资料"):
                name, role = person.split(" · ", 1)
                self.disk(34, 78, 19, BRAND)
                self.mid(34, 84, name[-1] if name.startswith("配送员") else name[0], 16, 700, WHITE)
                self.label(63, 76, name, 16, 700)
                self.label(63, 96, role, 12, 500, MUTED)
                self.button(280, 61, 96, 34, "切换身份  ↓", WHITE, BRAND, 13, 18)
        elif person:
            self.disk(18, 68, 3, BRAND)
            self.label(28, 73, person, 12, 500, TEXT)
            self.end(372, 73, "模拟身份  ﹀", 12, 500, BRAND)

    def tabs(self, y, items, at):
        with self.group("筛选标签", 12, y):
            self.rect(0, 0, 366, 42, "#e2eeea", 12)
            for i, name in enumerate(items):
                w = 360 / len(items)
                if i == at:
                    self.rect(3 + i * w, 3, w, 36, BRAND, 10)
                self.mid(3 + (i + 0.5) * w, 26, name, 14, 700 if i == at else 500, WHITE if i == at else TEXT)

    def nav(self, at, office=False, observer=False):
        labels = (
            ["工作台", "概览", "我的"]
            if observer
            else ["工作台", "审批", "申请", "进度", "我的"]
            if office
            else ["工作台", "配送", "核销", "路线", "我的"]
        )
        marks = (
            ["home", "eye", "user"]
            if observer
            else ["home", "check", "add", "cal", "user"]
            if office
            else ["home", "send", "scan", "map", "user"]
        )
        with self.group("底部岗位导航", 0, 786):
            self.rect(0, 0, 390, 58, WHITE, 0)
            self.rule(0, 0, 390)
            for i, (name, mark) in enumerate(zip(labels, marks)):
                x = (i + 0.5) * 390 / len(marks)
                color = BRAND if at == i else MUTED
                if i == 2 and len(marks) == 5:
                    self.disk(x, 10, 24, WHITE)
                    self.disk(x, 10, 20, "url(#channel)")
                    self.icon(mark, x, 10, 23, WHITE, 2)
                else:
                    if at == i:
                        self.rect(x - 18, 5, 36, 28, PALE, 14)
                    self.icon(mark, x, 19, 21, color, 2 if at == i else 1.6)
                if office and not observer and i == 1 and at == 0:
                    self.disk(x + 15, 10, 8, "#d85241")
                    self.mid(x + 15, 13.5, 4, 10, 600, WHITE)
                self.mid(x, 48, name, 11.5, 700 if at == i else 500, color)

    def stats(self, y, data):
        with self.group("当日统计", 12, y):
            self.card(0, 70, 0, 366)
            dx = 366 / len(data)
            for i, (num, txt) in enumerate(data):
                x = dx * (i + 0.5)
                if i:
                    self.path(f"M{dx * i} 16v38", LINE)
                self.mid(x, 32, num, 23, 700, DARK)
                self.mid(x, 54, txt, 12, 500, TEXT)

    def source(self):
        return "".join(self.nodes)


def desk(a, office=False):
    a.header("岗位工作台", "周宁 · 运营部 · 部门主管" if office else "配送员小周 · 澧沄臻品 · 配送员", True)
    a.hero(
        113,
        "模拟数据",
        "审批工作台" if office else "骑手工作台",
        "office" if office else "rider",
        "前往审批  ›" if office else "继续配送  ›",
    )
    with a.group("账号入口"):
        a.card(261, 44)
        a.icon("lock", 32, 283, 17)
        a.label(46, 288, "登录同站业务后台", 14, 600, BRAND)
        a.end(352, 287, "员工、管理岗与经营户", 12, 400, MUTED)
        a.icon("right", 364, 283, 14)
    with a.group("待办数量"):
        for i, (lbl, q) in enumerate([("待我审批", 4)] if office else [("配送中", 1), ("待接单", 2)]):
            x = 12 + 187 * i
            w = 366 if office else 179
            a.card(315, 49, x, w)
            a.label(x + 14, 345, lbl, 14, 600)
            a.end(x + w - 36, 347, q, 21, 700, GOLD)
            a.icon("arrow", x + w - 19, 340, 16)
    a.label(14, 395, "快捷办理", 16, 700)
    a.end(374, 394, "刷新待办", 13, 600, BRAND)
    shortcuts = (
        [("check", "移动审批", PALE, BRAND), ("pen", "发起申请", SKY, BLUE)]
        if office
        else [("send", "骑手配送", PALE, BRAND), ("scan", "水票核销", WARM, GOLD), ("pin", "配送路线", SKY, BLUE)]
    )
    for i, (icon, name, pale, tone) in enumerate(shortcuts):
        with a.group(name):
            x = 12 + i * (187 if office else 125)
            a.card(406, 66 if office else 87, x, 179 if office else 116)
            left = x + 10 if office else x + 39
            a.rect(left, 419, 39, 39, pale, 12)
            a.icon(icon, left + 19.5, 438.5, 22, tone, 2)
            if office:
                a.label(x + 57, 444, name, 15, 600)
            else:
                a.mid(x + 58, 481, name, 14, 600)
    if office:
        with a.group("最近待办"):
            a.card(483, 182)
            a.label(27, 518, "最新待办", 16, 700)
            a.end(361, 518, "全部待办  ›", 13, 600, BRAND)
            for i, (k, name, subtitle, tone, bg) in enumerate(
                [
                    ("请假", "年假申请 · 3 天", "陈悦 · 运营部", BLUE, SKY),
                    ("报销", "门店巡检差旅报销", "陈悦 · 运营部     ¥328.00", GOLD, WARM),
                ]
            ):
                y = 532 + i * 63
                a.rule(27, y, 335)
                a.rect(27, y + 11, 42, 42, bg, 12)
                a.mid(48, y + 36, k, 13, 600, tone)
                a.label(78, y + 26, name, 15, 600)
                a.label(78, y + 47, subtitle, 12, 400, MUTED)
                a.icon("right", 352, y + 31, 18, MUTED)
        y = 676
    else:
        with a.group("完成情况"):
            a.card(505, 131)
            a.label(27, 539, "今日配送", 16, 700)
            a.end(361, 539, "送达记录  ›", 13, 600, BRAND)
            a.rule(27, 554, 334)
            for i, (num, txt) in enumerate([(1, "在途订单"), (0, "今日送达"), (0, "回收空桶")]):
                x = 80 + 115 * i
                if i:
                    a.path(f"M{x - 57} 564v52", LINE)
                a.mid(x, 582, txt, 13, 500, MUTED)
                a.mid(x, 612, num, 23, 700, DARK)
        y = 647
    with a.group("岗位目录"):
        a.card(y, 784 - y)
        a.label(27, y + 31, "全部岗位", 16, 700)
        a.end(361, y + 31, "按身份查看  ›", 13, 600, BRAND)
        a.label(27, y + 57, "点选业务可切换模拟身份，登录后按实际岗位办理。", 12, 400, MUTED)
        for i, (icon, bg, c) in enumerate([("send", PALE, BRAND), ("scan", WARM, GOLD), ("map", LILAC, INDIGO)]):
            x = 81 + 113 * i
            a.rect(x - 20, y + 70, 40, 40, bg, 11)
            a.icon(icon, x, y + 90, 21, c)
    a.nav(0, office)


def task(a, active=False):
    a.header("骑手配送")
    a.hero(91, "社区送水 · 模拟数据", "在途任务" if active else "接单大厅", cta="核销水票  ›")
    a.stats(
        238, [(1 if active else 2, "可接订单"), (2 if active else 1, "在途订单"), (0, "今日送达"), (0, "回收空桶")]
    )
    a.tabs(319, ["待接单", "配送中", "已送达"], int(active))
    a.label(16, 387, "仅显示本人接取的订单" if active else "接单后显示详细收货地址", 13, 400, MUTED)
    if active:
        a.end(328, 387, "配送路线", 13, 600, BRAND)
    a.end(373, 387, "刷新", 13, 600, BRAND)
    for i in range(1 if active else 2):
        y = 402 + i * 248
        with a.group("在途订单" if active else "可接订单", 12, y):
            a.card(0, 352 if active else 131 if i else 236, 0, 366)
            a.label(15, 27, ["#WS268009", "＃WS268008"][i] + "    ·    12-13   09:2" + str(5 - i), 12, 400, MUTED)
            a.pill(294, 12, 58, "待装车" if active else "待接单")
            a.rect(15, 48, 21, 21, PALE, 6)
            a.mid(25, 63, "取", 12, 600, BRAND)
            a.label(46, 64, "澧沄社区送水点 " + str(i + 1), 14, 400, TEXT)
            a.path("M25 70v10", "#9bbbb1")
            a.rect(15, 82, 21, 21, WARM, 6)
            a.mid(25, 97, "送", 12, 600, GOLD)
            a.label(46, 99, "永定模拟社区" if active or i else "武陵源模拟社区", 18, 700)
            if i:
                continue
            if active:
                a.label(46, 124, "滨河公寓 1 栋 208", 13, 400, MUTED)
            h = 143 if active else 119
            a.rect(15, h, 336, 47, CHIP, 9)
            a.icon("box", 36, h + 23, 18)
            a.label(53, h + 28, "澧沄桶装水（模拟）  " + ("12.5 L" if active else "15 L"), 14, 500)
            a.end(334, h + 29, "×  3" if active else "×  1", 15, 700, DARK)
            if active:
                a.button(15, 201, 164, 38, "模拟导航", PALE, BRAND, 13, 8, "send")
                a.button(187, 201, 164, 38, "复制地址", CHIP, TEXT, 13, 8, "paste")
                a.rule(56, 260, 248, LINE)
                for j, k in enumerate(["装车", "出发", "签到", "签收"]):
                    x = 56 + j * 83
                    if not j:
                        a.disk(x, 260, 8, WARM)
                    a.disk(x, 260, 4, "#ffa62d" if not j else "#c3d9d2")
                    a.mid(x, 282, k, 12, 600, GOLD if not j else MUTED)
                for x, k, b, c, w in [
                    (15, "退单", CHIP, TEXT, 94),
                    (117, "上报异常", PINK, CORAL, 106),
                    (231, "清点装车", BRAND, WHITE, 120),
                ]:
                    a.button(x, 295, w, 43, k, b, c, 14, 10)
            else:
                a.button(15, 178, 336, 44, "立即接单")
    a.nav(1)


def sketch(a):
    with a.group("模拟街区与首站", 15, 93):
        a.add('<defs><clipPath id="rider-viewport"><rect width="360" height="180" rx="8"/></clipPath></defs>')
        a.add('<g clip-path="url(#rider-viewport)">')
        a.image("neighborhood", 0, 0, 360)
        a.add('</g>')
        a.rect(7, 9, 74, 24, WHITE, 12)
        a.disk(19, 21, 3, BRAND)
        a.label(28, 25, "模拟地图", 11, 600, DARK)
        a.disk(342, 21, 11, WHITE)
        a.path("M344 13L339 21H345Z", "#ef6849", 2)
        a.path("M340 28L339 21H345Z", DARK, 2)
        a.mid(86, 116, "青云公园", 10, 600, "#407852")
        a.mid(187, 27, "云溪", 10, 600, "#39759a")
        a.mid(270, 116, "栖云里", 10, 600, "#407852")
        a.path("M46 138H127V87H245V49H311", "#038b70", 6)
        for x, y in ((86, 138), (186, 87), (278, 49)):
            a.path(f"M{x - 1} {y - 2}l2 2-2 2", WHITE, 1.4)
        for x, y in ((127, 113), (245, 68)):
            a.path(f"M{x - 2} {y + 1}l2-2 2 2", WHITE, 1.4)
        for x, y, c, title in ((46, 138, DARK, "起"), (311, 40, "#ed7036", "终")):
            a.disk(x, y, 13, WHITE)
            a.disk(x, y, 11, c)
            a.mid(x, y + 4, title, 12, 700, WHITE)


def journey(a):
    a.header("配送路线")
    a.card(92, 247)
    sketch(a)
    a.label(25, 299, "首站 · 武陵源模拟社区", 16, 700)
    a.label(25, 321, "在途 2 单 · 共 4 件商品", 13, 500, MUTED)
    a.button(267, 286, 99, 40, "模拟导航", BRAND, WHITE, 13, 20, "send")
    a.label(15, 370, "送达清单", 17, 700)
    a.label(94, 369, "可调整顺序", 12, 400, MUTED)
    a.end(372, 370, "恢复默认    刷新", 13, 600, BRAND)
    a.add('<path d="M25 414V753" stroke="#abcfc4" stroke-dasharray="3 3"/>')
    for i, (title, detail) in enumerate(
        [("武陵源模拟社区", "观音桥小区 5 栋 301"), ("永定模拟社区", "滨河公寓 1 栋 208")]
    ):
        y = 385 + i * 197
        with a.group("站点" + str(i + 1), 0, y):
            a.disk(25, 28, 13, PALE if i else BRAND)
            a.mid(25, 33, i + 1, 14, 700, BRAND if i else WHITE)
            a.card(0, 187, 46, 332)
            a.label(58, 30, title, 17, 700)
            a.pill(304, 11, 61, "待装车")
            a.label(58, 53, detail, 13, 500, TEXT)
            a.label(58, 73, "#WS26800" + str(8 + i) + " · " + str(1 + i * 2) + " 件", 12, 400, MUTED)
            a.button(58, 84, 151, 39, "模拟导航", PALE, BRAND, 13, 8, "send")
            a.button(215, 84, 151, 39, "复制地址", CHIP, TEXT, 13, 8, "paste")
            for j, k in enumerate(["up", "down"]):
                x = 58 + 46 * j
                a.rect(x, 132, 39, 42, CHIP, 8)
                a.icon(k, x + 19, 153, 19, GRAY if i == j else BRAND)
            a.button(150, 132, 216, 42, "清点装车   ›")
    a.nav(3)


def voucher(a):
    a.header("水票核销")
    a.hero(91, "模拟数据 · 同城核销", "核销水票", "voucher", "扫一扫")
    a.tabs(241, ["纸质水票", "电子水票"], 0)
    with a.group("查询票码"):
        a.card(296, 191)
        a.label(27, 327, "纸票二维码", 16, 700)
        a.rect(27, 341, 336, 46, CHIP, 10)
        a.label(40, 369, "WATER  ·  000152", 15, 500)
        a.label(27, 411, "扫描核销联，纸票只可使用一次。", 13, 400, MUTED)
        a.button(27, 426, 164, 44, "取模拟票码", PALE, BRAND)
        a.button(199, 426, 164, 44, "查询水票")
    with a.group("交付确认"):
        a.rect(12, 500, 366, 185, "#f7fffe", 15, "#96d0c1")
        a.label(27, 532, "澧沄桶装水 · 15 L", 16, 700)
        a.pill(301, 512, 61, "可核销")
        a.label(27, 559, "澧沄社区送水点 · 纸质水票", 13, 400, MUTED)
        a.label(27, 595, "本次交付（桶）", 14, 500)
        a.end(361, 595, "1", 17, 700, INK)
        a.rule(27, 609, 336)
        a.button(27, 624, 336, 44, "确认核销")
    a.card(698, 73)
    a.label(27, 730, "本人核销记录", 16, 700)
    a.end(361, 730, "刷新", 13, 600, BRAND)
    a.label(27, 755, "暂无核销记录", 12, 400, MUTED)
    a.nav(2)


def inbox(a):
    a.header("移动审批", "周宁 · 运营部")
    a.hero(91, "部门主管", "待我审批 4", "office", "＋ 发起申请", compact=True)
    a.tabs(216, ["待我审批", "我已办理", "我的申请", "待补件"], 0)
    with a.group("类型筛选与查找"):
        for i, n in enumerate(["全部", "请假", "报销", "用章", "采购", "合同", "出差", "外出"]):
            a.button(
                12 + 46.3 * i,
                267,
                42,
                32,
                n,
                PALE if i == 0 else WHITE,
                BRAND if i == 0 else TEXT,
                12,
                17,
                weight=500,
            )
        a.rect(12, 309, 327, 40, WHITE, 10)
        a.label(25, 334, "搜索标题、申请人或部门", 13, 400, MUTED)
        a.end(374, 334, "刷新", 13, 600, BRAND)
    for i, (kind, title, summary, ic, bg, c) in enumerate(
        [
            ("请假", "年假申请 · 3 天", "年假 2026-12-20 至 2026-12-22", "cal", SKY, BLUE),
            ("报销", "门店巡检差旅报销", "差旅 · 陈悦 · 2026-12-12", "coin", WARM, GOLD),
        ]
    ):
        with a.group(kind, 12, 359 + i * 204):
            a.card(0, 193, 0, 366)
            a.rect(14, 15, 30, 30, bg, 9)
            a.icon(ic, 29, 30, 17, c)
            a.label(52, 36, kind + "申请", 14, 500)
            a.pill(268, 16, 82, "待部门审批", GOLD, WARM)
            a.label(14, 73, title, 16, 700)
            a.label(14, 97, "陈悦 · 运营部", 13, 400, MUTED)
            a.rect(14, 110, 338, 42, CHIP, 9)
            a.label(24, 136, summary, 13, 400, TEXT)
            if i:
                a.end(342, 137, "¥328.00", 17, 700, DARK)
            a.label(14, 176, "2026-12-13 09:2" + str(4 - i), 12, 400, MUTED)
            a.end(350, 176, "去审批  ›", 13, 600, BRAND)
    a.nav(1, True)


def detail(a):
    a.header("移动审批", "周宁 · 运营部")
    a.label(15, 110, "‹  返回列表", 14, 600, BRAND)
    a.end(374, 110, "版本 1 · 请假申请", 12)
    with a.group("申请摘要"):
        a.card(130, 282)
        a.label(27, 163, "年假申请 · 3 天", 19, 700)
        a.pill(278, 143, 84, "待部门审批")
        a.label(27, 188, "陈悦 · 运营部 · 2026-12-13  09:24", 13, 400, MUTED)
        for i, (label, value) in enumerate(
            [("请假类型", "年假"), ("开始日期", "2026-12-20"), ("结束日期", "2026-12-22"), ("工作交接人", "李小青")]
        ):
            y = 220 + i * 36
            a.label(27, y, label, 14, 400, MUTED)
            a.end(362, y, value, 14, 500, INK)
            a.rule(27, y + 13, 336)
        a.label(27, 366, "申请说明", 13, 500, MUTED)
        a.label(27, 391, "已安排同组人员跟进当天订单，紧急事项可电话联系。", 13, 400, INK)
    with a.group("进度和历史"):
        a.card(423, 168)
        a.label(27, 454, "办理进度", 16, 700)
        a.label(27, 485, "部门审批  →  人事复核", 13, 500, MUTED)
        a.path("M34 510v54", LINE, 2)
        for i in [0, 1]:
            a.disk(34, 510 + i * 53, 7, PALE)
            a.disk(34, 510 + i * 53, 4, BRAND)
        a.label(50, 515, "陈悦 · 发起申请", 14, 600)
        a.end(360, 515, "12-13 09:24", 12)
        a.label(50, 536, "申请人 · 提交申请", 12, 400, MUTED)
        a.label(50, 568, "待部门审批", 14, 700, BRAND)
    with a.group("常用意见"):
        a.card(602, 168)
        a.label(27, 633, "审批意见", 16, 700)
        for x, width, txt, sel in [
            (27, 118, "已核对，情况属实", False),
            (151, 88, "交接已确认", True),
            (246, 116, "请补充相关凭证", False),
        ]:
            a.button(
                x,
                647,
                width,
                32,
                txt,
                PALE if sel else CHIP,
                BRAND if sel else TEXT,
                12,
                17,
                weight=600 if sel else 400,
            )
        a.rect(27, 691, 336, 63, CHIP, 10, LINE)
        a.label(38, 716, "交接已确认", 14, 500)
    with a.group("决策操作"):
        a.rect(0, 784, 390, 60, WHITE, 0)
        for i, (label, bg, c) in enumerate(
            [("驳回", PINK, CORAL), ("退回补件", PALE, BRAND), ("同意", BRAND, WHITE)]
        ):
            a.button(12 + 124 * i, 792, 117, 44, label, bg, c)


def board(a):
    a.header("部门概览", "秦阳 · 运营部")
    a.hero(91, "2026-12 · 运营部", "本月 10 件", "office", note="按申请发起月份统计")
    with a.group("审批进度"):
        a.card(239, 182)
        a.label(27, 271, "审批进度", 16, 700)
        a.end(361, 271, "刷新", 13, 600, BRAND)
        a.rect(27, 289, 335, 11, PALE, 6)
        x = 27
        for count, col in [(5, "#eba239"), (3, "#0d997a"), (1, "#5999c8"), (1, "#cf5d50")]:
            a.rect(x, 289, 33.5 * count, 11, col, 3)
            x += 33.5 * count
        for i, (count, col, label) in enumerate(
            [
                (5, "#eba239", "待审批"),
                (3, "#0d997a", "已通过"),
                (1, "#5999c8", "待补件"),
                (1, "#cf5d50", "已驳回"),
                (0, GRAY, "已撤回"),
            ]
        ):
            x = 32 + (i % 2) * 171
            y = 328 + 35 * (i // 2)
            a.disk(x, y - 4, 4, col)
            a.label(x + 12, y, label, 13, 500, MUTED)
            a.end(x + 138, y, count, 16, 700, INK)
    with a.group("分类汇总"):
        a.card(434, 272)
        a.label(27, 466, "各类申请", 16, 700)
        for i, (k, ic, value, sub, amt) in enumerate(
            [
                ("请假", "cal", 4, "待审批 2   ·   已通过 2", 168),
                ("报销", "coin", 3, "待审批 1   ·   待补件 1   ·   已通过 1", 112),
                ("采购", "bag", 3, "待审批 2   ·   已驳回 1", 0),
            ]
        ):
            y = 482 + i * 73
            a.rule(27, y, 335)
            a.icon(ic, 38, y + 22, 19, BRAND)
            a.label(57, y + 26, k, 14, 600)
            a.end(360, y + 27, str(value) + " 件", 15, 700, INK)
            a.rect(27, y + 37, 335, 5, CHIP, 2)
            if amt:
                a.rect(27, y + 37, amt, 5, BRAND, 2)
            a.label(27, y + 61, sub, 12, 400, MUTED)
    a.label(20, 735, "仅含所属城市、本部门的汇总件数。", 13, 400, MUTED)
    a.label(20, 755, "个人信息、金额与附件不在此展示。", 13, 400, MUTED)
    a.nav(1, True, True)


def picker(a):
    desk(a, True)
    with a.group("模拟岗位选择"):
        a.rect(0, 0, 390, 844, "#0a2728", 0, alpha=0.42)
        a.rect(0, 223, 390, 621, WHITE, 20)
        a.label(15, 258, "选择模拟身份", 18, 700)
        a.icon("close", 358, 252, 20, TEXT)
        a.label(15, 287, "仅切换本机模拟数据。业务账号的岗位由后台授权。", 13, 400, MUTED)
        for i, name in enumerate(["配送与站点", "员工与审批", "专业复核", "经营与管理"]):
            a.button(
                14 + 184 * (i % 2),
                304 + 42 * (i // 2),
                178,
                37,
                name,
                BRAND if i == 1 else CHIP,
                WHITE if i == 1 else TEXT,
                13,
                9,
            )
        for i, (title, name) in enumerate(
            [
                ("员工", "陈悦"),
                ("部门主管", "周宁"),
                ("人事主管", "林瑶"),
                ("财务复核员", "程敏"),
                ("城市负责人", "高晴"),
            ]
        ):
            y = 406 + i * 69
            if i == 1:
                a.rect(14, y - 3, 362, 66, "#e9f9f3", 11)
            a.disk(41, y + 28, 19, "#cdf1e1")
            a.mid(41, y + 34, name[0], 15, 600, DARK)
            a.label(70, y + 23, title, 15, 700)
            a.label(70, y + 45, name, 13, 400, MUTED)
            a.icon("check" if i == 1 else "right", 354, y + 29, 19, BRAND if i == 1 else MUTED)
            if i != 1:
                a.rule(22, y + 63, 340)
    a.rect(119, 821, 152, 5, INK, 3)


PANELS = [
    ("骑手工作台", desk),
    ("接单大厅", task),
    ("在途任务", lambda a: task(a, True)),
    ("配送路线", journey),
    ("水票核销", voucher),
    ("岗位切换", picker),
    ("审批工作台", lambda a: desk(a, True)),
    ("移动审批", inbox),
    ("办理意见", detail),
    ("部门概览", board),
]


def svg(w, h, inside):
    value = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs>{DEFS}</defs>{inside}</svg>'
    root = ET.fromstring(value)
    ids = [n.attrib["id"] for n in root.iter() if "id" in n.attrib]
    assert len(ids) == len(set(ids))
    assert not re.search("https:|<image|<foreignObject|<script", value)
    return value


def captures():
    # Use only the current, completed local run. Never put screenshot pixels in Figma exports.
    from report import TARGET, evidence

    result = []
    run = json.loads((TARGET / "verification-results/journeys.json").read_text(encoding="utf8"))
    assert run["name"] == "journeys" and run["ok"] is True and len(run["checks"]) >= 18
    assert any("Local map moves, pauses" in item for item in run["checks"])
    for number in [46, 3, 4, 47, 5, 45, 2, 6, 52, 53]:
        (shot,) = (TARGET / "acceptance").glob(f"{number:02}-*.png")
        data = evidence(shot.relative_to(TARGET), "journeys", {"journeys": run}).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", data[16:24]) == (W, H)
        result.append("data:image/png;base64," + base64.b64encode(data).decode("ascii"))
    return result


def build(compare=False):
    shots = captures() if compare else None
    FOLDER.mkdir(exist_ok=True)
    all_art = Art("LIYUN")
    a = all_art
    a.rect(0, 0, BW, BH, BOARD, 0)
    with a.group("品牌与色彩"):
        a.rect(0, 0, BW, 153, INK, 0)
        a.label(58, 52, "澧沄臻品    /    小程序", 21, 500, "#a3dfc7")
        a.label(56, 112, "骑手配送与移动审批", 46, 700, WHITE)
        a.label(530, 111, "岗位工作台     ·     390 × 844     ·     模拟数据", 20, 500, "#cef0e5")
        swatches = [
            (BRAND, "主操作"),
            (PALE, "辅助"),
            (SUN, "重点"),
            (BLUE, "办公"),
            (PINK, "驳回"),
            (WHITE, "卡片"),
        ]
        for i, (col, title) in enumerate(swatches):
            x = 1248 + i * 154
            a.rect(x, 49, 128, 24, col, 9)
            a.label(x, 106, title + "   " + col.upper(), 14, 500, "#e1f4ec")
    chunks = []
    for i, (name, fn) in enumerate(PANELS):
        x, y = PAD + (i % 5) * SX, 226 + (i // 5) * SY
        key = f"S{i + 1:02}"
        pane = Art(key)
        with pane.group(name):
            fn(pane)
        art = pane.source()
        full = svg(W, H, art)
        chunks.append(full)
        with a.group(f"画板{i + 1:02}-{name}", x, y):
            a.label(0, -22, f"{i + 1:02}", 17, 700, BRAND)
            a.label(37, -22, name, 21, 700, INK)
            a.rect(-2, -2, W + 4, H + 5, "#cbded6", 24)
            a.add(art)
        (FOLDER / f"{i + 1:02}-{name}.svg").write_text(full, encoding="utf8")
    a.rule(PAD, 2056, BW - 2 * PAD, "#b9d3ca")
    for i, (t, u) in enumerate(
        [
            ("配送", "接单后显示地址，可调整送达顺序，按站点模拟骑行。"),
            ("审批", "先核对资料，再写意见。确认一单后可查看下一单。"),
            ("查阅", "部门概览只展示本城市、本部门的月度汇总件数。"),
        ]
    ):
        x = PAD + i * 714
        a.label(x, 2100, t, 20, 700, BRAND)
        a.label(x, 2137, u, 18, 400, TEXT)
    document = svg(BW, BH, all_art.source())
    (BASE / (TITLE + ".svg")).write_text(document, encoding="utf8")
    labels = ["全部画板"] + [n for n, _ in PANELS]
    template = Path(__file__).with_name("design.html").read_text(encoding="utf-8")
    assert template.count("__DESIGN_DATA__") == 1
    bounds = [
        [(PAD + (i % 5) * SX) * 100 / BW, (226 + (i // 5) * SY) * 100 / BH, W * 100 / BW, H * 100 / BH]
        for i in range(len(PANELS))
    ]
    payload = {"labels": labels, "images": [document, *chunks], "shots": shots, "bounds": bounds}
    preview = template.replace(
        "__DESIGN_DATA__", json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    )
    (BASE / (TITLE + ".html")).write_text(preview, encoding="utf8")
    print(
        "design:",
        len(chunks),
        "screens /",
        document.count("<text "),
        "text layers /",
        document.count("<g id="),
        "named groups /",
        len(document.encode("utf8")),
        "bytes",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compare", action="store_true", help="Embed matching local H5 screenshots in the viewer only"
    )
    build(parser.parse_args().compare)
