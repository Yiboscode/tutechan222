"""Issue a paper batch in a disposable IP browser, scan its actual pixels, and verify redemption."""
import argparse
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from io import BytesIO
from PIL import Image
from playwright.sync_api import sync_playwright,expect
import zxingcpp
from client_smoke import issue_two
from ip_harness import PUBLIC, BrowserProbe


def decode(qr):
    hits=zxingcpp.read_barcodes(Image.open(BytesIO(qr.screenshot())),formats=zxingcpp.BarcodeFormat.QRCode)
    assert len(hits)==1 and hits[0].valid
    return hits[0].text


def check(screens):
    probe=BrowserProbe(PUBLIC,screens)
    with sync_playwright() as pw, TemporaryDirectory() as temp:
        br=pw.chromium.launch(headless=True)
        page=probe.new_page(br,1440,980)
        expect.set_options(timeout=9500)
        drawer=page.locator(".el-drawer:visible")
        form=page.locator(".el-dialog:visible")
        rows=page.locator(".el-table__body .el-table__row")
        def go(slug):
            page.goto(PUBLIC+"/mall/#/workspace/water-"+slug,wait_until="networkidle")
            expect(rows.first).to_be_visible()
        def click(parent,label):
            parent.get_by_role("button",name=label,exact=True).click()
        def close():
            page.keyboard.press("Escape")
            expect(drawer).to_have_count(0)
        def add_query(title,code,outlet):
            go("redemption-counter")
            click(page,"新增")
            form.locator("input[maxlength='120']").fill(title)
            form.locator(".el-form-item").filter(has_text="办理门店").locator(".el-select").click()
            page.get_by_role("option").filter(has_text="water-outlets-"+str(outlet)+" ").first.or_(
                page.get_by_role("option").filter(has_text=re.compile("water-outlets-"+str(outlet)+r"\b")).first
            ).first.click()
            form.locator(".el-form-item").filter(has_text="纸票编号").locator("input").fill(code)
            click(form,"保存")
            expect(form).to_have_count(0)
            click(rows.filter(has_text=title).first,"查看")
            click(drawer,"查验水票或水卡")
        def reject(title,code,outlet,reason,shot):
            add_query(title,code,outlet)
            expect(drawer.locator(".detail-top")).to_contain_text("已拒绝")
            expect(drawer.locator(".row-detail")).to_contain_text(reason)
            expect(drawer.get_by_role("button",name="确认交付并核销")).to_have_count(0)
            probe.shot(page,shot)
            close()
            print("PASS",title,reason,flush=True)
        def redeem(title,code,handoff):
            add_query(title,code,1)
            expect(drawer.locator(".detail-top")).to_contain_text("已查验")
            click(drawer,"确认交付并核销")
            n=form.get_by_role("spinbutton").first
            n.fill("1")
            n.blur()
            form.locator(".el-form-item").filter(has_text="交付凭证").locator("input").fill(handoff)
            form.locator(".el-dialog__footer .el-button--primary").click()
            expect(form).to_have_count(0)
            expect(drawer.locator(".detail-top")).to_contain_text("已核销")
            expect(drawer.locator(".row-detail")).to_contain_text("已核销 1 桶 · "+handoff)
            probe.shot(page,"success-"+handoff)
            close()
            page.reload(wait_until="networkidle")
            expect(rows.filter(has_text=title).first).to_contain_text("已核销")
            print("PASS",title,"one bucket, state persisted after reload",flush=True)
        def paper_preview(ticket,batch,used):
            go("paper-vouchers")
            row=rows.filter(has_text=ticket).first
            expect(row).to_contain_text("已核销" if used else "未使用")
            click(row,"查看")
            expect(drawer.locator(".row-detail")).to_contain_text(batch)
            with page.expect_popup() as opened:
                click(drawer,"查看正反面与打印")
            popup=opened.value
            popup.on("pageerror",lambda e:probe.issues.append(("paper",str(e)[:120])))
            try:
                expect(popup.locator(".ticket-head").first).to_contain_text("客户联")
                expect(popup.locator(".stub").first).to_contain_text("核销联")
                expect(popup.locator(".reverse")).to_contain_text(ticket)
                canvases=popup.locator("canvas.qr")
                if used:
                    expect(canvases).to_have_count(0)
                    expect(popup.locator(".reverse")).to_contain_text("已核销")
                    probe.shot(popup,"after-use")
                else:
                    expect(popup.get_by_role("button",name="打印正反双面")).to_be_enabled()
                    expect(canvases).to_have_count(2)
                    a,b=[decode(element) for element in canvases.all()]
                    assert a==b and re.fullmatch(r"t=P-[A-Z0-9-]+",a)
                    expect(drawer.locator(".row-detail")).to_contain_text(a[2:])
                    probe.shot(popup,"before-use-"+ticket)
                    return a
            finally:
                popup.close()
                close()
        def card(new_code=True):
            go("electronic-cards")
            click(rows.filter(has_text="water-electronic-cards-1").first,"查看")
            balance=drawer.locator(".el-descriptions__label").filter(has_text="可用桶数").locator("xpath=following-sibling::td[1]")
            remaining=int(balance.inner_text().replace(",","").strip())
            if new_code:
                click(drawer,"刷新十分钟核销码")
                expect(drawer.locator(".row-detail")).to_contain_text(re.compile(r"E-[A-Z0-9-]{3,64}"))
                code=re.search(r"E-[A-Z0-9-]{3,64}",drawer.locator(".row-detail").inner_text())[0]
            else:
                expect(drawer.locator(".row-detail")).not_to_contain_text(re.compile(r"E-[A-Z0-9-]{3,64}"))
                code=None
            close()
            return remaining,code
        try:
            page.goto(PUBLIC+"/mall/",wait_until="networkidle")
            batch=issue_two(page,PUBLIC,probe.shot)
            tickets=re.findall(r"TY\d{8,}",rows.filter(has_text=batch).first.inner_text())
            if len(tickets)!=2:
                click(rows.filter(has_text=batch).first,"查看")
                tickets=re.findall(r"TY\d{8,}",drawer.locator(".row-detail").inner_text())
                close()
            assert len(set(tickets))==len(tickets)==2,tickets
            codes=[paper_preview(n,batch,False) for n in tickets]
            assert len(set(codes))==2
            print("PASS two different printed tickets, both QR images on each ticket match",flush=True)
            reject("异店查验",codes[0],2,"仅可在发放绑定的门店核销","different-store")
            redeem("首张纸票",codes[0],"LY-P-001")
            reject("相同纸票复查",codes[0],1,"该纸票已核销，不可重复使用","repeat-paper")
            paper_preview(tickets[0],batch,True)
            go("paper-vouchers")
            expect(rows.filter(has_text=tickets[1]).first).to_contain_text("未使用")
            balance,old=card()
            current,fresh=card()
            assert fresh!=old and current==balance
            reject("已刷新电子码",old,1,"未找到对应票券","stale-electronic")
            redeem("新电子水卡",fresh,"LY-E-001")
            reject("重复电子码",fresh,1,"未找到对应票券","repeat-electronic")
            remaining,_=card(False)
            assert remaining==balance-1
            go("ticket-logs")
            with page.expect_download() as dl:
                page.get_by_role("button",name=re.compile("^导出")).first.click()
            output=Path(temp)/"sample.csv"
            dl.value.save_as(output)
            with output.open(encoding="utf-8-sig",newline="") as f:
                history=list(csv.reader(f))
            for ref in ("LY-P-001","LY-E-001"):
                assert sum(ref in " ".join(line) for line in history)==1,ref
            probe.shot(page,"ledger")
            print("PASS two distinct handoffs appear once each in exported CSV",flush=True)
        finally:
            br.close()
    return dict(network=probe.finish(), issued=2, scanned_codes=4, distinct_tickets=2, paper_redeemed=1,
                electronic_before=balance,electronic_after=remaining, sibling_still_unused=True,
                rejected=["非发行门店","重复纸票","刷新前的电子码","已使用电子码"], used_qr_removed=True,
                csv_rows=len(history)-1,distinct_handoffs=2)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path)
    args=cli.parse_args()
    result=check(args.screens)
    args.record.parent.mkdir(parents=True,exist_ok=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
