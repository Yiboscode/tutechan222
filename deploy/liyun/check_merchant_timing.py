"""Measure only our own disposable mock form. Never inspect a user's browser or business data."""
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import json
from urllib.parse import urlsplit
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from ip_harness import PUBLIC, BrowserProbe


@contextmanager
def target(local):
    if not local:
        yield PUBLIC
        return
    class Local(SimpleHTTPRequestHandler):
        def log_message(self,*args):
            return
        def do_GET(self):
            route=urlsplit(self.path).path
            if route.startswith("/pages/") and not Path(route).suffix:
                self.path="/index.html"
            return super().do_GET()
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Local,directory=local)) as server:
        t=Thread(target=server.serve_forever,daemon=True)
        t.start()
        try:
            yield "http://127.0.0.1:"+str(server.server_port)
        finally:
            server.shutdown()
            t.join()


def check(local,shots,repeats):
    trials=[]
    with target(local) as origin,sync_playwright() as pw:
        probe=BrowserProbe(origin,shots)
        browser=pw.chromium.launch(headless=True)
        try:
            for pause in [0,400]:
                for i in range(repeats):
                    page=probe.new_page(browser,390,844,phone=True)
                    page.goto(origin+"/pages/liyun-water/workbench?tab=merchant",wait_until="networkidle")
                    form=page.locator(".water-panel").filter(has_text="商户入驻申请").first
                    fields=form.locator(".water-input input")
                    expect(fields).to_have_count(4)
                    values=["模拟山泉门店","测试人员","13800000000"]
                    for j,val in enumerate(values):
                        fields.nth(j).fill(val)
                    button=form.get_by_text("提交模拟申请",exact=True)
                    button.scroll_into_view_if_needed()
                    last=fields.last
                    # Observe event timing without changing the inputs' values or the application logic.
                    last.evaluate("""e => e.addEventListener('input',()=>window.licenseInputAt=performance.now())""")
                    button.evaluate("""e => e.addEventListener('click',()=>window.submittedAt=performance.now(),true)""")
                    identifier="LYMOCK20261215"
                    last.press_sequentially(identifier,delay=12)
                    if pause:
                        page.wait_for_timeout(pause)
                    button.click()
                    notice=page.locator(".water-notice").first
                    expect(notice).to_be_visible()
                    page.wait_for_timeout(600)
                    saved=page.evaluate("""() => {
                      const data=JSON.parse(localStorage.getItem('liyun.water.v1')||'null')
                      const record=(data?.data?.applications || data?.applications || []).find(a=>a.name==='模拟山泉门店')
                      return [Math.round(window.submittedAt-window.licenseInputAt),record?.license || null]
                    }""")
                    residual=last.input_value()
                    success="已提交" in notice.inner_text()
                    if success and saved[1] is None:
                        raise AssertionError("Sample storage representation changed")
                    trial=dict(extra_pause_ms=pause,elapsed_ms=saved[0],accepted=success,exact_match=saved[1]==identifier,
                               typed_len=len(identifier),recorded_len=len(saved[1] or ""),field_cleared=not residual)
                    trials.append(trial)
                    if i==0 or (not trial["exact_match"] or residual):
                        probe.shot(page,"form-"+str(pause)+"-"+str(i))
                    print("FORM",trial,flush=True)
                    page.context.close()
        finally:
            browser.close()
    return dict(network=probe.finish(),trials=trials,
                missing_characters=sum(x["accepted"] and not x["exact_match"] for x in trials),
                uncleared=sum(not x["field_cleared"] for x in trials))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli=argparse.ArgumentParser()
    cli.add_argument("--local-h5",type=Path)
    cli.add_argument("--record",type=Path,required=True)
    cli.add_argument("--screens",type=Path)
    cli.add_argument("--repeats",type=int,default=5,choices=range(1,11))
    args=cli.parse_args()
    report=check(args.local_h5,args.screens,args.repeats)
    args.record.parent.mkdir(exist_ok=True,parents=True)
    args.record.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if report["missing_characters"] or report["uncleared"] or any(not x["accepted"] for x in report["trials"]):
        raise SystemExit("The form did not preserve every trial and clear the input")
