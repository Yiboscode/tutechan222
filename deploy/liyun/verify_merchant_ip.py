"""Check merchant application, resubmission, quality and a mock statement on the IP site."""
import argparse
import json
from pathlib import Path
import re
from playwright.sync_api import expect,sync_playwright
from check_merchant_timing import target
from ip_harness import BrowserProbe,PUBLIC


def check(screens,origin=PUBLIC):
    probe=BrowserProbe(origin,screens)
    water=origin+"/pages/liyun-water/"
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        p=probe.new_page(browser,390,844,phone=True,timezone_id="Asia/Shanghai")
        expect.set_options(timeout=8500)
        note=p.locator(".water-notice").first
        def click(label,parent=p):
            parent.get_by_text(label,exact=True).filter(visible=True).first.click()
        def confirm(label):
            modal=p.locator("uni-modal:visible")
            expect(modal).to_contain_text(label)
            modal.locator(".uni-modal__btn_primary").click()
        def visit(tab):
            p.goto(water+"workbench?tab="+tab,wait_until="networkidle")
            if tab=="issue":
                click("商户入驻")
                expect(p.get_by_text("平台入驻审核",exact=True)).to_be_visible()
            else:
                expect(p.get_by_text("我的入驻进度",exact=True)).to_be_visible()
        def submit(name):
            fields=p.locator(".water-panel").filter(has_text="商户入驻申请").locator(".water-input input")
            expect(fields).to_have_count(4)
            for j,value in enumerate([name,"模拟商户","13800000000","LYMOCK20261215"]):
                field=fields.nth(j)
                field.fill("")
                field.press_sequentially(value,delay=28)
                field.blur()
                expect(field).to_have_value(value)
            click("提交模拟申请")
        def application(name):
            return p.locator(".work-item").filter(has=p.get_by_text(name,exact=True))
        def shot(target,name):
            target.scroll_into_view_if_needed()
            probe.shot(p,name)
        first="云山模拟门店"
        retry="云山模拟门店补交"
        try:
            visit("merchant")
            click("提交模拟申请")
            expect(note).to_contain_text("请填写商户名称及联系人")
            submit(first)
            expect(application(first)).to_contain_text("待审核")
            expect(note).to_contain_text("入驻申请已提交")
            # Re-open the role's progress view before attempting a duplicate submission.
            visit("merchant")
            expect(application(first)).to_contain_text("待审核")
            submit(first)
            expect(note).to_contain_text("已有处理中")
            visit("issue")
            click("驳回申请",application(first))
            p.locator(".water-sheet textarea").fill("补充模拟登记材料")
            click("保存记录")
            visit("merchant")
            expect(application(first)).to_contain_text("已驳回")
            expect(application(first)).to_contain_text("补充模拟登记材料")
            submit(retry)
            expect(application(retry)).to_contain_text("待审核")
            visit("issue")
            click("通过申请",application(retry))
            confirm("通过入驻")
            expect(note).to_contain_text("申请已通过")
            visit("merchant")
            expect(application(retry)).to_contain_text("已通过")
            expect(application(first)).to_contain_text("已驳回")
            shot(application(retry),"onboard")
            print("PASS blank and repeated submission, rejection with reason, resubmission, approval and re-check",flush=True)
            p.goto(water+"business",wait_until="networkidle")
            click("填入示例资料")
            click("保存商家档案")
            expect(note).to_contain_text("商家档案已保存")
            p.locator("uni-button:visible").filter(has_text=re.compile("填入.+示例$")).first.click()
            click("提交合同审核")
            expect(note).to_contain_text("商品合同已提交")
            click("模拟审核通过")
            confirm("模拟平台审核")
            expect(note).to_contain_text("模拟审核已保存")
            contract=p.locator(".business-record").filter(has_text="张家界莓茶").first
            expect(contract).to_be_visible()
            shot(contract,"contract")
            click("证照品控")
            click("登记抽检")
            p.locator(".water-field").filter(has_text="生产批次").locator("input").first.fill("LY-LOT-1215")
            p.locator(".water-field").filter(has_text="检验凭证").locator("input").first.fill("LY-QC-1215")
            click("提交批次抽检")
            expect(note).to_contain_text("批次已登记")
            click("标记合格")
            confirm("模拟平台审核")
            expect(note).to_contain_text("模拟审核已保存")
            lot=p.locator(".business-record").filter(has_text="LY-LOT-1215").first
            expect(lot).to_contain_text("合格")
            shot(lot,"quality")
            print("PASS sample merchant profile, product contract, lot inspection and approval",flush=True)
            click("结算对账")
            click("生成模拟账单")
            click("填入示例订单")
            click("生成分账单")
            expect(note).to_contain_text("账单已记录")
            record=p.locator(".business-record").filter(has_text="张家界莓茶").first
            expected=record.locator(".bill-total").inner_text()
            amount=re.search(r"[\d,]+(?:\.\d+)?",expected)[0]
            assert float(amount.replace(",",""))>0
            click("模拟记账",record)
            confirm("登记模拟记账")
            expect(note).to_contain_text("模拟记账已保存")
            click("标记已核对",record)
            expect(note).to_contain_text("对账已标记为核对")
            p.reload(wait_until="networkidle")
            click("结算对账")
            expect(record.locator(".water-row").filter(has_text="已模拟记账").filter(has_text=amount)).to_have_count(1)
            expect(record.get_by_text("标记已核对",exact=True)).to_have_count(0)
            expect(record.get_by_text("模拟记账",exact=True)).to_have_count(0)
            shot(record,"statement")
            click("保证金")
            expect(p.get_by_text("保证金台账",exact=True)).to_be_visible()
            print("PASS simulated bill, posted amount, reconciliation retained after reload and deposit ledger",flush=True)
        finally:
            browser.close()
    return dict(network=probe.finish(),empty_refused=True,duplicate_refused=True,application=["待审核","驳回及说明","补交","审核通过","刷新回查"],
                merchant_profile=True,contract=True,quality=True,statement=True,simulated_amount=amount,reconciled=True,deposit_ledger=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path)
    cli.add_argument("--local-h5",type=Path)
    args=cli.parse_args()
    with target(args.local_h5) as origin:
        report=check(args.screens,origin)
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
