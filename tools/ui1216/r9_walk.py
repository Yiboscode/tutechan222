"""Run the built uni-app locally with fresh mobile Chrome contexts and synthetic offline data.

From repository root, after building liyun-miniapp/dist/build/h5 (Node 22.7+, Chrome,
Python with tools/ui1216/requirements.txt).
  python tools/ui1216/r9_walk.py --list
  python tools/ui1216/r9_walk.py --page home --page shop/flow/orders --width 320
  python tools/ui1216/r9_walk.py --out <new-report-directory>

No external origin or existing browser profile is used. Exit 1 means a UI check failed.
An expected offline login prompt is counted separately from usable business screens.
"""
import argparse
import json
import re
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / 'liyun-miniapp'
AUDIT = (HERE / 'r9_audit.js').read_text(encoding='utf-8')
PREFIX = 'pages/liyun-'
RESTRICTED = 'work/merchant-apply'

# Keys match pages.json. Each assertion combines a visible page component with body copy.
CHECKS = {
    'shop/home': ('.reference-search', '桶装水|瓶装水|特产'),
    'shop/water-shop': ('.water-packaging .water-selected', '桶装水|瓶装水'),
    'shop/market': ('.catalog-results .ly-product-card', '莓茶|蜂蜜'),
    'shop/catalog': ('.catalog-results', '商品|销量|价格'),
    'shop/source': ('.source-screen', '水源|天源森泉'),
    'account/profile': ('.profile-hero', '我的订单|会员码'),
    'account/membership': ('.member-reference', '成长|会员'),
    'work/index': ('.tile', '骑手配送'),
    'work/route': ('.stop-card', '滨河公寓|收货地点'),
    'work/mine': ('.personal', '当前岗位|模拟身份'),
    'work/board': ('.breakdown', '请假|审批进度'),
    'work/delivery': ('.task', '待接单'),
    'work/approval': ('.search', '年假申请|发起申请'),
    'work/apply': ('.kind', '请假'),
    'work/counter': ('.input', '纸票'),
    'work/manage': ('.headline', '岗位与预算|按账号查询'),
    RESTRICTED: ('.empty .dock .btn', '请先连接业务后台并登录会员账号.*岗位工作台.*重新加载'),
    'work/customer': ('.account-bar', '订水|会员服务'),
    'work/orders': ('.headline', '有效招募|推广业绩'),
    'water/community': ('.community-hero', '订水|饮水|桶装水'),
    'water/tickets': ('.water-page', '水票水卡'),
    'water/workbench': ('.workbench-hero', '门店交接|配送|核销'),
    'water/business': ('.business-hero', '商家档案|商家工作台'),
    'services/support': ('.support-intro', '澧沄服务台|客服'),
    'shop/flow/specialties': ('.specialty-home', '莓茶|蜂蜜|腊味'),
    'shop/flow/cart': ('.cart-item', '莓茶'),
    'shop/flow/search': ('.search-field', '最近搜索.*莓茶'),
    'shop/flow/product': ('.product-title', '莓茶'),
    'shop/flow/checkout': ('.checkout-line', '模拟收货点.*莓茶'),
    'shop/flow/orders': ('.order-item', '莓茶'),
    'shop/flow/order-detail': ('.detail-line', '莓茶'),
    'shop/flow/reviews': ('.review-body', '.{8}'),
    'shop/flow/aftersale': ('.aftersale-page .ly-card', '售后进度.*调整送达时间'),
    'account/extra/settings': ('.settings-identity', '会员编号|手机号'),
    'account/extra/addresses': ('.addresses-reference', '新增收货地址'),
    'account/extra/assets': ('.assets-reference', '优惠|积分'),
    'account/extra/rewards': ('.rewards-reference', '积分|兑换'),
    'account/extra/promotion': ('.promotion-reference', '我的推广码'),
    'account/extra/promo-report': ('.report-banner', '累计成交金额'),
    'account/extra/channel': ('.workbench-title', '城市与渠道|授权'),
}
ACTORS = {
    'work/route': 'rider-yong', 'work/delivery': 'rider-yong', 'work/counter': 'rider-yong',
    'work/board': 'observer', 'work/approval': 'manager', 'work/apply': 'employee',
    'work/manage': 'ticket-admin', 'work/orders': 'channel',
}
QUERY = {
    'work/orders': '?kind=channel',
    'water/workbench': '?tab=delivery&actor=store-yong',
    'account/extra/promotion': '?view=recruit',
    'shop/flow/product': '?id=berry-tea',
    'shop/flow/reviews': '?id=barrel-150',
    'shop/flow/checkout': '?id={draft}',
    'shop/flow/order-detail': '?id={order}',
    'shop/flow/aftersale': '?id={order}',
}


def routes():
    config = json.loads((APP / 'pages.json').read_text(encoding='utf-8-sig'))
    paths = [
        '/'.join(filter(None, (group.get('root'), page['path']))).removeprefix(PREFIX)
        for group in (config, *config['subPackages']) for page in group['pages']
    ]
    mismatch = set(paths) ^ CHECKS.keys()
    if mismatch or len(paths) != len(CHECKS):
        raise SystemExit(f'pages.json 与页面断言不一致，需核对 {sorted(mismatch)} 或重复路由')
    return paths


class Site(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        # Only real history routes use index.html. Missing chunks and images must return 404.
        if urlsplit(self.path).path in self.server.routes:
            self.path = '/index.html'
        if not Path(self.translate_path(self.path)).is_file():
            self.send_error(404)
            return
        try:
            super().do_GET()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            # Chrome may stop a video download after receiving metadata.
            pass


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 128


@contextmanager
def serve(directory):
    with LocalServer(('127.0.0.1', 0), partial(Site, directory=str(directory))) as server:
        server.routes = {'/' + PREFIX + key for key in CHECKS}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield 'http://127.0.0.1:' + str(server.server_port)
        finally:
            server.shutdown()
            thread.join()


def init_script(key, fixture):
    values = {}
    if key in ACTORS:
        values['liyun.work.actor.v1'] = ACTORS[key]
    if key.startswith('shop/flow/'):
        values.update(fixture['snapshot'])
        if key.endswith('/aftersale'):
            values['liyun:shop-orders'] = fixture['aftersale']
    # Same storage encoding as the uni H5 adapter. Only this new context sees the values.
    return """(() => {
      window.__LIYUN_OFFLINE_PREVIEW__ = true;
      for (const [key, data] of Object.entries(%s)) {
        localStorage.setItem(key, typeof data === 'string' ? data : JSON.stringify({type:typeof data, data}));
      }
    })()""" % json.dumps(values, ensure_ascii=False)


def run_page(browser, base, key, width, fixture, out):
    height = round(width * 844 / 390)
    shot = f'{width}-{key.replace("/", "-")}.png'
    row = dict(page=key, width=width, height=height, screenshot=shot, errors=[])
    errors = row['errors']
    ctx = browser.new_context(
        viewport={'width': width, 'height': height}, locale='zh-CN', timezone_id='Asia/Shanghai',
        is_mobile=True, has_touch=True, device_scale_factor=1, service_workers='block',
    )

    def guard(route):
        req = route.request
        if req.method == 'GET' and req.url.startswith((base + '/', 'blob:', 'data:')):
            route.continue_()
        else:
            errors.append('blocked ' + req.method + ' ' + urlsplit(req.url).path[:120])
            route.abort()

    def block_socket(socket):
        errors.append('blocked websocket')
        socket.close()

    def failed(req):
        # Chrome cancels the initially active tab icon on route change and video
        # requests once metadata is buffered. Rendered images are decoded in r9_audit.js.
        if req.resource_type in ('media', 'image') and req.failure == 'net::ERR_ABORTED':
            return
        errors.append(f'{req.failure} {urlsplit(req.url).path[:120]}')

    try:
        ctx.route('**/*', guard)
        ctx.route_web_socket('**/*', block_socket)
        ctx.add_init_script(script=init_script(key, fixture))
        p = ctx.new_page()
        p.on('pageerror', lambda e: errors.append(f'pageerror {str(e)[:240]}'))
        p.on('console', lambda msg: errors.append('console ' + msg.text[:240]) if msg.type == 'error' else None)
        p.on('response', lambda r: errors.append(f'HTTP {r.status} {urlsplit(r.url).path[:120]}') if r.status >= 400 else None)
        p.on('requestfailed', failed)
        path = '/' + PREFIX + key
        selector, expected = CHECKS[key]
        url = base + path + QUERY.get(key, '').format(**fixture)
        try:
            response = p.goto(url, wait_until='domcontentloaded', timeout=16000)
            if not response or response.status != 200:
                errors.append('入口未返回 HTTP 200')
            p.locator('uni-page-body:visible').last.wait_for(timeout=8000)
            p.locator('uni-page-body ' + selector).first.wait_for(state='visible', timeout=5000)
        except Exception as e:
            errors.append(str(e)[:200])
        p.wait_for_timeout(400)
        if urlsplit(p.url).path != path:
            errors.append(f'意外跳转 {urlsplit(p.url).path}')
        try:
            audit = p.evaluate(AUDIT, selector)
            text = audit.pop('text')
            row.update(audit, textLength=len(text), excerpt=text[:110], renderedText=text)
            if not audit['markers'] or not re.search(expected, text):
                errors.append(f'缺少关键内容 {selector} / {expected}')
            if audit['viewport'] != width or audit['scrollWidth'] > width + 2 or audit['overflow']:
                errors.append('布局溢出或视口宽度错误')
            if audit['broken']:
                errors.append('图片未加载或解码失败')
        except Exception as e:
            errors.append('DOM ' + str(e)[:200])
        png = p.screenshot(path=out / shot, animations='disabled', timeout=12000)
        with Image.open(BytesIO(png)) as frame:
            # Exclude the top and bottom app bars from the blank-screen measurement.
            crop = frame.crop((0, 65, frame.width, frame.height - 66))
            row['contrast'] = round(max(ImageStat.Stat(crop.convert('RGB').resize((96, 160))).stddev), 2)
            if row['contrast'] <= 2:
                errors.append('疑似白屏')
    except Exception as e:
        errors.append(str(e)[:260])
    finally:
        ctx.close()
    row['errors'] = list(dict.fromkeys(errors))
    row['status'] = 'fail' if errors else ('restricted' if key == RESTRICTED else 'pass')
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--list', action='store_true', help='列出所有页面')
    parser.add_argument('--page', action='append', help='可重复，填写页面路径或唯一末段名称')
    parser.add_argument('--width', type=int, action='append', help='可重复，默认 320 和 390')
    parser.add_argument('--out', type=Path, help='新目录或空目录，默认在系统临时目录下创建')
    parser.add_argument('--dist', type=Path, default=APP / 'dist/build/h5', help='本地 H5 构建目录')
    args = parser.parse_args()
    keys = routes()
    if args.list:
        print('\n'.join(keys))
        return 0
    if args.page:
        selection = []
        for raw in args.page:
            name = raw.strip('/').removeprefix(PREFIX)
            matches = [k for k in keys if k == name or k.endswith('/' + name)]
            if len(matches) != 1:
                parser.error(f'请用 --list 核对页面 {raw}，匹配结果为 {matches}')
            if matches[0] not in selection:
                selection.append(matches[0])
        keys = selection
    widths = list(dict.fromkeys(args.width or [320, 390]))
    if not all(240 <= w <= 1024 for w in widths):
        parser.error('宽度范围为 240 到 1024')
    if not (args.dist / 'index.html').is_file():
        parser.error(f'未找到 {args.dist / "index.html"}，请先构建 H5')
    out = args.out or Path(tempfile.mkdtemp(prefix='LYR9-ui-'))
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error('请选择新目录或空目录，避免覆盖已有报告')
    fixture = json.loads(subprocess.check_output(
        ['node', '--no-warnings', HERE / 'r9_shop.mjs'], encoding='utf-8', timeout=15,
    ))
    report = dict(pages=len(keys), widths=widths, planned=len(keys) * len(widths), cases=[])
    print(f'报告目录 {out.resolve()}', flush=True)
    with serve(args.dist.resolve()) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--no-proxy-server',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        ])
        try:
            for width in widths:
                for key in keys:
                    row = run_page(browser, base, key, width, fixture, out)
                    report['cases'].append(row)
                    for status in ('pass', 'fail', 'restricted'):
                        report[status] = sum(c['status'] == status for c in report['cases'])
                    print(width, key, row['status'], *row['errors'][:2], flush=True)
                    (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        finally:
            browser.close()
    print(f"已检查 {report['planned']} 项，通过 {report['pass']}，受限 {report['restricted']}，失败 {report['fail']}")
    return int(report['fail'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
