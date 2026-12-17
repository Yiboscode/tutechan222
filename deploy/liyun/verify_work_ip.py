"""Run the shared rider, signature, map and local approval journeys on the deployed IP."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright,expect
from ip_harness import BrowserProbe, PUBLIC

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"jianyun_server-master/verification"))
import mobile


@contextmanager
def published():
    yield PUBLIC


def check(screens):
    probe=BrowserProbe(PUBLIC,screens)
    used=[]

    @contextmanager
    def phone(browser,origin,width=390,*,height=844,density=1):
        assert origin==PUBLIC
        page=probe.new_page(browser,width,height,phone=True,device_scale_factor=density,timezone_id="Asia/Shanghai")
        used.append((width,height,density))
        try:
            yield page
            assert not probe.issues,probe.issues[:3]
        finally:
            page.context.close()

    with sync_playwright() as pw:
        expect.set_options(timeout=14000)
        br=pw.chromium.launch(headless=True)
        prev=mobile.SHOTS
        try:
            mobile.SHOTS=screens
            for journey in (mobile.demo,mobile.short_signature,mobile.local_navigation):
                journey(br,local_site=published,handset=phone)
        finally:
            mobile.SHOTS=prev
            br.close()
    return dict(network=probe.finish(),devices=used,simulated=True,rider_accept=True,
                redemption=["纸质水票","电子水票"],signature_dpr=[1,2.5],
                forms=["请假","报销","用章","采购","合同","出差","外出"],
                map=["排序","移动","暂停","续播","到达","重播","还原顺序","不使用定位"],
                filter=True,approval_handoff=True,next_review=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path,required=True)
    args=cli.parse_args()
    result=check(args.screens)
    args.record.parent.mkdir(parents=True,exist_ok=True)
    args.record.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
