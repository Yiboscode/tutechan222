"""Test one browser-local purchase and the H5 routes. --public-ip reads the published IP."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright
from ip_harness import BrowserProbe, client_target

ROOT=Path(__file__).resolve().parents[2]


def definitions():
    config=json.loads((ROOT/"liyun-miniapp/pages.json").read_text("utf-8-sig"))
    data={}
    for group in [{"root":"", "pages":config["pages"]},*config["subPackages"]]:
        for item in group["pages"]:
            path="/"+(group["root"]+"/"+item["path"]).lstrip("/")
            data[path]=item["style"]["navigationBarTitleText"]
    assert len(data)==37
    return data


def check(release, *, public=False, screens=None, channel="alipay"):
    pages=definitions()
    seen={}
    media={}
    access_states={}
    work="/pages/liyun-work/"
    # Administration, signed-in customer and live store pages have separate public mock equivalents.
    staff={
        "route":("配送与站点","配送员","送达清单"),
        "mine":("配送与站点","配送员","当前岗位"),
        "board":("专业复核","业务查阅员","按申请发起月份统计"),
        "delivery":("配送与站点","配送员","立即接单"),
        "approval":("员工与审批","部门主管","年假申请"),
        "apply":("员工与审批","员工","申请内容"),
        "counter":("配送与站点","配送员","查询水票"),
        "manage":("经营与管理","平台管理员","请先连接业务后台并登录管理员账号"),
        "customer":("员工与审批","员工","当前账号未开通此岗位"),
        "orders":("配送与站点","门店","请从岗位工作台打开对应的模拟业务")
    }
    restricted={"manage":"/pages/liyun-water/workbench?tab=issue",
                "orders":"/pages/liyun-water/workbench?tab=delivery&actor=store-yong",
                "customer":"/pages/liyun-water/community"}
    with client_target(release,public) as (site, known):
        probe=BrowserProbe(site,screens)
        issues=probe.issues
        with sync_playwright() as driver:
            browser=driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", None if public else "chrome"),headless=True)
            try:
                page=probe.new_page(browser,390,844,phone=True)
                expect.set_options(timeout=13000 if public else 5400)

                def record(path):
                    page.wait_for_function("""() => {
                      const page = [...document.querySelectorAll('uni-page-body')].find(x=>x.offsetWidth)
                      return page && (page.innerText.trim().length>1 || page.querySelectorAll('uni-image,video').length>0)
                    }""")
                    assert page.url.startswith(site+"/") and urlsplit(page.url).path==path, (path,urlsplit(page.url).path)
                    job=path.rsplit("/",1)[-1]
                    body=page.locator("uni-page-body:visible").last
                    if path.startswith(work) and job in staff:
                        group,role,label=staff[job]
                        expect(body).to_contain_text(label)
                        if job in restricted:
                            expect(body.get_by_text("岗位工作台",exact=True).first).to_be_visible()
                            access_states[path]=dict(role=role,view="online_only",reason=label,alternative=restricted[job])
                        else:
                            access_states[path]=dict(role=role,view="functional",marker=label)
                    text=body.inner_text()
                    if job not in restricted:
                        assert not any(k in text for k in ["当前账号未开通此岗位","请先连接业务后台","请从岗位工作台打开","正在读取岗位信息","请先登录岗位账号"]),path
                    assert not any(token in text for token in ("登录同站业务后台","演示","没有找到该订单","暂无待结算商品","加载失败","页面打开失败")),path
                    assert not issues, issues[:4]
                    for image in page.locator("uni-page-body:visible img").all()[:3]:
                        if image.is_visible() and image.get_attribute("src"):
                            image.evaluate("(e)=>e.decode().catch(()=>undefined)")
                    if public:
                        assert not page.evaluate("window.isSecureContext")
                    seen[path]=pages[path]
                    probe.shot(page,"phone-"+path.replace('/pages/','').replace('/','-'))
                    print("GUARD" if job in restricted and path.startswith(work) else "PASS",len(seen),pages[path],flush=True)

                def goto(path):
                    page.goto(site+path,wait_until="domcontentloaded")
                    record(urlsplit(path).path)
                    if path.endswith("/source"):
                        supports=page.evaluate("""() => document.createElement('video').canPlayType('video/mp4; codecs="avc1.42E01E"')""")
                        if supports:
                            page.wait_for_function("""() => {
                              const video=document.querySelector('video')
                              return video && video.readyState >= 1 && video.duration > 0 && !video.error
                            }""")
                            media["duration"]=page.locator("video").first.evaluate("v=>v.duration")
                            page.locator("video").first.evaluate("async v=>{v.muted=true;await v.play()}")
                            page.wait_for_function("() => document.querySelector('video').currentTime > 0.3")
                            page.locator("video").first.evaluate("v=>v.pause()")
                            media["video"]="played"
                        else:
                            expect(page.locator(".source-video-note")).to_contain_text("暂时无法播放")
                            expect(page.locator(".source-story-landscape")).to_be_visible()
                            media["video"]="browser_has_no_h264_gallery_displayed"
                        probe.shot(page,"source-"+media["video"])
                        print("Video check",media,flush=True)

                store="/pages/liyun-shop/flow/"
                goto(store+"specialties")
                page.locator(".ly-product-card:visible").first.click()
                expect(page.locator(".product-info:visible")).to_be_visible()
                record(store+"product")
                product_query=urlsplit(page.url).query
                page.locator("uni-button:visible").filter(has_text="立即购买").first.click()
                page.locator(".sku-sheet:visible .ly-chip").first.click()
                page.locator(".sku-sheet:visible uni-button").filter(has_text="立即购买").click()
                page.locator(".auth-sheet:visible .auth-privacy").click()
                expect(page.locator(".auth-privacy-copy:visible")).to_contain_text("模拟支付不会扣款")
                page.locator(".auth-sheet:visible .auth-button").click()
                page.locator(".auth-sheet:visible .auth-consent .ly-check").click()
                expect(page.locator(".auth-consent .ly-checked")).to_be_visible()
                page.locator(".auth-sheet:visible .auth-button").click()
                expect(page.locator(".checkout-address:visible")).to_be_visible()
                record(store+"checkout")
                page.locator(".checkout-address:visible").click()
                page.get_by_text("新增收货地址",exact=True).first.click()
                record("/pages/liyun-account/extra/addresses")
                fields=page.locator(".field input:visible")
                for n,value in enumerate(("林小云","13800000000","湖南省","张家界市","永定区")):
                    fields.nth(n).fill(value)
                page.locator(".field textarea:visible").first.fill("模拟路 12 号")
                page.get_by_text("保存并使用",exact=True).click()
                expect(page.locator(".checkout-address:visible")).to_contain_text("模拟路")
                mode="支付宝支付" if channel=="alipay" else "微信支付"
                page.get_by_text(mode,exact=True).last.click()
                expect(page.locator(".checkout-pay-icon."+channel).locator("xpath=../..").locator(".ly-checked")).to_be_visible()
                page.get_by_text("确认支付",exact=True).last.click()
                expect(page.locator(".order-hero-status:visible")).to_be_visible()
                record(store+"order-detail")
                expect(page.locator(".order-hero-status:visible")).to_contain_text("待发货")
                page.reload(wait_until="networkidle")
                expect(page.locator(".order-hero-status:visible")).to_contain_text("待发货")
                goto(store+"reviews?"+product_query)
                for path in pages:
                    if path not in seen:
                        slug=path.rsplit("/",1)[-1]
                        if path.startswith(work) and slug in staff:
                            group,role,marker=staff[slug]
                            page.goto(site+work+"index",wait_until="domcontentloaded")
                            page.locator(".crew-switch").click()
                            page.locator(".role-filter").filter(has_text=group).click()
                            page.locator(".role-item").filter(has=page.get_by_text(role,exact=True)).first.click()
                            expect(page.locator(".role-overlay")).to_have_count(0)
                            expect(page.locator(".crew-dept")).to_contain_text(role)
                        goto(path+"?kind=store" if path==work+"orders" else path)
                assert len(access_states)==10 and sum(row["view"]=="online_only" for row in access_states.values())==3
                assert set(seen)==set(pages) and not issues, issues[:3]
            finally:
                browser.close()
    return dict(sha256=sha256(release.read_bytes()).hexdigest(), pages=seen, errors=len(issues),
                simulation=mode, media=media, work_access=access_states, functional=len(seen)-len(restricted), gated=len(restricted), sample_purchase="Order waiting for fulfillment after page reload", network=probe.finish())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser=argparse.ArgumentParser()
    parser.add_argument("release",type=Path)
    parser.add_argument("--record",type=Path,required=True)
    parser.add_argument("--public-ip",action="store_true")
    parser.add_argument("--screens",type=Path)
    parser.add_argument("--channel",choices=["wechat","alipay"],default="alipay")
    args=parser.parse_args()
    data=check(args.release,public=args.public_ip,screens=args.screens,channel=args.channel)
    args.record.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
