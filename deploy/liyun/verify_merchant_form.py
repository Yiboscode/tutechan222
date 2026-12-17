"""Check the actual registration form, including both length boundaries and draft retention."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from ip_harness import BrowserProbe, client_target


def check(release, public=False, screens=None):
    results = []
    with client_target(release, public) as (site, _), sync_playwright() as pw:
        probe = BrowserProbe(site, screens)
        browser = pw.chromium.launch(headless=True)
        try:
            for width, height in [(320, 640), (390, 844), (430, 932)]:
                for length in (8, 24):
                    page = probe.new_page(browser, width, height, phone=True, timezone_id="Asia/Shanghai")
                    page.goto(site + "/pages/liyun-water/workbench?tab=merchant", wait_until="networkidle")
                    form = page.locator(".water-panel").filter(has_text="商户入驻申请").first
                    fields = form.locator(".water-input input")
                    expect(fields).to_have_count(4)
                    submit = form.get_by_text("提交模拟申请", exact=True)
                    notice = page.locator(".water-notice").first
                    sample = ["山泉模拟门店", "模拟联系人", "13800000000", "A-20264"]
                    for pos, value in enumerate(sample):
                        fields.nth(pos).fill(value)
                    submit.tap()
                    expect(notice).to_contain_text("请输入 8 至 24 位执照登记号")
                    for pos, value in enumerate(sample):
                        expect(fields.nth(pos)).to_have_value(value)
                    if width == 320 and length == 8:
                        probe.shot(page, "short-code-draft")

                    # A simulated touch submit can immediately follow the last input event.
                    sample[-1] = ("LY" + "A5-3" * 6)[:length]
                    fields.last.fill("")
                    fields.last.press_sequentially(sample[-1], delay=10)
                    submit.tap()
                    expect(notice).to_contain_text("入驻申请已提交")
                    for pos in range(4):
                        expect(fields.nth(pos)).to_have_value("")
                    page.reload(wait_until="networkidle")
                    expect(page.locator(".work-item").filter(has_text=sample[0])).to_contain_text("待审核")
                    # Only inspect the synthetic record in this isolated browser, never a real user profile.
                    match = page.evaluate("""expected => {
                        const value = JSON.parse(localStorage.getItem("liyun.water.v1") || "null")
                        const applications = value?.data?.applications || value?.applications || []
                        const rows = applications.filter(item => item.name === expected[0])
                        return rows.length === 1 && rows[0].status === 'pending' &&
                          ["name", "contact", "phone", "license"].every((key,i)=>rows[0][key]===expected[i])
                    }""", sample)
                    assert match, (width, length)
                    results.append(dict(width=width, valid_length=length, invalid_length=7,
                                        invalid_retained_all_fields=True, valid_cleared_all_fields=True,
                                        exact_after_reload=True, saved_records=1))
                    print("PASS touch", width, length, "invalid draft, immediate submit, reload", flush=True)
                    page.context.close()
        finally:
            browser.close()
    return dict(network=probe.finish(), checks=results)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cli = argparse.ArgumentParser()
    cli.add_argument("release", type=Path)
    cli.add_argument("--public-ip", action="store_true")
    cli.add_argument("--record", type=Path, required=True)
    cli.add_argument("--screens", type=Path)
    args = cli.parse_args()
    data = check(args.release, args.public_ip, args.screens)
    args.record.parent.mkdir(parents=True, exist_ok=True)
    args.record.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
