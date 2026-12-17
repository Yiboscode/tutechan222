"""Check the offline vector viewer, optional H5 comparisons and exported SVG files."""

import argparse
import os
from pathlib import Path

from design import BASE, FOLDER, PANELS, TITLE, captures
from playwright.sync_api import expect, sync_playwright


def verify(compare, save=None):
    shots = captures() if compare else []
    if save:
        save.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("MALL_BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            for width, height in [(1440, 990), (900, 980), (390, 844), (320, 700)]:
                page = browser.new_page(
                    viewport={"width": width, "height": height}, offline=True, reduced_motion="reduce"
                )
                page.set_default_timeout(4200)
                errors = []
                page.on("pageerror", lambda error, log=errors: log.append(str(error)[:120]))
                page.on(
                    "console", lambda msg, log=errors: log.append(msg.text[:120]) if msg.type == "error" else None
                )
                page.goto((BASE / (TITLE + ".html")).as_uri())
                expect(page.locator("nav button")).to_have_count(11)
                assert page.locator("#all-roles").is_visible() == compare
                expect(page.locator("#all-roles")).to_have_attribute(
                    "href", "澧沄臻品-新版骑手与移动办公验收.html#limits"
                )
                expect(page.locator("#title")).to_have_text("骑手工作台")
                expect(page.locator("#open")).to_have_attribute(
                    "href", "https://www.figma.com/design/UW4ZgsrO7PvAXpTAy5TvwJ/?node-id=1-2"
                )
                if save:
                    page.screenshot(path=save / f"layout-{width}.png")
                hint = page.locator("#hints")
                hint.click()
                expect(hint).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#tip")).to_contain_text("不会提交业务")
                for destination in (2, 3, 4, 5, 1, 6, 7, 8, 9, 8, 6, 10, 6, 1):
                    page.locator(f'#art .spot[data-target="{destination}"]').first.click()
                    expect(page.locator("#title")).to_have_text(PANELS[destination - 1][0])
                    assert page.evaluate("""
                      () => {
                        const board=document.querySelector('#art').getBoundingClientRect()
                        return [...document.querySelectorAll('.spot')].every(el=>{
                          const b=el.getBoundingClientRect()
                          return b.width>20 && b.height>18 && b.left>=board.left-1 && b.right<=board.right+1 &&
                                 b.top>=board.top-1 && b.bottom<=board.bottom+1
                        })
                      }
                    """)
                hint.click()
                expect(hint).to_have_attribute("aria-pressed", "false")
                page.keyboard.press("ArrowLeft")
                expect(page.locator("#board button")).to_have_count(10)
                expect(page.locator("#board svg text")).to_have_count(407)
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                page.locator("#board button").nth(7).click()
                expect(page.locator("#title")).to_have_text("移动审批")
                page.locator("#next").click()
                expect(page.locator("#title")).to_have_text("办理意见")
                for i, (name, _) in enumerate(PANELS, 1):
                    page.locator("nav button").nth(i).click()
                    expect(page.locator("#title")).to_have_text(name)
                    expect(page.locator("#art svg")).to_be_visible()
                    expect(page.locator("#save")).to_have_attribute("download", "澧沄臻品-" + name + ".svg")
                    svg = page.locator("#save").evaluate("async a => (await fetch(a.href)).text()")
                    assert svg == (FOLDER / f"{i:02}-{name}.svg").read_text(encoding="utf-8")
                    assert "data:image/" not in svg
                    if i == 4:
                        expect(page.locator("#art svg")).to_contain_text("模拟地图")
                        expect(page.locator("#art a.spot")).to_have_count(4)
                        if save:
                            page.screenshot(path=save / f"map-pair-{width}.png")
                            page.locator("nav button").first.click()
                            page.locator("#board").screenshot(path=save / f"overview-{width}.png")
                            page.locator("nav button").nth(4).click()
                        for choice, region in (("wulingyuan", "武陵源模拟社区"), ("yongding", "永定模拟社区")):
                            with page.expect_popup() as window:
                                page.locator(f'#art a[href$="#{choice}"]').first.click()
                            demo = window.value
                            demo.set_default_timeout(6500)
                            expect(demo.locator(".ride-name").last).to_contain_text(region)
                            assert demo.evaluate("document.documentElement.scrollWidth <= innerWidth")
                            play = demo.locator(".ride-play")
                            play.click()
                            expect(demo.locator(".moving-courier")).to_be_visible()
                            play.click()
                            expect(play).to_have_text("继续模拟")
                            demo.close()
                    if compare:
                        if width < 650:
                            page.locator("#show-screen").click()
                            expect(page.locator("#design")).not_to_be_visible()
                        img = page.locator("#capture")
                        expect(img).to_be_visible()
                        assert img.evaluate(
                            "async i=>{await i.decode(); return i.naturalWidth===390 && i.naturalHeight===844}"
                        )
                        assert img.get_attribute("src") == shots[i - 1]
                        if width < 650:
                            page.locator("#show-design").click()
                            expect(page.locator("#actual")).not_to_be_visible()
                        else:
                            a = page.locator("#art svg").bounding_box()
                            b = img.bounding_box()
                            assert abs(a["height"] - b["height"]) < 1 and abs(a["y"] - b["y"]) < 1
                    else:
                        expect(page.locator("#actual")).to_be_hidden()
                        expect(page.locator("#switch")).to_be_hidden()
                    assert page.evaluate("document.documentElement.scrollWidth") <= width
                # Check what would be copied without changing the system clipboard.
                page.evaluate("""() => {document.execCommand = key => {
                    if (key !== 'copy')return false
                    window.selection = document.activeElement.value;return true
                }}""")
                page.locator("#copy").click()
                assert page.evaluate("window.selection") == (FOLDER / "10-部门概览.svg").read_text(encoding="utf8")
                expect(page.locator("#tip")).to_contain_text("已复制")
                expect(page.locator("textarea")).to_have_count(0)
                assert not errors, errors[:3]
                page.close()
                print(
                    "PASS design sheets and editable exports", width, "px", "+ 10 live H5 pairs" if compare else ""
                )
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--compare", action="store_true")
    cli.add_argument("--screens", type=Path)
    args = cli.parse_args()
    verify(args.compare, args.screens)
