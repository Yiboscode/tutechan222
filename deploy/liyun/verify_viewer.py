"""Public HTTPS smoke tests for the customer links, mock-only gallery and mandatory homepage link."""
import argparse
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from ip_harness import BrowserProbe, PUBLIC

MENU = Path(__file__).resolve().parents[2]/'tools/ui1216/menu.json'


def record_link(page, selector):
    a = page.locator(selector)
    expect(a).to_have_text("湘ICP备2026063227号-1",timeout=15000)
    expect(a).to_have_attribute("href","https://beian.miit.gov.cn/")
    a.evaluate("(link) => link.scrollIntoView({block:'center',behavior:'instant'})")
    expect(a).to_be_visible()
    a.click(trial=True)
    return a.bounding_box()


def fits(page):
    return page.evaluate("document.documentElement.scrollWidth<=innerWidth+2")


def verify(browser,probe):
    result={}
    for width,height in [(360,740),(430,900),(1366,768)]:
        p=probe.new_page(browser,width,height,phone=width<700)
        p.goto(PUBLIC+"/",wait_until="domcontentloaded")
        selector = ".ly-desk .ly-record a" if width>700 else ".reference-home .ly-record a"
        try:
            result["record_"+str(width)]=record_link(p,selector)
            assert fits(p)
            p.wait_for_load_state("networkidle",timeout=30000)
            if width < 700:
                visible=p.locator(".reference-home uni-image").evaluate_all("""nodes=>nodes.filter(el=>{
                    const b=el.getBoundingClientRect()
                    return b.width>90 && b.bottom>0 && b.top<innerHeight
                }).map(el=>({loaded:!!el.querySelector("img")?.naturalWidth || getComputedStyle(el.firstElementChild).backgroundImage!=='none'}))""")
                print("Visible home assets",width,visible)
                assert all(x['loaded'] for x in visible)
        finally:
            probe.shot(p,"record-"+str(width))
            p.close()
        print("PASS clickable ICP homepage",width,flush=True)
    for width,height in [(375,812),(1366,768)]:
        p=probe.new_page(browser,width,height,phone=width<700)
        p.goto(PUBLIC+"/view/",wait_until="domcontentloaded")
        expect(p.locator(".card")).to_have_count(20)
        expect(p.locator("header p")).to_contain_text("37 个页面")
        total=int(re.search(r"(\d+) 张截图",p.locator("header p").inner_text())[1])
        assert total>1000 and fits(p)
        p.locator(".card").first.click()
        expect(p.locator("#light")).to_be_visible()
        p.wait_for_function("document.querySelector('#shot').naturalWidth>=360")
        p.locator("#zoom").click()
        expect(p.locator("#canvas")).to_have_class(re.compile("big"))
        p.locator("#forward").click()
        expect(p.locator("#tag")).to_contain_text("0002")
        p.keyboard.press("ArrowLeft")
        expect(p.locator("#tag")).to_contain_text("0001")
        p.locator("#close").click()
        p.locator("#kind").select_option(label="弹窗")
        p.locator("#q").fill("核销")
        expect(p.locator(".card").first).to_be_visible()
        assert all("弹窗" in s for s in p.locator(".card").all_inner_texts())
        p.locator("#q").fill("zzzznosuchfeature")
        expect(p.locator("#none")).to_be_visible()
        p.locator("#reset").click()
        p.locator("#next").click()
        expect(p.locator("#count")).to_contain_text("21 – 40")
        p.goto(PUBLIC+"/view/#"+str(total),wait_until="domcontentloaded")
        p.reload(wait_until="domcontentloaded")
        expect(p.locator("#tag")).to_contain_text(str(total))
        p.wait_for_function("document.querySelector('#shot').naturalWidth>=360")
        expect(p.locator("#forward")).to_be_disabled()
        probe.shot(p,"gallery-"+str(width))
        p.locator("#close").click()
        expect(p.locator("#count")).to_contain_text(str(total))
        p.close()
        result["gallery_"+str(width)]=total
        print("PASS gallery",width,total,"modal, navigation, filters, deep link and zoom",flush=True)

    p=probe.new_page(browser,1450,970)
    p.goto(PUBLIC+"/ui/",wait_until="domcontentloaded")
    record_link(p,".icp")
    items=json.loads(MENU.read_text(encoding="utf8"))
    expect(p.locator("nav a")).to_have_count(len(items))
    expect(p.locator("footer img")).to_have_attribute("src","phone.png")
    p.wait_for_function("document.querySelector('footer img')?.complete && document.querySelector('footer img').naturalWidth>80")
    assert p.locator("footer img").evaluate("img=>img.complete && img.naturalWidth>80")
    targets=[]
    for index,(label,dest) in enumerate(items):
        href="#/pages/liyun-"+dest
        link=p.locator("nav a").nth(index)
        expect(link).to_have_text(label)
        expect(link).to_have_attribute("href",href)
        link.click()
        expect(link).to_have_class("on")
        frame=p.frame_locator("iframe")
        expect(p.locator("iframe")).to_have_attribute("src",re.compile(re.escape(href)+r"$"))
        child=p.locator("iframe").element_handle().content_frame()
        # The app may replace the requested deep link with a role-dependent landing page.
        src=p.locator("iframe").get_attribute("src").split("#")[0].lstrip(".")
        child.wait_for_url(lambda u:src in u,wait_until="domcontentloaded",timeout=30000)
        expect(frame.locator("#readyHint")).to_have_count(0,timeout=21000)
        body=frame.locator("uni-page-body").last
        expect(body).to_be_visible(timeout=10000)
        expect(body).to_contain_text(re.compile("[\u4e00-\u9fff]"))
        assert "暂时无法加载" not in body.inner_text() and fits(p)
        targets.append(label)
        print("PASS hash",index+1,label,flush=True)
        probe.shot(p,"ui-%02d"%(index+1))
    p.close()
    result["menu"]=targets
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--record",type=Path,required=True)
    parser.add_argument("--screens",type=Path,required=True)
    args=parser.parse_args()
    assert PUBLIC.startswith("https://") and __debug__
    test=BrowserProbe(PUBLIC,args.screens)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        try: result=verify(browser,test)
        finally: browser.close()
    result.update(test.finish())
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print("PASS",len(result["menu"]),"menu entries and all viewer checks")
