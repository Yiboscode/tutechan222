"""Use only the published client-side identity selector and read-only IP routes."""
import argparse
import json
from pathlib import Path
import re
from playwright.sync_api import sync_playwright, expect
from ip_harness import BrowserProbe, PUBLIC

ROOT="/pages/liyun-work/"
ROLE_GROUPS={"配送与站点":8,"员工与审批":5,"专业复核":5,"经营与管理":3}
APPROVERS="部门主管 人事主管 财务复核员 城市负责人 采购负责人 法务专员 风控负责人 预算负责人".split()
EXPECT={
    "配送员":("骑手工作台","配送 核销 路线"),
    "员工":("移动办公","进度 申请 补件"),
    "业务查阅员":("业务查阅","概览"),
    "配送调度":("配送工作台","任务 申请 进度"),
    "仓管员":("配送工作台","任务 申请 进度"),
    "门店":("门店工作台","订单 核销"),
    "渠道人员":("渠道工作台","渠道 申请 进度"),
    "商家":("商家工作台","经营"),
    "平台管理员":("平台管理","管理"),
    **{k:("审批工作台","审批 申请 进度") for k in APPROVERS}
}
PATHS={
    "配送":ROOT+"delivery","核销":ROOT+"counter","路线":ROOT+"route",
    "进度":ROOT+"approval","审批":ROOT+"approval","申请":ROOT+"apply","补件":ROOT+"approval",
    "任务":ROOT+"delivery","概览":ROOT+"board","我的":ROOT+"mine",
    "订单":"/pages/liyun-water/workbench","管理":"/pages/liyun-water/workbench",
    "渠道":"/pages/liyun-account/extra/channel","经营":"/pages/liyun-water/business"
}


def check(screens=None):
    probe=BrowserProbe(PUBLIC,screens)
    results=[]
    followed=set()
    with sync_playwright() as driver:
        br=driver.chromium.launch(headless=True)
        try:
            page=probe.new_page(br,390,844,phone=True)
            expect.set_options(timeout=13000)
            def hub():
                page.goto(PUBLIC+ROOT+"index",wait_until="domcontentloaded")
                expect(page.locator(".crew-switch")).to_be_visible()
                expect(page.locator(".desk-login")).to_have_count(0)
                expect(page.locator(".banner-cap")).to_contain_text("模拟数据")
            def check_identity(name,role):
                expect(page.locator(".crew-heading .strong")).to_have_text(name)
                expect(page.locator(".crew-heading .crew-dept")).to_contain_text(role)
                expect(page.locator(".banner-title")).to_have_text(EXPECT[role][0])
            for group,size in ROLE_GROUPS.items():
                for i in range(size):
                    hub()
                    page.locator(".crew-switch").click()
                    expect(page.locator(".role-filter")).to_have_text(list(ROLE_GROUPS))
                    page.locator(".role-filter").filter(has_text=group).click()
                    choices=page.locator(".role-item")
                    expect(choices).to_have_count(size)
                    if i==0:
                        probe.shot(page,"picker-"+str(len(results)))
                    selected=choices.nth(i)
                    role=selected.locator(".role-title").inner_text().strip()
                    name=selected.locator(".muted").inner_text().strip()
                    assert role in EXPECT and name not in {x["name"] for x in results}
                    selected.click()
                    expect(page.locator(".role-overlay")).to_have_count(0)
                    check_identity(name,role)
                    dock=page.locator(".crew-dock .crew-link")
                    expected=["工作台",*EXPECT[role][1].split(),"我的"]
                    expect(dock).to_have_count(len(expected))
                    actual=dock.evaluate_all("a=>a.map(x=>x.getAttribute('aria-label'))")
                    assert actual==expected,(actual,expected)
                    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                    for button in dock.all():
                        expect(button).to_be_in_viewport(ratio=.94)
                    actions=page.locator(".desk-grid .action-row").all_inner_texts()
                    assert actions and not probe.issues
                    probe.shot(page,"job-"+str(len(results)+1).zfill(2))
                    # Follow each actor's primary destination and every distinct additional shortcut.
                    opened=[]
                    for link in [expected[1],*(k for k in expected[2:] if k not in followed)]:
                        if opened:
                            hub()
                            check_identity(name,role)
                        page.locator('.crew-link[aria-label="'+link+'"]').click()
                        page.wait_for_url(re.compile("^"+re.escape(PUBLIC+PATHS[link])+r"(\?|$)"))
                        expect(page.locator("uni-page-body:visible").last).to_be_visible()
                        page.wait_for_function("""() => [...document.querySelectorAll('uni-page-body')].some(
                            n=>n.offsetWidth && n.innerText.trim().length>=6 && !n.innerText.includes('正在核对岗位'))""")
                        body=page.locator("uni-page-body:visible").last.inner_text()
                        assert not any(msg in body for msg in ["页面打开失败","当前账号未开通","登录同站业务后台","加载失败","演示"])
                        assert not probe.issues,probe.issues[:3]
                        followed.add(link)
                        opened.append(link)
                    results.append(dict(group=group,role=role,name=name,hero=EXPECT[role][0],navigation=actual,opened=opened))
                    print("PASS",len(results),role,opened,flush=True)
            assert set(PATHS)==followed and set(x["role"] for x in results)==set(EXPECT)
        finally:
            br.close()
    return dict(network=probe.finish(), groups=ROLE_GROUPS, actors=len(results), distinct_roles=len(EXPECT),
                approval_desks=sum(x["role"] in APPROVERS for x in results),
                shortcut_clicks=sum(len(x["opened"]) for x in results), destinations=PATHS, results=results)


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
