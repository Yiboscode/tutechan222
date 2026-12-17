"""Login through the real H5 form for each local role and check its desk against the published job guide."""

import os

from accounts import ACCOUNT_GUIDE
from application import ROOT, application
from business import APPS
from mobile import ASSETS, bar, nav, signed_in, visible
from playwright.sync_api import expect, sync_playwright
from preview import populate, specialist_examples

INBOX = {
    "city_lead": "家庭事务",
    "manager": "家庭事务",
    "finance": "澧水花园水站物料报销",
    "hr_staff": "轮休交接与年假",
    "buyer": "莓茶礼盒采购",
    "legal": "水站合作协议用章",
    "risk": "城市经销合作协议",
    "budget": "仓储货架采购超预算",
}
OFFICE = ["移动审批", "发起申请"]
NAV_OFFICE = ["审批", "申请", "进度"]
# Explicit expectations are independent of the Vue menu generator.
DESKS = {
    "demo_rider": ("骑手工作台", ["配送", "核销", "路线"], ["骑手配送", "水票核销", "配送路线"]),
    "rider2": ("骑手工作台", ["配送", "核销", "路线"], ["骑手配送", "水票核销", "配送路线"]),
    "dispatcher": ("配送工作台", ["任务", "申请", "进度"], ["调度仓储", *OFFICE]),
    "warehouse": ("配送工作台", ["任务", "申请", "进度"], ["调度仓储", *OFFICE]),
    "employee": ("移动办公", ["进度", "申请", "补件"], OFFICE),
    "observer": ("业务查阅", ["概览"], ["部门概览"]),
    "demo_store": ("门店工作台", ["订单", "核销"], ["水票核销", "门店履约"]),
    "demo_merchant": ("商家工作台", ["经营"], ["商家经营"]),
    "demo_referrer": ("渠道工作台", ["商城", "渠道"], ["城市与渠道"]),
    "demo_admin": ("平台管理", ["管理"], ["岗位与预算"]),
    "demo_user": ("会员服务", ["商城"], []),
    **{a: ("审批工作台", NAV_OFFICE, OFFICE + (["部门概览"] if a == "city_lead" else [])) for a in INBOX},
}


def check_summary(page, actor, api):
    root = page.locator(".duty-panel")
    if actor in ("demo_store", "demo_merchant"):
        # The merchant sees both its tea and water orders. The store hands off community water only.
        kind = actor.removeprefix("demo_")
        paid = api.call("/" + kind + "/orders?status=paid&fulfillment_only=true&page_size=30&page=1", actor)
        assert len(paid["items"]) == paid["total"] == (1 if kind == "store" else 2)
        assert all(row["kind"] != "ticket" for row in paid["items"])
        expect(root.locator(".order-count .duty-value")).to_have_text([str(paid["total"]), "1"])
        expect(root.locator(".stock-card .duty-title")).to_contain_text(paid["items"][0]["items"][0]["name"])
        expect(root).not_to_contain_text("林女士")
    elif actor in ("employee", "warehouse", "dispatcher"):
        expect(root.locator(".common-forms .metric")).to_have_count(3)
        if actor == "employee":
            expect(root.locator(".own-item")).to_have_count(2)
    elif actor == "demo_user":
        expect(root.locator(".scene-link")).to_have_count(2)
        for image in root.locator(".scene-link img").all():
            image.evaluate("async e=>await e.decode()")
    elif actor == "demo_admin":
        expect(root).to_contain_text("开通配送骑手")
    elif actor == "demo_referrer":
        expect(root).to_contain_text("有效招募")
    elif actor in ("observer", "city_lead"):
        expect(root.locator(".duty-value").first).to_have_text("7")
    else:
        expect(root).to_have_count(0)
    expect(page.locator(".duty-error")).to_have_count(0)
    if root.count():
        # A whole scoped page can look correct while a child has lost shared styles.
        assert root.evaluate("""el=> {
          const cards=[...el.querySelectorAll('.block')];
          const rows=[...el.querySelectorAll('.spread')];
          return cards.length>0 && cards.every(c=>{
            const css=getComputedStyle(c);
            return css.backgroundColor==='rgb(255, 255, 255)' &&
               parseFloat(css.paddingLeft)>=10 && parseFloat(css.borderTopLeftRadius)>=9 &&
               c.scrollWidth<=c.clientWidth+1
          }) && rows.every(row=>{
            const s=getComputedStyle(row), a=row.firstElementChild.getBoundingClientRect(),
              b=row.lastElementChild.getBoundingClientRect();
            return s.display==='flex' && s.justifyContent==='space-between' && b.left-a.right>=6
          });
        }"""), actor
    assert not any(
        token in page.locator(".crew-home").inner_text() for token in ("NaN", "undefined", "Invalid Date")
    )


def use_shortcut(page, actor):
    desk = page.locator(".duty-panel:visible")
    if actor in ("demo_store", "demo_merchant"):
        index = int(actor == "demo_store")
        desk.locator(".order-count").nth(index).click()
        expect(page.locator(".tab.active:visible")).to_have_text(["待处理", "已发货"][index])
        expect(page.locator(".work .hero .headline:visible")).to_have_text(["2 单", "1 单"][index])
    if actor in ("employee", "dispatcher", "warehouse"):
        index = ["dispatcher", "employee", "warehouse"].index(actor)
        desk.locator(".common-forms .metric").nth(index).click()
        expect(page.locator(".kind.chosen:visible")).to_have_text(["请假", "报销", "外出"][index])
    if actor == "demo_admin":
        desk.get_by_text("开通配送骑手", exact=True).click()
        expect(page.locator(".drawer .tab.active")).to_have_text("配送骑手")
        expect(page.locator(".drawer input").first).to_have_value("")
    if actor == "observer":
        desk.get_by_text("查看分类 ›").click()
        visible(page, "审批进度")
        expect(page.locator(".banner-title:visible")).to_have_text("本月 7 件")
    if actor == "demo_referrer":
        desk.locator(".channel-card").click()
        visible(page, "直属团队")
    if actor == "demo_user":
        desk.locator(".scene-link").last.click()
        expect(page.locator(".market .tab.active")).to_have_text("特产")


def run(browser, api):
    assert set(DESKS) == {row[1] for row in ACCOUNT_GUIDE}
    dest = ROOT / "target/role-desks"
    dest.mkdir(exist_ok=True, parents=True)
    before = api.scalar("SELECT COUNT(*) FROM work_actions")
    for label, actor, _, _ in ACCOUNT_GUIDE:
        title, middle, jobs = DESKS[actor]
        dock = ["工作台", *middle, "我的"]
        print("Checking", label, actor, flush=True)
        with signed_in(browser, api, actor) as p:
            expect(p.locator(".crew-home .banner-title")).to_have_text(title)
            nav(p, dock, "工作台")
            actual = [s.strip() for s in p.locator(".desk-grid .action-row").all_inner_texts()]
            assert actual == jobs, (actor, actual, jobs)
            expect(p.locator(".role-overlay, .directory, .desk-login, input[type=password]")).to_have_count(0)
            expect(p.locator(".recent-row")).to_have_count(int(actor in INBOX))
            if actor in INBOX:
                expect(p.locator(".recent-row")).to_contain_text(INBOX[actor])
                expect(p.locator(".queue .amount")).to_have_text("1")
            if actor == "observer":
                expect(p.locator(".crew-home")).not_to_contain_text("陈悦")
            check_summary(p, actor, api)
            p.evaluate("document.fonts.ready.then(()=>true)")
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth && window.scrollY===0")
            assert p.locator(".crew-art").evaluate("""async e=>{const i=e.querySelector('img');if(!i)return false;
                await i.decode();return i.naturalHeight>0&&e.getBoundingClientRect().width>100}""")
            p.screenshot(path=dest / (actor + ".png"))
            bar(p, "我的")
            visible(p, "当前岗位")
            nav(p, dock, "我的")
            expect(p.locator(".personal")).to_contain_text("退出登录")
            for job in jobs:
                expect(p.locator(".personal")).to_contain_text(job)
            bar(p, "工作台")
            expect(p.locator(".crew-home .banner-title:visible")).to_have_text(title)
            if actor in INBOX:
                p.locator(".recent-row").click()
                visible(p, "审批意见")
                expect(p.locator(".quick-note").first).to_be_visible()
                expect(p.locator(".dock")).to_contain_text("退回补件")
                expect(p.locator(".dock")).to_contain_text("驳回")
                expect(p.locator(".dock")).to_contain_text("同意")
                p.locator(".quick-note").first.click()
                note = p.locator(".quick-note").first.inner_text().strip()
                expect(p.locator("textarea:visible")).to_have_value(note)
                # Recommendations are local only until the user makes and confirms a decision.
                assert api.call(APPS, actor)[0]["title"] == INBOX[actor]
            else:
                use_shortcut(p, actor)
        print("PASS H5 desk", actor, title, flush=True)
    for user in ("employee", "demo_user", "demo_admin", "demo_merchant", "observer"):
        with signed_in(browser, api, user, 320) as page:
            check_summary(page, user, api)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            nav(page, ["工作台", *DESKS[user][1], "我的"], "工作台")
            page.screenshot(path=dest / (user + "-320.png"))
    print("PASS Small screens keep the desk cards aligned for five account types", flush=True)
    assert before == api.scalar("SELECT COUNT(*) FROM work_actions")
    print(
        "PASS All 19 H5 desks have matching navigation and 8 reviewer accounts can open a case without submitting",
        flush=True,
    )


if __name__ == "__main__":
    with application(static_dir=ASSETS) as api, sync_playwright() as pw:
        populate(api)
        specialist_examples(api)
        browser = pw.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            run(browser, api)
        finally:
            browser.close()
