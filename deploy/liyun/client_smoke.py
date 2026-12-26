"""Verify local or published desktop, phone and administration entry points with sample data."""
import argparse
import json
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile
from playwright.sync_api import sync_playwright, expect


def catalog(query):
    page = int(query["page"][0])
    count = int(query["page_size"][0])
    term = query.get("q", [""])[0]
    rows = []
    for variety, kind in (("张家界莓茶", "高山茶叶"), ("山野蜂蜜", "山野蜂蜜")):
        for i in range(10):
            rows.append(dict(
                name=f"{variety} · 原产地直供 {i+1} 号礼盒", merchant_name="武陵商行",
                description="模拟商品", category=kind, price_cents=1100*i+9900, stock=40+i,
                images=[dict(url="/mall-api/media/m_" + ("tea" if kind == "高山茶叶" else "honey"))],
            ))
    items = [row for row in rows if term in row["name"]]
    return json.dumps({"data":dict(items=items[(page-1)*count:page*count], total=len(items))}).encode()


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        path = url.path
        if path == "/mall-api/catalog/products":
            mime, data = "application/json", catalog(parse_qs(url.query))
        else:
            mapped = {
                "/mall-api/media/m_honey": "/static/liyun/honey-bottle-display.jpg",
                "/mall-api/media/m_tea": "/static/liyun/tea-product.jpg",
                "/": "/index.html", "/mall/": "/mall/index.html",
                "/ui/": "/ui/index.html", "/view/": "/view/index.html",
            }
            target = mapped.get(path, path)
            if path.startswith("/pages/") and not Path(path).suffix:
                target = "/index.html"
            try:
                data = self.server.archive.read("liyun-1215/public"+target)
            except KeyError:
                return self.send_error(404)
            mime = {".js":"text/javascript", ".css":"text/css", ".svg":"image/svg+xml"}.get(
                Path(target).suffix, mimetypes.guess_type(target)[0] or "application/octet-stream")
        # Match the single-range responses used by the player on the water source page.
        length = len(data)
        request = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if request and mime == "video/mp4":
            start = int(request[1])
            end = min(length - 1, int(request[2]) if request[2] else length - 1)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{length}")
                self.end_headers()
                return
            data = data[start:end+1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{length}")
        else:
            self.send_response(200)
        if mime == "video/mp4":
            self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A player can stop after reading the MP4 metadata or seek to another range.
            if mime != "video/mp4":
                raise


def issue_two(page, site, shot):
    page.goto(site+"/mall/#/workspace/water-paper-batches", wait_until="networkidle")
    expect(page.get_by_text("纸质水票批次印发", exact=True).first).to_be_visible()
    shot(page,"batches")
    page.get_by_role("button",name="新增",exact=True).click()
    form = page.locator(".el-dialog:visible")
    batch_name = "本地核销测试批次"
    form.locator("input[maxlength='120']").fill(batch_name)
    for label, key in (("发放门店", "water-outlets-1"), ("指定水品", "water-catalog-1")):
        form.locator(".el-form-item").filter(has_text=label).locator(".el-select").click()
        page.get_by_role("option").filter(has_text=key).first.click()
    field = form.get_by_role("spinbutton").first
    field.fill("2")
    field.blur()
    form.get_by_placeholder("请输入发放用途").fill("模拟数据测试")
    form.get_by_role("button",name="保存",exact=True).click()
    expect(form).to_have_count(0)
    selected = page.locator(".el-table__row").filter(has_text=batch_name).first
    selected.get_by_role("button",name="查看",exact=True).click()
    page.locator(".el-drawer:visible").get_by_role("button",name="批量生成票号和二维码").click()
    page.locator(".el-message-box").get_by_role("button",name="确认", exact=True).click()
    expect(selected).to_contain_text("已发放")
    shot(page, "issued")
    page.reload(wait_until="networkidle")
    expect(selected).to_contain_text("已发放")
    print("PASS Created and issued a new two-ticket batch and persisted the result after reload")
    return batch_name


def verify(browser, site, out):
    from ip_harness import BrowserProbe
    probe = BrowserProbe(site, out)
    expect.set_options(timeout=14000 if probe.public else 5000)
    total = 100 if probe.public else 20

    def open_at(route, width=1440, height=922, phone=False):
        page = probe.new_page(browser, width, height, phone)
        page.goto(site+route, wait_until="networkidle")
        return page

    def shot(page, name):
        if out:
            page.screenshot(path=out/(name+".png"), animations="disabled")

    page = open_at("/")
    shot(page, "desktop")
    expect(page.locator(".results button")).to_have_count(4)
    expect(page.frame_locator("iframe").locator(".reference-home")).to_be_visible()
    expect(page.locator(".result-count")).to_have_text(f"共 {total} 件")
    for width, height in [(1536,696),(1024,576),(900,650),(1440,922)]:
        page.set_viewport_size(dict(width=width,height=height))
        expect(page.locator(".turn")).to_be_in_viewport(ratio=1)
        expect(page.locator(".mobile iframe")).to_be_in_viewport(ratio=.998)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width == 1536:
            shot(page, "short-window")
    print("PASS Pager and phone frame visible without scrolling at four desktop sizes")
    page.get_by_role("button", name="莓茶", exact=True).click()
    expect(page.locator(".result-count")).to_have_text("共 10 件")
    page.get_by_role("button", name="下一页").click()
    expect(page.locator(".turn span")).to_have_text("2 / 3")
    selected_product = page.locator(".results button b").first.inner_text()
    assert "莓茶" in selected_product
    if not probe.public:
        assert "5 号礼盒" in selected_product
    page.locator(".results button").first.click()
    expect(page.locator("dialog h2")).to_have_text(selected_product)
    shot(page, "search-detail")
    page.keyboard.press("Escape")
    page.get_by_role("searchbox").fill("没有这个品种")
    page.get_by_role("searchbox").press("Enter")
    expect(page.locator(".result-count")).to_have_text("共 0 件")
    page.get_by_role("button", name="全部", exact=True).click()
    expect(page.locator(".result-count")).to_have_text(f"共 {total} 件")
    page.get_by_role("button", name="土特产商城").click()
    expect(page.frame_locator("iframe").locator(".specialty-home")).to_be_visible()
    page.get_by_role("button", name="岗位工作台").click()
    desk = page.frame_locator("iframe")
    expect(desk.get_by_text("切换身份")).to_be_visible()
    expect(desk.locator(".desk-login")).to_have_count(0)
    shot(page,"workdesk")
    page.close()
    print("PASS Wide preview, original storefront, specialty tab, staff desk, search, pagination, detail and empty state")
    page = open_at("/", 390, 844, True)
    expect(page.locator(".reference-home")).to_be_visible()
    expect(page.locator(".ly-desk")).to_have_count(0)
    shot(page,"mobile")
    page.locator(".specialty-entry").click()
    expect(page.locator(".specialty-home")).to_be_visible()
    page.close()
    print("PASS Direct phone home opens its specialty storefront")
    page = open_at("/mall/")
    expect(page.get_by_text("经营工作台", exact=True).first).to_be_visible()
    shot(page,"admin")
    page.goto(site+"/mall/#/work", wait_until="networkidle")
    assert page.locator('meta[name="liyun-sample"][content="true"]').count() == 1
    expect(page.locator(".office-preview iframe")).to_be_visible()
    expect(page.frame_locator(".office-preview iframe").get_by_text("切换身份")).to_be_visible()
    expect(page.locator('input[type=password]')).to_have_count(0)
    shot(page,"office")
    page.goto(site+"/mall/#/workspace/mall-products", wait_until="networkidle")
    page.get_by_role("button", name="查看", exact=True).first.click()
    loader = page.get_by_test_id("record-media-input")
    expect(loader).to_have_count(1)
    loader.set_input_files({"name":"模拟附件.png","mimeType":"image/png","buffer":page.screenshot()})
    expect(page.get_by_text("模拟附件.png").first).to_be_visible()
    expect(page.get_by_test_id("record-media-download").first).to_be_visible()
    shot(page, "media")
    page.keyboard.press("Escape")
    issue_two(page, site, shot)
    page.close()
    print("PASS Administration dashboard, offline role picker, attachments and ticket batches")
    result = dict(network=probe.finish(), desktop_sizes=["1536x696", "1024x576", "900x650", "1440x922"],
                  phone="390x844", catalog=total, search="莓茶", page2_product=selected_product,
                  empty_search=True, desk=True, attachment=True, issued=2, survived_reload=True)
    print("PASS Only permitted IP reads and no browser errors",site)
    return result


def main():
    from ip_harness import client_target
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser=argparse.ArgumentParser()
    parser.add_argument("release", type=Path)
    parser.add_argument("--screens", type=Path)
    parser.add_argument("--public-ip",action="store_true")
    parser.add_argument("--record",type=Path)
    args=parser.parse_args()
    with client_target(args.release, args.public_ip) as (site,_), sync_playwright() as pw:
        channel = os.getenv("MALL_BROWSER_CHANNEL") or (None if args.public_ip else "chrome")
        browser=pw.chromium.launch(channel=channel,headless=True)
        try:
            result = verify(browser, site, args.screens)
        finally:
            browser.close()
    if args.record:
        args.record.parent.mkdir(parents=True,exist_ok=True)
        args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")


if __name__=="__main__":
    main()
