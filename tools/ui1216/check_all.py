"""Capture only synthetic user journeys against a loopback H5 build, then check every saved image."""
import json
import os
import sys
import subprocess
import argparse
import time
import socket
import tempfile
import shutil
import urllib.request
from pathlib import Path
from PIL import Image,ImageStat
import gallery

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
APP=ROOT/'liyun-miniapp/dist/build/h5'


def main():
    # Serve the same preview entry as the public release, keeping normal builds unchanged.
    with tempfile.TemporaryDirectory(prefix="ly-preview-") as staging:
        site=Path(staging)/'public'
        assets=ROOT/'deploy/liyun'
        sys.path.insert(0,str(assets))
        from preview_assets import decorate, MOBILE
        shutil.copytree(APP,site)
        entry=site/'index.html'
        entry.write_bytes(decorate(MOBILE,entry.read_bytes(),site))
        for name in ['desktop.css','desktop.js']:
            shutil.copy2(assets/name,site/name)
        check(site)


def check(site):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenes",nargs="*")
    args=parser.parse_args()
    scenes=args.scenes or list(gallery.GROUPS)
    assert __debug__ and set(scenes).issubset(gallery.GROUPS)
    assert (APP/'index.html').is_file()
    with socket.socket() as temp:
        temp.bind(("127.0.0.1",0))
        port=temp.getsockname()[1]
    url="http://127.0.0.1:"+str(port)
    proc=subprocess.Popen([sys.executable,str(HERE/'serve.py'),str(site),str(port)])
    failed=[]
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(url,timeout=1) as response:
                    assert response.status==200 and b'id="app"' in response.read()
                    break
            except OSError:
                time.sleep(0.2)
        else: raise RuntimeError("Local H5 not ready")
        for scene in scenes:
            print("START",scene,flush=True)
            status=subprocess.run([sys.executable,'-u',str(HERE/(scene+'.py'))],
                cwd=ROOT,env=dict(os.environ,LY_PREVIEW=url),timeout=560)
            folder=HERE/'captures'/scene
            if status.returncode or not (folder/'manifest.json').is_file() or json.loads((folder/'issues.json').read_text('utf8')):
                failed.append(scene)
                print("FAILED",scene,flush=True)
                continue
            rows=json.loads((folder/'manifest.json').read_text('utf8'))
            assert rows
            for row in rows:
                with Image.open(folder/Path(row['file']).name) as picture:
                    small=picture.convert('RGB').resize((96,160))
                    assert max(ImageStat.Stat(small).stddev)>2, (scene,row['title'],'blank')
                    assert picture.width>=360 and picture.height>=300, row['title']
            print('PASS',scene,len(rows),flush=True)
    finally:
        proc.terminate()
        proc.wait(15)
    if failed: raise RuntimeError("Failed scenarios: "+", ".join(failed))
    if all((HERE/'captures'/g/'manifest.json').is_file() for g in gallery.GROUPS):
        gallery.build()


if __name__=='__main__': main()
