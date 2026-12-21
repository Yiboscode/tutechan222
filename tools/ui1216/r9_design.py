"""Compare the 37 named Figma frames with a local r9_walk.py report. No network calls."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

APP = Path(__file__).resolve().parents[2] / 'liyun-miniapp'
XLINK = '{http://www.w3.org/1999/xlink}href'
NOTES = {
    'home': '会员横幅、两张权益卡、推广文案、商城名称和中央图标已更新。联网后读取在售商品，游客先看公开特产。',
    'catalog': '保留原商品图和筛选栏。真实库存按城市读取，排序仅针对已加载商品。',
    'source': '海报、标题和底部品牌已更新。保留原视频、实景图集和影片播放层。',
    'specialties': '单独的茶叶活动图层归入轮播。赔付文案仅供离线展示，联网进入真实商品列表。',
    'search': '截图为搜索记录初始态。真实搜索、中文关键词、登录跳转和详情另做接口联调。',
    'product': '设计样例为蜂蜜，截图使用测试商品。真实商品图片、价格、库存与评论由后台返回。',
    'cart': '购物车店名与设计统一。多商家购物车按商家拆单，金额以后端试算为准。',
    'checkout': '样例收货信息和订单金额未写入客户账号。联网走购物车试算与分单确认。',
    'orders': '测试订单号、商品、时间、订单状态随流程变化。',
    'order-detail': '不复制设计稿里的电话、地址、订单编号。按当前订单取数。',
    'reviews': '原稿展示的是待评价订单，不是评论列表。保留待评价操作与独立评论列表两种状态。',
    'aftersale': '原稿为申请前，截图为提交后。另测管理端审核及退款结果回显。',
    'community': '原型保留小区与门店选择。线上订水依当前账号及配送范围判断。',
    'tickets': '三张年卡仅展示。未绑定套餐的画布外 1800 元未采用。选购使用门店实时价格。',
    'workbench': '原稿是模拟身份。真实门店按岗位授权查看交接和核销。',
    'business': '保留离线合同与结算原型。真实商家入驻另有独立受限页面。',
    'profile': '联网后按实际身份展示岗位及可用服务，不显示模拟钱包。',
    'membership': '未提供积分、余额、优惠券接口。联网显示真实水票、冻结和赠水进度。',
    'addresses': '原稿为空状态。联网地址与真实订单使用相同收货地址。',
    'assets': '原稿题名为账户与安全，实际内容是优惠券和资产。仅离线演示，联网会员页不显示假余额。',
    'rewards': '积分兑换保留离线演示。联网首页改为真实水票与赠水入口。',
    'promotion': '联网由后端按权限签发公司码、客户码与推荐码，离线码仅用于演示。',
    'promo-report': '演示图的月份、金额和团队数据不作为真实业绩。联网通过渠道岗位查看。',
    'channel': '渠道功能受岗位和城市授权限制。',
    'settings': '本地设置没有作为后台手机验证或隐私签署凭证。',
    'support': '离线保留模拟对话。联网提供订单、售后、水票和地址入口，微信端使用原生客服按钮。',
    'work-index': '工作台根据当前岗位加载入口与待办，身份名称和数量是测试数据。',
    'work-approval': '按角色测试审批、历史、退回和处理状态，列表使用当前测试数据。',
    'work-apply': '保留七类申请，日期按测试当日初始化。',
    'work-manage': '按管理员权限显示员工搜索与预算。测试不会给正式账号授予角色。',
    'work-customer': '接入商品详情、评价、购物车、分单和售后。实际支付使用测试环境模拟。',
    'work-orders': '原稿展示门店交接，本页也按岗位承载履约与渠道业绩。',
    'work-mine': '个人岗位页依据实际权限展示。模拟模式保留角色切换。',
    'work-merchant-apply': '第 38 条路由，设计稿无对应画板。离线检查登录门槛，登录后测试提交与后台审核。',
}
for key in ('work-board', 'work-route', 'work-counter', 'work-delivery'):
    NOTES[key] = '设计稿只有未授权提示。截图以有权限的测试角色打开实际业务页，保留原来的权限校验。'


def read_label(value):
    try:
        return value.encode('latin1').decode('utf8')
    except UnicodeError:
        return value


def digest(b):
    return hashlib.sha256(b).hexdigest()


def run(board, walk, out):
    raw = board.read_bytes()
    doc = ET.fromstring(raw)
    results = json.loads((walk / 'report.json').read_text(encoding='utf8'))
    assert results['pages'] == 38 and results['fail'] == 0 and len(results['cases']) == 76
    by_name = {}
    for row in results['cases']:
        key = row['page'].replace('/', '-') if row['page'].startswith('work/') else row['page'].split('/')[-1]
        shot = walk / row['screenshot']
        assert shot.resolve().parent == walk.resolve() and shot.suffix == '.png'
        by_name.setdefault(key, {})[str(row['width'])] = {
            'path': row['page'], 'file': row['screenshot'], 'state': row['status'],
            'text': row.get('renderedText', row['excerpt']),
        }
    assert set(NOTES) == set(by_name) and all(set(s) == {'320', '390'} for s in by_name.values())
    assets = {digest(p.read_bytes()): p.relative_to(APP).as_posix()
              for p in (APP / 'static/liyun').rglob('*') if p.suffix.lower() in ('.png', '.jpg', '.jpeg')}
    media = {}
    for el in doc.iterfind('.//{*}image'):
        binary = base64.b64decode(el.get(XLINK).split(',', 1)[1], validate=True)
        sha = digest(binary)
        assert sha in assets, el.get('id')
        media[el.get('id')] = dict(sha256=sha, path=assets[sha], size=len(binary),
                                   width=el.get('width'), height=el.get('height'))
    assert len(set(m['sha256'] for m in media.values())) == 41
    patterns = {'url(#' + el.get('id') + ')': media[el[0].get(XLINK)[1:]]['path']
                for el in doc.iterfind('.//{*}pattern')}
    frames = {}
    for group in doc[0].findall('{*}g'):
        name = read_label(group.get('id', ''))
        frame = group[0] if name == 'Group 2' else group
        label = read_label(frame.get('id'))
        if ' · ' not in label:
            assert name == '轮播页面假一赔十'
            continue
        title, key = label.split(' · ')
        right, top, left, bottom = map(int, re.match(r'M(\d+) (\d+)H(\d+)V(\d+)', frame[0].get('d')).groups())
        assert (right - left, bottom - top) == (390, 844)
        containers = [group]
        if key == 'specialties':
            containers.extend(g for g in doc[0].findall('{*}g') if read_label(g.get('id')) == '轮播页面假一赔十')
        texts = [''.join(node.itertext()).strip() for g in containers for node in g.iterfind('.//{*}text')]
        paths = [patterns[node.get('fill')] for g in containers for node in g.iter() if node.get('fill') in patterns]
        frames[key] = dict(title=title, frame=group.get('id'), box=[left, top, 390, 844], texts=texts, assets=paths)
    assert len(frames) == 37 and set(by_name) - set(frames) == {'work-merchant-apply'}
    outside = [''.join(n.itertext()) for n in doc[0].findall('{*}text')]
    assert sum(len(f['texts']) for f in frames.values()) + len(outside) == len(doc.findall('.//{*}text'))
    records = []
    for name, state in by_name.items():
        frame = frames.get(name, dict(title='商家入驻', texts=[], assets=[]))
        records.append({**frame, 'key': name, 'note': NOTES[name], 'cases': state})
    out.mkdir(exist_ok=True, parents=True)
    manifest = dict(board_sha256=digest(raw), media=media, pages=records, unbound=outside)
    (out / 'design-audit.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
    for row in records:
        for state in row['cases'].values():
            state['png'] = base64.b64encode((walk / state['file']).read_bytes()).decode()
    template = Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    content = template.replace('__BOARD__', base64.b64encode(raw).decode())
    content = content.replace('__PAGES__', json.dumps(records, ensure_ascii=False).replace('<', r'\u003c'))
    (out / 'design-review.html').write_text(content, encoding='utf8')
    print('PASS', len(frames), 'named frames,', len(media), 'exact source images,',
          sum(len(r['texts']) for r in records), 'assigned text layers,', len(outside), 'unbound,',
          len(results['cases']), 'UI checks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ['board', 'walk', 'out']:
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
