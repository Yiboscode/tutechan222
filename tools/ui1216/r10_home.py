"""Check an existing H5 build offline. Run from the repository root.

python tools/ui1216/r10_home.py --out <evidence-directory>
"""
import argparse
import json
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

from r9_walk import APP, AUDIT, PREFIX, init_script, serve


HOME = '/' + PREFIX + 'shop/home'
SCREENS = {320: 693, 375: 812, 390: 844, 430: 932}
# Every tap starts on a fresh homepage. Verify a real target element as well
# as the history URL, including the active filter of each catalog shortcut.
LINKS = {
    '.reference-search': ('shop/flow/search', '.search-field input'),
    '.specialty-entry': ('shop/flow/specialties', '.specialty-home'),
    '.home-promo': ('account/extra/promotion', '.promo-desk .code-frame'),
    '.entry-water': ('water/community', '.community-hero'),
    '.entry-tickets': ('water/tickets', '.annual-plan'),
    '.entry-orders': ('shop/flow/orders', '.orders-toolbar'),
    '.entry-rewards': ('account/extra/rewards', '.rewards-reference'),
    '.member-strip': ('account/membership', '.member-reference'),
    '.action-support': ('services/support', '.support-intro'),
    '.action-cart': ('shop/flow/cart', '.cart-empty-state'),
    '.bottle-entry': ('shop/catalog', '.catalog-results .ly-product-card'),
    '.barrel-entry': ('shop/catalog', '.catalog-results .ly-product-card'),
}
SLIDES = {
    '.hero-water': (0, 'water/community', '.community-hero'),
    '.hero-member': (1, 'account/membership', '.member-reference'),
    '.hero-source': (2, 'shop/source', '.source-page'),
}
CATEGORIES = {'.bottle-entry': '瓶装水', '.barrel-entry': '桶装水'}


def isolated_page(context, origin, errors):
    def guard(route):
        request = route.request
        if request.method == 'GET' and request.url.startswith((origin + '/', 'data:', 'blob:')):
            return route.continue_()
        errors.append('已拦截 ' + request.method + ' ' + urlsplit(request.url).path[:130])
        route.abort()

    def deny_socket(socket):
        errors.append('已拦截 WebSocket')
        socket.close()

    def failed(request):
        if request.failure == 'net::ERR_ABORTED' and request.resource_type in ('image', 'media'):
            # Chrome cancels unused tab icons and video range requests.
            return
        errors.append(f'{request.failure} {urlsplit(request.url).path[:130]}')

    context.route('**/*', guard)
    context.route_web_socket('**/*', deny_socket)
    context.add_init_script(script=init_script('shop/home', {}))
    page = context.new_page()
    page.set_default_timeout(6500)
    page.on('requestfailed', failed)
    page.on('response', lambda res: errors.append(
        f'HTTP {res.status} {urlsplit(res.url).path[:130]}') if res.status >= 400 else None)
    page.on('pageerror', lambda err: errors.append('pageerror ' + str(err)[:200]))
    page.on('console', lambda msg: errors.append('console ' + msg.text[:200]) if msg.type == 'error' else None)
    return page


def screen_check(page, row, out):
    errors = row['errors']
    for selector, minimum in [('.home-hero', 1), ('.hero-dot', 2), ('.category-tile', 2)]:
        count = page.locator(selector + ':visible').count()
        row[selector] = count
        if count < minimum:
            errors.append(f'缺少 {selector}，实际 {count}，预期至少 {minimum}')
    # Reuse the H5 audit to expose lazy images, decode them and check edge clipping.
    audit = page.evaluate(AUDIT, '.reference-home')
    text = audit.pop('text')
    row.update(audit, textLength=len(text))
    if audit['viewport'] != row['width'] or audit['scrollWidth'] > row['width'] or audit['overflow']:
        errors.append('首页横向溢出或视口宽度错误')
    if not audit['markers'] or not all(name in text for name in CATEGORIES.values()):
        errors.append('未渲染首页或饮用水分类')
    if audit['broken'] or not audit['images'] or page.locator('.home-fallback:visible').count():
        errors.append('图片丢失、解码失败或轮播图回退')
    page.evaluate('window.scrollTo(0, 0)')
    page.wait_for_timeout(200)
    # Detect transparent placeholders that decode successfully. Sampling the source
    # image avoids counting foreground text or adjacent cards as picture detail.
    row['blankImages'] = page.evaluate("""() => {
        const canvas = document.createElement('canvas');
        canvas.width = canvas.height = 32;
        const ctx = canvas.getContext('2d', {willReadFrequently: true});
        const blank = [];
        for (const im of document.querySelectorAll('.reference-home img[src]')) {
            const r = im.closest('uni-image')?.getBoundingClientRect() || im.getBoundingClientRect();
            if (r.bottom <= 0 || r.top >= innerHeight || r.right <= 0 || r.left >= innerWidth ||
                r.width < 24 || r.height < 24 || !im.complete || !im.naturalWidth) continue;
            ctx.clearRect(0, 0, 32, 32);
            ctx.drawImage(im, 0, 0, 32, 32);
            const pixels = new Uint32Array(ctx.getImageData(0, 0, 32, 32).data.buffer);
            if (pixels.every(pixel => pixel === pixels[0])) {
                blank.push(im.src.startsWith('data:') ? 'data:image' : new URL(im.src).pathname);
            }
        }
        return [...new Set(blank)];
    }""")
    if row['blankImages']:
        errors.append('首屏图片全透明或仅有单一颜色')
    row['screenshot'] = f"home-{row['width']}.png"
    png = page.screenshot(path=out / row['screenshot'], animations='disabled', timeout=12000)
    # Check the rendered pixels inside the hero as well. A decoded but all-white
    # picture must not pass merely because the tab bar and its icons are present.
    with Image.open(BytesIO(png)) as frame:
        if frame.size != (row['width'], row['height']):
            errors.append('截图尺寸与视口不一致')
        box = page.locator('.home-hero:visible').first.bounding_box()
        x, y, w, h = (box[k] for k in ('x', 'y', 'width', 'height'))
        if x < -1 or x + w > frame.width + 1 or y < -1 or y + h > frame.height:
            errors.append('轮播图未完整出现在首屏')
        hero = frame.crop((round(x + w*.12), round(y + h*.12), round(x + w*.88), round(y + h*.84)))
        row['heroContrast'] = round(max(ImageStat.Stat(hero.convert('RGB').resize((96, 64))).stddev), 2)
        if row['heroContrast'] <= 3:
            errors.append('轮播图像素几乎一致，疑似空白')


def tap_check(page, origin, row):
    selector = row['selector']
    route, marker = LINKS[selector]
    target = '/' + PREFIX + route
    row['expected'] = target
    link = page.locator('.reference-home ' + selector + ':visible')
    link.wait_for()
    link.evaluate("el => el.scrollIntoView({block:'center',inline:'nearest'})")
    link.tap()
    page.wait_for_url(re.compile('^' + re.escape(origin + target) + r'(?:[?#].*)?$'), wait_until='commit')
    page.locator('uni-page-body:visible ' + marker + ':visible').first.wait_for()
    page.wait_for_timeout(300)
    if urlsplit(page.url).path != target:
        row['errors'].append('落地页发生意外二次跳转')
    if selector in CATEGORIES:
        chip = page.locator('.catalog-selected .ly-chip-active:visible').first
        row['category'] = chip.inner_text().strip()
        if not row['category'].startswith(CATEGORIES[selector]):
            row['errors'].append('选中的商品分类错误')


def slide_check(page, origin, row, out):
    selector = row['selector']
    index, route, marker = SLIDES[selector]
    page.locator('.hero-dot').nth(index).tap()
    page.locator('.hero-dot').nth(index).locator('.dot-fill').wait_for()
    page.wait_for_function("""i => document.querySelectorAll('.hero-dot')[i].classList.contains('current')""", arg=index)
    page.wait_for_function("""selector => {
        const box = document.querySelector(selector).getBoundingClientRect()
        return Math.abs(box.left) < 1 && box.width > 0
    }""", arg=selector)
    if index:
        row['screenshot'] = f"slide-{index}.png"
        page.screenshot(path=out / row['screenshot'])
    page.locator(selector + ' .hero-cta').tap()
    page.wait_for_url(origin + '/' + PREFIX + route, wait_until='commit')
    page.locator(marker + ':visible').first.wait_for()


def add_to_cart(page, origin, row, out):
    item = page.locator('.spotlight').first
    title = item.locator('.featured-title').inner_text().split(' · ')[-1]
    item.locator('.featured-cart').tap()
    sheet = page.locator('.sku-sheet:visible')
    sheet.wait_for()
    if urlsplit(page.url).path != HOME:
        raise AssertionError('加入购物车按钮误触商品详情')
    sheet.get_by_text('加入购物车', exact=True).tap()
    sheet.wait_for(state='hidden')
    badge = page.locator('.action-cart .cart-quantity')
    badge.wait_for()
    assert badge.inner_text().strip() == '1'
    page.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
    page.wait_for_function('scrollY > innerHeight')
    assert page.locator('.store-header').bounding_box()['y'] <= 1, '长页面购物车未固定在顶部'
    page.locator('.action-cart').tap()
    page.wait_for_url(origin + '/' + PREFIX + 'shop/flow/cart', wait_until='commit')
    line = page.locator('.cart-item:visible')
    line.wait_for()
    assert line.count() == 1 and title in line.inner_text(), '购物车商品不匹配'
    row['screenshot'] = 'cart.png'
    page.screenshot(path=out / row['screenshot'])


def run_case(browser, origin, out, width, selector=None):
    height = SCREENS[width]
    row = dict(width=width, height=height, selector=selector, errors=[])
    context = browser.new_context(
        viewport={'width': width, 'height': height}, device_scale_factor=1,
        is_mobile=True, has_touch=True, locale='zh-CN', timezone_id='Asia/Shanghai', service_workers='block',
    )
    page = isolated_page(context, origin, row['errors'])
    try:
        response = page.goto(origin + HOME, wait_until='domcontentloaded', timeout=14000)
        if not response or response.status != 200:
            row['errors'].append('首页未返回 HTTP 200')
        page.locator('.reference-home:visible').wait_for()
        page.wait_for_timeout(400)
        if selector in SLIDES:
            slide_check(page, origin, row, out)
        elif selector == '.featured-cart':
            add_to_cart(page, origin, row, out)
        elif selector:
            tap_check(page, origin, row)
        else:
            screen_check(page, row, out)
    except Exception as exc:
        row['errors'].append(str(exc)[:320])
    finally:
        row['actual'] = urlsplit(page.url).path
        if row['errors'] and not (out / row.get('screenshot', 'missing')).is_file():
            name = f"failed-{width}-{selector[1:] if selector else 'home'}.png"
            try:
                page.screenshot(path=out / name, timeout=4500)
                row['screenshot'] = name
            except Exception as exc:
                row['errors'].append('无法保存失败截图 ' + str(exc)[:120])
        context.close()
    row['errors'] = list(dict.fromkeys(row['errors']))
    row['passed'] = not row['errors']
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='保存首屏截图、失败截图和 report.json 的目录')
    args = parser.parse_args()
    dist = APP / 'dist/build/h5'
    if not (dist / 'index.html').is_file():
        parser.error('缺少本地 H5 构建文件')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error('请使用新目录或空目录以保留之前的证据')
    cases = [(width, None) for width in SCREENS] + [(390, selector) for selector in [*LINKS, *SLIDES, '.featured-cart']]
    report = dict(planned=len(cases), mode='offline', cases=[])
    print(f'报告目录 {out}', flush=True)
    with serve(dist.resolve()) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--no-proxy-server', '--disable-background-networking',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        ])
        try:
            for width, selector in cases:
                row = run_case(browser, origin, out, width, selector)
                report['cases'].append(row)
                report['pass'] = sum(item['passed'] for item in report['cases'])
                report['fail'] = len(report['cases']) - report['pass']
                (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(width, selector or '首屏', 'PASS' if row['passed'] else 'FAIL', *row['errors'][:2], flush=True)
        finally:
            browser.close()
    print(f"共 {report['planned']} 项，通过 {report['pass']}，失败 {report['fail']}")
    return int(report['fail'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
