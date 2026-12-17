"""Create a gallery from local mock UI captures. Keep private browser data out of the output."""
from pathlib import Path
import hashlib
import json

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / 'output/preview/public/view'
GROUPS = {
    'shop': '商城与订单', 'community': '社区订水', 'tickets': '水票水卡',
    'issue': '发放与核销', 'merchant': '商户入驻', 'business': '商家经营',
    'account': '会员与推广', 'work': '办公与配送', 'extra': '岗位与履约',
    'ecom': '岗位与履约', 'buyer': '岗位与履约',
}


def build():
    (OUT / 'p').mkdir(parents=True, exist_ok=True)
    rows, routes = [], set()
    for key, section in GROUPS.items():
        folder = HERE / 'captures' / key
        manifest = folder / 'manifest.json'
        if not manifest.exists():
            continue
        if json.loads((folder / 'issues.json').read_text('utf8')):
            raise ValueError(f'Check {folder}/issues.json before publishing')
        for item in json.loads(manifest.read_text('utf8')):
            source = folder / Path(item['file']).name
            digest = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
            target = f'p/{digest}.webp'
            with Image.open(source) as image:
                image.save(OUT / target, quality=90)
            routes.add(item['url'].split('?')[0].rstrip('/') or '/pages/liyun-shop/home')
            rows.append([section, item['group'], item['kind'], item['title'], target])
    if not rows:
        raise ValueError('Run at least one capture script first')
    data = json.dumps(rows, ensure_ascii=False).replace('</', '<\\/')
    html = (HERE / 'gallery.html').read_text('utf8')
    html = html.replace('__PAGES__', str(len(routes))).replace('__COUNT__', str(len(rows)))
    (OUT / 'index.html').write_text(html.replace('__DATA__', data), 'utf8')
    print(f'{len(rows)} images in {OUT}')


if __name__ == '__main__':
    build()
