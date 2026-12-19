"""Package and verify the public mock gallery. Stage outside public/, move view/ into it in BT."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile, ZipInfo, ZIP_STORED
import argparse
import json
import re
import time

HERE = Path(__file__).resolve().parent
PREFIX = "ly-web-1219/view/"
GALLERY = HERE.parents[1] / "output/preview/public/view"
MOCK = HERE.parents[1] / "tools/ui1216/captures"
GROUPS = "shop community tickets issue merchant business account work extra ecom buyer".split()


def entries(data):
    html = data.decode("utf8")
    assert "模拟数据" in html and 'href="/ui/"' in html and "演示" not in html
    assert not re.search(r"localhost|127\.0\.0\.1|https?://", html)
    rows = json.JSONDecoder().raw_decode(html.split("const rows=", 1)[1])[0]
    assert rows and all(len(r) == 5 and re.fullmatch(r"p/[a-f0-9]{20}\.webp", r[4]) for r in rows)
    assert f"{len(rows)} 张截图" in html and "37 个页面" in html
    print("Steps:", len(rows), "unique files:", len(set(r[4] for r in rows)), Counter(r[2] for r in rows))
    return rows


def bundle(target):
    from PIL import Image, ImageStat
    index = (GALLERY / "index.html").read_bytes()
    rows = entries(index)
    expected = []
    for key in GROUPS:
        base = MOCK / key
        assert not json.loads((base / "issues.json").read_text("utf8")), key
        shots = json.loads((base / "manifest.json").read_text("utf8"))
        assert shots, key
        for shot in shots:
            p = base / Path(shot["file"]).name
            expected.append("p/" + sha256(p.read_bytes()).hexdigest()[:20] + ".webp")
    assert expected == [r[4] for r in rows], "Regenerate gallery with current screenshots"
    target.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(target, "w", compression=ZIP_STORED) as z:
        for name in sorted(set(expected)) + ["index.html"]:
            data = (GALLERY / name).read_bytes()
            if name.endswith(".webp"):
                with Image.open(BytesIO(data)) as im:
                    assert im.format == "WEBP" and im.width >= 360 and im.height >= 300
                    assert max(ImageStat.Stat(im.convert("RGB").resize((96, 160))).stddev) > 2, name
            info = ZipInfo(PREFIX + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    with ZipFile(target) as z:
        assert z.testzip() is None and z.read(PREFIX+"index.html") == index
    print("PASS", target, target.stat().st_size, sha256(target.read_bytes()).hexdigest())


def verify(source, host, record):
    with ZipFile(source) as z:
        rows = entries(z.read(PREFIX+"index.html"))
        names = ["index.html"] + sorted(set(r[4] for r in rows))
        assert sorted(PREFIX+n for n in names) == sorted(z.namelist())
        want = {n: sha256(z.read(PREFIX+n)).digest() for n in names}
    start = time.monotonic()
    def check(name):
        url = "https://" + host + "/view/" + ("" if name == "index.html" else name)
        mime = "text/html" if name == "index.html" else "image/webp"
        for attempt in range(3):
            try:
                with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=25) as r:
                    assert r.status == 200 and r.url == url and r.headers.get_content_type() == mime, name
                    data = r.read()
                    assert sha256(data).digest() == want[name], name
                    return len(data), attempt
            except OSError:
                if attempt == 2: raise
                time.sleep(attempt+1)
    stats = [check(names[0])]
    with ThreadPoolExecutor(4) as pool:
        for row in pool.map(check, names[1:]):
            stats.append(row)
            if len(stats) % 100 == 0: print("Verified", len(stats), "/", len(names), flush=True)
    result = dict(host=host, steps=len(rows), images=len(stats)-1, bytes=sum(s[0] for s in stats),
                  retries=sum(s[1] for s in stats), seconds=round(time.monotonic()-start, 2),
                  sha256=sha256(source.read_bytes()).hexdigest(), index=want["index.html"].hex())
    if record: record.write_text(json.dumps(result, indent=2), encoding="utf8")
    print("PASS", result)


if __name__ == "__main__":
    if not __debug__: raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify", choices=("liyunzp.ltd", "www.liyunzp.ltd"))
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    if args.verify: verify(args.archive, args.verify, args.record)
    else: bundle(args.archive)
