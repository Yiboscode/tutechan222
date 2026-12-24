"""Exercise an existing R12 H5 build in disposable, offline mobile contexts.

From the repository root, with the dependencies of r9_walk.py installed:
    python tools/ui1216/r12_home.py --out <new-evidence-directory>
Use the installed Chrome or Edge for H.264 support. Never attach a user profile.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from r9_walk import APP, AUDIT, PREFIX, serve
from r10_home import HOME, LINKS as R10_LINKS, SCREENS, isolated_page


MEMBER = R10_LINKS['.member-strip']
MARKET = ('shop/market', '.catalog-results .ly-product-card')
LINKS = {
    '.home-hero': MEMBER,
    '.specialty-entry': MARKET,
    **{key: R10_LINKS[key] for key in (
        '.member-strip', '.entry-rewards', '.home-promo', '.entry-tickets',
        '.entry-water', '.action-support', '.action-cart', '.reference-search',
    )},
}
TABS = {
    '首页': ('shop/home', '.reference-home'),
    '订水商城': ('shop/water-shop', '.water-packaging .water-selected'),
    '臻品商城': MARKET,
    '会员中心': MEMBER,
    '我的': ('account/profile', '.profile-hero'),
}
BAR = 'uni-tabbar .uni-tabbar'
FILTER = '.video-shelf .video-filter'
CARD = '.video-shelf .video-card'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def capture(page, out, row, label):
    name = f"{row['width']}-{label}.png"
    page.screenshot(path=out / name, animations='disabled', timeout=9000)
    row['screenshots'].append(name)


def check_bar(page, row, position):
    # The inner .uni-tabbar owns the visible box. Test actual hit targets so a
    # video or a transparent overlay over the fixed bar cannot silently pass.
    state = page.locator(BAR).evaluate("""bar => {
        const r = bar.getBoundingClientRect();
        const items = [...bar.querySelectorAll('.uni-tabbar__item')];
        return {
            scroll: Math.round(scrollY), position: getComputedStyle(bar).position,
            top: r.top, bottom: r.bottom, width: r.width,
            labels: items.map(i => i.querySelector('.uni-tabbar__label')?.innerText.trim()),
            tappable: items.every((item, i) =>
                item.contains(document.elementFromPoint(
                    innerWidth * (i + 0.5) / items.length, r.top + r.height / 2))),
        };
    }""")
    row.setdefault('navigation', {})[position] = state
    require(state['labels'] == list(TABS), f'{position} 导航顺序错误 {state["labels"]}')
    require(state['position'] == 'fixed' and state['tappable']
            and abs(row['height'] - state['bottom']) <= 1
            and abs(row['width'] - state['width']) <= 1,
            f'{position} 底栏未固定到屏幕底部或被遮挡')
    first = next(iter(row['navigation'].values()))
    require(abs(state['top'] - first['top']) <= 1, f'{position} 底栏随内容移动')
    return state


def center(element):
    element.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")


def screen_check(page, out, row):
    audit = page.evaluate(AUDIT, '.reference-home')
    audit.pop('text')
    row['audit'] = audit
    require(audit['viewport'] == row['width'] and audit['scrollWidth'] <= row['width']
            and not audit['overflow'], '首页横向溢出或视口错误')
    require(audit['images'] and not audit['broken'], '图片缺失或无法解码')
    page.evaluate('scrollTo(0, 0)')
    for selector in LINKS:
        expect(page.locator('.reference-home ' + selector)).to_be_visible()
    cards = page.locator(CARD)
    expect(cards).to_have_count(10)
    filters = page.locator(FILTER)
    expect(filters).to_have_count(2)
    first = cards.first.bounding_box()
    for button in filters.all():
        box = button.bounding_box()
        require(box['y'] + box['height'] <= first['y'] + 1, '视频须位于分类下方')
    top = check_bar(page, row, 'top')
    capture(page, out, row, 'home')
    center(filters.first)
    capture(page, out, row, 'shelf')
    center(cards.nth(4))
    middle = check_bar(page, row, 'middle')
    capture(page, out, row, 'middle')
    center(cards.last)
    last_video = check_bar(page, row, 'last-video')
    capture(page, out, row, 'last-video')
    last = cards.last.bounding_box()
    require(last['y'] >= 0 and last['y'] + last['height'] <= last_video['top'] + 1,
            '底栏遮挡最后一条视频')
    page.evaluate('scrollTo(0, document.documentElement.scrollHeight)')
    bottom = check_bar(page, row, 'bottom')
    capture(page, out, row, 'bottom')
    require(top['scroll'] < middle['scroll'] < last_video['scroll'] <= bottom['scroll'],
            '未实际滚动到视频中段、最后一条和页尾')


def video_list(page, selected=None):
    filters = page.locator(FILTER)
    expect(filters).to_have_count(2)
    names = [name.strip().removesuffix('×').strip() for name in filters.all_inner_texts()]
    require(names == ['企业宣传', '健康视频'], f'分类标签不正确 {names}')
    count = 10 if selected is None else 5
    expect(page.locator(CARD)).to_have_count(count)
    expect(page.locator('.video-shelf video')).to_have_count(0)
    active = filters.evaluate_all("filters => filters.map(el => el.classList.contains('active'))")
    require(active == [selected == 0, selected == 1], f'分类选中状态错误 {active}')
    covers = page.locator(CARD + ' .video-cover')
    expect(covers).to_have_count(count)
    labels = covers.evaluate_all("""covers => covers.map(c => {
        if (!c.matches('button,uni-button,[role=button]') || c.matches('[disabled],[aria-disabled=true]'))
            throw Error('封面不是可点按钮');
        return c.getAttribute('aria-label') || c.closest('.video-card').innerText.trim();
    })""")
    require(all(labels) and len(set(labels)) == count, '视频入口标识缺失或重复')
    if selected is not None:
        require(all(names[selected] in label for label in labels), '出现不属于当前分类的视频')
    return labels


def filter_check(page, out, row):
    all_titles = video_list(page)
    groups = row['groups'] = {}
    for index, name in enumerate(('company', 'health')):
        button = page.locator(FILTER).nth(index)
        center(button)
        button.tap()
        groups[name] = video_list(page, index)
        capture(page, out, row, name)
        button.tap()
        require(video_list(page) == all_titles, '再次点击分类未恢复原有十条视频')
    require(set(groups['company'] + groups['health']) == set(all_titles),
            '分类结果有遗漏或两组重复')


def playback_check(page, out, row):
    clips = row['clips'] = []
    cards = page.locator(CARD)
    expect(cards).to_have_count(10)
    expect(page.locator('video')).to_have_count(0)
    previous = None
    for index in range(10):
        card = cards.nth(index)
        cover = card.locator('.video-cover')
        center(cover)
        title = cover.get_attribute('aria-label') or cover.inner_text()
        duration = card.locator('.clip-duration').inner_text().strip()
        cover.tap()
        player = card.locator('video')
        expect(player).to_be_visible()
        expect(page.locator('video')).to_have_count(1)
        if previous:
            # Keep a JS reference: removing the old element alone does not
            # prove its decoder stopped playing in the background.
            page.wait_for_function('v => v.paused || v.ended', arg=previous, timeout=2500)
            previous.dispose()
        previous = player.element_handle()
        page.wait_for_function("""v => v.error || (!v.paused && v.readyState >= 2 &&
            v.currentTime > 0.35 && v.videoWidth > 0 &&
            v.getVideoPlaybackQuality().totalVideoFrames >= 2)""", arg=previous, timeout=8000)
        clip = player.evaluate("""v => ({
            source: v.currentSrc && new URL(v.currentSrc).pathname,
            error: v.error?.message, duration: v.duration, time: v.currentTime,
            frames: v.getVideoPlaybackQuality().totalVideoFrames,
            width: v.videoWidth, height: v.videoHeight,
        })""")
        clip.update(title=title, displayedDuration=duration)
        clips.append(clip)
        require(not clip.get('error') and clip['duration'] and clip['source'],
                f'第 {index + 1} 条播放失败 {clip}')
        minutes, seconds = map(int, duration.split(':'))
        require(abs(clip['duration'] - minutes * 60 - seconds) < 1, f'第 {index + 1} 条时长错误')
        check_bar(page, row, f'playing-{index + 1}')
        if index in (0, 4, 9):
            capture(page, out, row, f'playing-{index + 1}')
    # R12 intentionally reuses one supplied source across ten clickable slots.
    row['distinctSources'] = len({c['source'] for c in clips})
    require(row['distinctSources'] == 1, '当前十个入口应共用同一个片源')
    button = page.locator(FILTER).first
    center(button)
    button.tap()
    expect(page.locator('video')).to_have_count(0)
    page.wait_for_function('v => v.paused || v.ended', arg=previous, timeout=2500)
    previous.dispose()
    center(cards.first)
    cards.first.locator('.video-cover').tap()
    current = cards.first.locator('video').element_handle()
    page.wait_for_function('v => !v.paused && v.currentTime > 0.2', arg=current)
    page.locator(BAR + ' .uni-tabbar__item').nth(1).tap()
    page.locator('.water-packaging:visible').wait_for()
    page.wait_for_function('v => v.paused || v.ended', arg=current, timeout=2500)
    current.dispose()
    page.locator(BAR + ' .uni-tabbar__item').first.tap()
    page.locator('.reference-home:visible').wait_for()
    expect(page.locator(CARD + ' video')).to_have_count(0)


def link_check(page, origin, row):
    key = row['case']
    if key in TABS:
        route, marker = TABS[key]
        link = page.locator(BAR + ' .uni-tabbar__item').nth(list(TABS).index(key))
    else:
        route, marker = LINKS[key]
        link = page.locator('.reference-home ' + key)
        center(link)
    row['expected'] = target = '/' + PREFIX + route
    link.tap()
    page.wait_for_url(re.compile('^' + re.escape(origin + target) + r'(?:[?#].*)?$'), wait_until='commit')
    page.locator('uni-page-body:visible ' + marker + ':visible').first.wait_for()
    require(urlsplit(page.url).path == target, '落地页发生意外跳转')
    if route == 'shop/market':
        expect(page.locator('.water-packaging:visible')).to_have_count(0)
    if key in TABS:
        check_bar(page, row, key)
        page.locator(BAR + ' .uni-tabbar__item').first.tap()
        # uni-app canonicalizes the first page in pages.json to "/" on switchTab.
        page.locator('.reference-home:visible').wait_for()
        require(urlsplit(page.url).path in ('/', HOME), '回到首页后地址错误')
        check_bar(page, row, '返回首页')


CHECKS = {'screen': screen_check, 'filters': filter_check, 'playback': playback_check}


def run_case(browser, origin, out, width, key):
    height = SCREENS[width]
    row = dict(width=width, height=height, case=key, errors=[], screenshots=[])
    context = browser.new_context(
        viewport=dict(width=width, height=height), device_scale_factor=1,
        is_mobile=True, has_touch=True, locale='zh-CN', timezone_id='Asia/Shanghai', service_workers='block',
    )
    page = isolated_page(context, origin, row['errors'])
    try:
        response = page.goto(origin + HOME, wait_until='domcontentloaded', timeout=14000)
        require(response and response.status == 200, '首页未返回 HTTP 200')
        page.locator('.reference-home:visible').wait_for()
        page.locator(BAR + ':visible').wait_for()
        if key in CHECKS:
            CHECKS[key](page, out, row)
        else:
            link_check(page, origin, row)
    except Exception as exc:
        row['errors'].append(str(exc)[:500])
    finally:
        row['actual'] = urlsplit(page.url).path
        if row['errors']:
            try:
                capture(page, out, row, 'failed-' + key.lstrip('.'))
            except Exception as exc:
                row['errors'].append('无法保存失败截图 ' + str(exc)[:120])
        context.close()
    row['errors'] = list(dict.fromkeys(row['errors']))
    row['passed'] = not row['errors']
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, default=APP / 'dist/build/h5')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--browser', choices=['chrome', 'msedge'], default='chrome')
    parser.add_argument('--width', action='append', type=int, choices=SCREENS)
    args = parser.parse_args()
    if not (args.dist / 'index.html').is_file():
        parser.error('缺少已编译的 H5 首页')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error('请选择新目录或空目录，以保留已有测试证据')
    cases = [(w, k) for w in dict.fromkeys(args.width or SCREENS)
             for k in [*CHECKS, *LINKS, *list(TABS)[1:]]]
    report = dict(mode='offline', browser=args.browser, planned=len(cases), cases=[])
    print(f'报告目录 {out}', flush=True)
    with serve(args.dist.resolve()) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.browser, headless=True, args=[
            '--disable-background-networking', '--no-proxy-server',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        ])
        try:
            for width, key in cases:
                row = run_case(browser, origin, out, width, key)
                report['cases'].append(row)
                report['pass'] = sum(c['passed'] for c in report['cases'])
                report['fail'] = len(report['cases']) - report['pass']
                (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
                print(width, key, 'PASS' if row['passed'] else 'FAIL', *row['errors'][:2], flush=True)
        finally:
            browser.close()
    print(f"共 {report['planned']} 项，通过 {report['pass']}，失败 {report['fail']}")
    return int(report['fail'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
