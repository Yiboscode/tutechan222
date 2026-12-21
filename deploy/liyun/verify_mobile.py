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
MERCHANT_APPLY = "/pages/liyun-work/merchant-apply"
MEMBER_REQUIRED = "请先连接业务后台并登录会员账号"


# uni-image inserts a hidden img for decoding and paints a background on its own child.
# Waiting for the page title, or checking img.is_visible(), misses both the initial empty
# uni-image and a failed decode. Inspect the wrapper that is actually in the viewport.
IMAGE_STATE = """() => {
  const root = [...document.querySelectorAll('uni-page-body')].filter(v=>v.offsetWidth).at(-1);
  if (!root) return {visible:0, pending:['page']};
  const nodes = [...root.querySelectorAll('uni-image, img')].filter(el=>{
    if (el.tagName==='IMG' && el.closest('uni-image')) return false;
    const r=el.getBoundingClientRect(), style=getComputedStyle(el);
    return r.width>1 && r.height>1 && r.bottom>0 && r.top<innerHeight && r.left<innerWidth &&
           r.right>0 && style.display!=='none' && style.visibility!=='hidden';
  });
  const pending = [];
  for (const el of nodes) {
    const uni=el.tagName==='UNI-IMAGE';
    const img=uni ? el.querySelector('img') : el;
    const paint=uni && el.querySelector('div');
    if (!img?.complete || !img.naturalWidth || !img.naturalHeight ||
        (uni && (!paint || getComputedStyle(paint).backgroundImage==='none')))
      pending.push(el.className || el.tagName);
  }
  return {visible:nodes.length, pending};
}"""


def ready_images(page, minimum=0):
    try:
        page.wait_for_function("min => {const x=("+IMAGE_STATE+")(); return x.visible>=min && x.pending.length===0;}",
                               arg=minimum,timeout=24000)
        page.evaluate("""async () => {
          await document.fonts.ready;
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        }""")
    except Exception as error:
        raise AssertionError((urlsplit(page.url).path, page.evaluate(IMAGE_STATE))) from error
    result=page.evaluate(IMAGE_STATE)
    assert result["visible"]>=minimum and not result["pending"], (urlsplit(page.url).path,result)
    return result["visible"]


# Use CSS pixel coordinates on the screenshot from the same browser page. CSS
# backgrounds can still be loading after the hidden uni-image decoder has fired.
PAINT_BOXES = """() => {
  const root = [...document.querySelectorAll('uni-page-body')].filter(v=>v.offsetWidth).at(-1);
  if (!root) throw Error('Page missing');
  const boxes = [];
  for (const el of root.querySelectorAll('uni-image, img')) {
    if (el.tagName==='IMG' && el.closest('uni-image')) continue;
    const r=el.getBoundingClientRect();
    const box = [Math.ceil(Math.max(0,r.left)),Math.ceil(Math.max(0,r.top)),
                 Math.floor(Math.min(innerWidth,r.right)),Math.floor(Math.min(innerHeight,r.bottom))];
    const [left,top,right,bottom]=box;
    if (right-left < 40 || bottom-top < 40 || (right-left)*(bottom-top) < r.width*r.height*.55) continue;
    const targets = document.elementsFromPoint((left+right)/2,(top+bottom)/2);
    if (!targets.some(node=>node===el||el.contains(node))) continue;
    boxes.push({name:el.className||el.tagName, box});
  }
  return {boxes, width:innerWidth, scroll:document.documentElement.scrollWidth};
}"""


def check_paint(png, boxes):
    from io import BytesIO
    from PIL import Image
    with Image.open(BytesIO(png)) as image:
        pixels=image.load()
        for item in boxes:
            x,y,right,bottom=item["box"]
            assert 0 <= x < right <= image.width and 0 <= y < bottom <= image.height, item
            dx,dy=(right-x)//10,(bottom-y)//10
            colors=set()
            for row in range(y+dy,bottom-dy,max(1,dy//5)):
                for col in range(x+dx,right-dx,max(1,dx//5)):
                    colors.add(pixels[col,row])
                    if len(colors)>1:
                        break
                if len(colors)>1:
                    break
            assert len(colors)>1, ("Flat image area",item)
    return len(boxes)


def rendered_view(page, path, probe):
    # The image element and the layer painted by CSS may generate separate GETs.
    page.wait_for_load_state("networkidle",timeout=24000)
    count = ready_images(page)
    layout=page.evaluate(PAINT_BOXES)
    assert layout["scroll"] <= layout["width"]+2, (path,layout)
    png=page.screenshot(scale="css",animations="disabled")
    if probe.shots:
        name="phone-"+path.replace('/pages/','').replace('/','-')
        (probe.shots/(name+".png")).write_bytes(png)
    try:
        checked=check_paint(png,layout["boxes"])
    except AssertionError as error:
        raise AssertionError((path, str(error))) from error
    return dict(visible=count, measured=checked, overflow=layout["scroll"]-layout["width"])


def definitions():
    config=json.loads((ROOT/"liyun-miniapp/pages.json").read_text("utf-8-sig"))
    data={}
    for group in [{"root":"", "pages":config["pages"]},*config["subPackages"]]:
        for item in group["pages"]:
            path="/"+(group["root"]+"/"+item["path"]).lstrip("/")
            assert path not in data, ("Duplicate route", path)
            data[path]=item["style"]["navigationBarTitleText"]
    assert MERCHANT_APPLY in data
    return data


def check_preview_text(path, text):
    if path == MERCHANT_APPLY:
        assert MEMBER_REQUIRED in text and "重新加载" in text and "岗位工作台" in text, path
        assert not any(word in text for word in ("我的入驻申请", "新建申请", "提交入驻", "提交补件")), path
        text = text.replace(MEMBER_REQUIRED, "")
    assert not any(word in text for word in ("当前账号未开通此岗位", "请先连接业务后台", "请从岗位工作台打开",
                                             "正在读取岗位信息", "请先登录岗位账号")), path
    assert not any(word in text for word in ("登录同站业务后台", "演示", "没有找到该订单", "暂无待结算商品",
                                             "加载失败", "页面打开失败")), path


def check(release, *, public=False, screens=None, channel="alipay", width=390):
    height = {320:640, 375:667, 390:844, 430:932}[width]
    proof = {}
    pages=definitions()
    seen={}
    media={}
    access_states={}
    visible_images={}
    work="/pages/liyun-work/"
    # Exercise each role in the published mock workspace. No live credentials or writes.
    staff={
        "route":("配送与站点","配送员","送达清单"),
        "mine":("配送与站点","配送员","当前岗位"),
        "board":("专业复核","业务查阅员","按申请发起月份统计"),
        "delivery":("配送与站点","配送员","立即接单"),
        "approval":("员工与审批","部门主管","年假申请"),
        "apply":("员工与审批","员工","申请内容"),
        "counter":("配送与站点","配送员","查询水票"),
        "manage":("经营与管理","平台管理员","查找员工"),
        "customer":("员工与审批","员工","门店可送"),
        "orders":("配送与站点","门店","交接社区配送")
    }
    suffix = {"orders":"?kind=store", "customer":"?tab=water"}
    with client_target(release,public) as (site, known):
        probe=BrowserProbe(site,screens)
        issues=probe.issues
        with sync_playwright() as driver:
            browser=driver.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", None if public else "chrome"),headless=True)
            try:
                page=probe.new_page(browser,width,height,phone=True)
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
                        access_states[path]=dict(role=role,view="functional",marker=label)
                    elif path == MERCHANT_APPLY:
                        expect(body.get_by_text(MEMBER_REQUIRED, exact=True)).to_be_visible()
                        expect(body.locator("input, textarea")).to_have_count(0)
                        access_states[path]=dict(role="会员",view="gated",marker=MEMBER_REQUIRED)
                    check_preview_text(path, body.inner_text())
                    assert not issues, issues[:4]
                    minimum = 3 if path in ("/pages/liyun-shop/home","/pages/liyun-shop/flow/specialties") else 0
                    visible_images[path] = ready_images(page,minimum)
                    if public:
                        assert page.evaluate("window.isSecureContext") == site.startswith("https://")
                        assert page.locator('meta[name="liyun-sample"][content="true"]').count()==1
                        assert page.evaluate("window.__LIYUN_OFFLINE_PREVIEW__===true")
                    seen[path]=pages[path]
                    proof[path]=rendered_view(page,path,probe)
                    assert proof[path]["visible"]>=minimum and not issues,(path,issues[:3])
                    print("PASS",len(seen),pages[path],flush=True)

                def goto(path):
                    page.goto(site+path,wait_until="domcontentloaded")
                    if not path.endswith("/source"):
                        record(urlsplit(path).path)
                        return
                    # A browser without an H.264 decoder replaces the video with a
                    # uni-image after the media error. Wait for the actual branch
                    # before measuring visible images or taking the route screenshot.
                    supports=page.evaluate("""() => document.createElement('video').canPlayType('video/mp4; codecs="avc1.42E01E"')""")
                    if supports:
                        page.wait_for_function("""() => {
                          const video=document.querySelector('video')
                          return video && video.readyState >= 1 && video.duration > 0 && !video.error
                        }""")
                        media["duration"]=page.locator("video").first.evaluate("v=>v.duration")
                        assert media["duration"] > .3
                    else:
                        expect(page.locator(".source-video-note")).to_contain_text("暂时无法播放")
                        expect(page.locator("uni-image.source-media")).to_be_visible()
                        expect(page.locator(".source-story-landscape")).to_be_visible()
                    record(urlsplit(path).path)
                    if supports:
                        page.locator("video").first.evaluate("async v=>{v.muted=true;await v.play()}")
                        page.wait_for_function("() => document.querySelector('video')?.currentTime > 0.3")
                        page.locator("video").first.evaluate("v=>v.pause()")
                        media["video"]="played"
                    else:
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
                        goto(path + (suffix.get(slug, "") if path.startswith(work) else ""))
                assert {p for p, row in access_states.items() if row["view"]=="functional"} == {work+k for k in staff}
                gated = {p for p, row in access_states.items() if row["view"]=="gated"}
                assert gated == {MERCHANT_APPLY}
                assert set(seen)==set(pages) and not issues, issues[:3]
            finally:
                browser.close()
    return dict(sha256=sha256(release.read_bytes()).hexdigest(), pages=seen, errors=len(issues),
                simulation=mode, media=media, visible_images=visible_images, viewport=[width,height],
                painted=proof, work_access=access_states, functional=len(seen)-len(gated), gated=len(gated),
                sample_purchase="Order waiting for fulfillment after page reload", network=probe.finish())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser=argparse.ArgumentParser()
    parser.add_argument("release",type=Path)
    parser.add_argument("--record",type=Path,required=True)
    parser.add_argument("--public-ip",action="store_true")
    parser.add_argument("--screens",type=Path)
    parser.add_argument("--channel",choices=["wechat","alipay"],default="alipay")
    parser.add_argument("--width",type=int,choices=(320,375,390,430),default=390)
    args=parser.parse_args()
    data=check(args.release,public=args.public_ip,screens=args.screens,channel=args.channel,width=args.width)
    args.record.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
