"""Build a self-contained mock H5 preview with desktop navigation and a phone QR."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import qrcode

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = ROOT / 'liyun-miniapp'


def build(folder):
    # The storefront uses history routing. Keep the preview's hash router isolated.
    work = folder / 'mini'
    shutil.copytree(APP, work, ignore=shutil.ignore_patterns(
        '.env*', 'dist', 'unpackage', 'node_modules', '.git', '.idea', '.vscode'))
    manifest = work / 'manifest.json'
    raw, count = re.subn(r'("mode"\s*:\s*)"history"', r'\1"hash"', manifest.read_text('utf8'))
    if count != 1:
        raise ValueError('Expected one history router in the H5 manifest')
    manifest.write_text(raw, 'utf8')
    npm = 'npm.cmd' if os.name == 'nt' else 'npm'
    env = {k: v for k, v in os.environ.items() if not k.startswith('SHOPRO_')}
    subprocess.run([npm, 'ci', '--prefer-offline', '--no-audit', '--no-fund'], cwd=work, env=env, check=True)
    subprocess.run([npm, 'run', 'build:h5'], cwd=work, env=env, check=True)
    return work / 'dist/build/h5'


def publish(source, dest, origin):
    html = (source / 'index.html').read_text('utf8')
    entry = re.search(r'<script type="module"[^>]*src="([^"]+)"', html)[1]
    css = re.findall(r'<link rel="stylesheet"[^>]*href="([^"]+)"', html)
    icon = re.search(r'<link rel="icon"[^>]+>', html)
    menu = (HERE / 'menu.json').read_text('utf8')
    shell = (HERE / 'desk.html').read_text('utf8')
    shell = shell.replace('__FAVICON__', icon[0] if icon else '')
    shell = shell.replace('__ENTRY__', entry).replace('__STYLE__', json.dumps(css))
    shell = shell.replace('__MENU__', menu)
    shutil.copytree(source, dest, dirs_exist_ok=True)
    ui = dest / 'ui'
    ui.mkdir(exist_ok=True)
    (ui / 'index.html').write_text(shell, 'utf8')
    qrcode.make(origin.rstrip('/') + '/ui/').save(ui / 'phone.png')
    print('Preview:', ui)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'output/preview/public')
    parser.add_argument('--origin', default='http://127.0.0.1:18618', help='Public origin for QR code')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        if args.origin not in ('https://liyunzp.ltd','http://127.0.0.1:18618'):
            raise ValueError('Only the preview and the registered host are supported')
        publish(build(Path(temp)), args.output, args.origin)
