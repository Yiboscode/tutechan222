"""Consumer, shop and rider exercise in one empty browser context using the public IP."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
from PIL import Image
from playwright.sync_api import sync_playwright,expect
import zxingcpp
from check_merchant_timing import target
from ip_harness import PUBLIC,BrowserProbe


def check(screens,origin=PUBLIC):
    probe=BrowserProbe(origin,screens)
    hub=origin+"/pages/liyun-water/"
    with sync_playwright() as pw,TemporaryDirectory() as tmp:
        br=pw.chromium.launch(headless=True)
        page=probe.new_page(br,390,844,phone=True,timezone_id="Asia/Shanghai")
        expect.set_options(timeout=11000)
        def goto(path):
            page.goto(hub+path,wait_until="networkidle")
            expect(page.locator(".water-page")).to_be_visible()
        def press(label,parent=page):
            parent.get_by_text(label,exact=True).filter(visible=True).first.click()
        def confirm(label,ok=True):
            modal=page.locator("uni-modal:visible")
            expect(modal).to_contain_text(label)
            modal.locator(".uni-modal__btn_primary" if ok else ".uni-modal__btn_default").click()
        def shot(name):
            page.locator("uni-toast:visible").first.wait_for(state="hidden")
            probe.shot(page,name)
        def stock():
            return int(re.search(r"库存\s*(\d+)",page.locator(".water-row.product.chosen").inner_text())[1])
        def status(row,text):
            expect(row.locator(".water-tag")).to_have_text(text)
        try:
            goto("community")
            p=page.locator(".water-row.product").filter(has_text="15 L")
            p.click()
            page.locator(".water-input input").first.fill("模拟楼 2 栋 1208")
            page.locator(".water-step-button").last.click()
            expect(page.locator(".water-rule .water-price")).to_have_text("¥58")
            before=stock()
            press("提交订水订单")
            confirm("授权社区订水")
            confirm("确认模拟支付 ¥58",False)
            new=page.locator(".order.water-rule").first
            status(new,"待模拟支付")
            assert stock()==before-2
            press("取消订单",new)
            confirm("取消订单")
            status(new,"已取消")
            assert stock()==before
            print("PASS 2 x 15L, stock reserved then restored after cancellation",flush=True)
            press("提交订水订单")
            confirm("确认模拟支付 ¥58")
            status(new,"待门店交接")
            serial=new.locator(".water-muted").first.inner_text().split(" · ")[0].strip()
            assert serial and stock()==before-2
            new.scroll_into_view_if_needed()
            shot("community-paid")
            goto("workbench?tab=delivery&actor=store-yong")
            task=page.locator(".water-panel").filter(has_text=serial).first
            status(task,"待门店交接")
            press("交付社区配送",task)
            confirm("交付社区配送")
            status(task,"待骑手接单")
            goto("workbench?tab=delivery&actor=rider-yong")
            status(task,"待骑手接单")
            expect(task).not_to_contain_text("1208")
            press("接取任务",task)
            confirm("接取任务")
            status(task,"配送中")
            expect(task).to_contain_text("1208")
            task.scroll_into_view_if_needed()
            shot("community-rider")
            press("确认送达",task)
            confirm("确认送达")
            expect(page.locator(".water-notice")).to_contain_text("已送达")
            goto("community")
            received=page.locator(".order.water-rule").filter(has_text=serial)
            status(received,"待确认收货")
            press("确认收货",received)
            confirm("确认收货")
            status(received,"已完成")
            page.reload(wait_until="networkidle")
            status(received,"已完成")
            expect(received).to_contain_text("× 2")
            assert int(re.search(r"库存\s*(\d+)",p.inner_text())[1])==before-2
            received.scroll_into_view_if_needed()
            shot("community-completed")
            print("PASS same sample order from customer to store, rider and receipt, reload and final stock",flush=True)
            goto("workbench?tab=issue")
            press("纸质水票")
            page.locator(".water-field").filter(has_text="发放张数").locator("input").fill("1")
            press("生成纸票及二维码")
            confirm("生成纸质水票")
            expect(page.locator(".water-notice")).to_contain_text("已生成 1 张纸质水票")
            press("查看双联票面")
            expect(page.locator(".paper-ticket-preview")).to_be_visible()
            with page.expect_download() as dl:
                press("保存正反面票样")
            filename=Path(tmp)/"issue.png"
            dl.value.save_as(filename)
            with Image.open(filename) as sample:
                width,height=sample.size
                decoded=[]
                for y1,y2 in [(0,height//2),(height//2,height)]:
                    codes=zxingcpp.read_barcodes(sample.crop((0,y1,width,y2)),formats=zxingcpp.BarcodeFormat.QRCode)
                    assert len(codes)==1 and codes[0].valid
                    decoded.append(codes[0].text)
                assert decoded[0]==decoded[1] and decoded[0].startswith("t=")
            shot("community-voucher")
            print("PASS mobile printed ticket, QR on both sides of the downloaded image matched",flush=True)
            goto("workbench?tab=redeem&actor=rider-yong")
            code=page.locator(".water-input input").first
            code.fill(decoded[0])
            press("查询水票")
            press("确认交付并核销")
            confirm("确认核销")
            expect(page.locator(".water-notice")).to_contain_text("已核销 1 桶")
            page.reload(wait_until="networkidle")
            code.fill(decoded[0])
            press("查询水票")
            expect(page.locator(".water-notice")).to_contain_text("该纸票已核销，不可重复使用")
            expect(page.get_by_text("确认交付并核销",exact=True)).to_have_count(0)
            shot("community-repeat")
            print("PASS rider accepted the decoded paper code once, rejected it after reload",flush=True)
        finally:
            br.close()
    return dict(network=probe.finish(),quantity=2,liters=15,amount=58,cancel_restored=True,stock_before=before,stock_after=before-2,
                order_steps=["待模拟支付","待门店交接","待骑手接单","配送中","待确认收货","已完成"],
                handoff_same_id=True,address_after_accept=True,paper_image=[width,height],decoded_sides=2,
                redeemed=1,repeat_blocked=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path)
    cli.add_argument("--local-h5",type=Path)
    args=cli.parse_args()
    with target(args.local_h5) as origin:
        result=check(args.screens,origin)
    args.record.parent.mkdir(parents=True,exist_ok=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
