"""Build a mobile-only delta and a local, merged site for exercising a preview upgrade."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from preview_assets import decorate, MOBILE
from ui_delta import BASE, MANIFEST, WEB, entries


def put(archive, name, content):
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    archive.writestr(info, content, compress_type=ZIP_DEFLATED)


def build(base, mobile, delta, test_site, installer=None):
    if any(path.exists() for path in (delta, test_site)) or delta.resolve() == test_site.resolve():
        raise FileExistsError("Use separate, fresh targets")
    files = {}
    with ZipFile(base) as old:
        for name in entries(old):
            if name.startswith(WEB):
                files[name[len(WEB):]] = old.read(name)
    before = {name: sha256(data).hexdigest() for name, data in files.items()}
    for name in ("index.html", "mall/index.html", "ui/index.html", "desktop.js", "desktop.css"):
        if not files.get(name):
            raise ValueError("Missing baseline " + name)
    for name in ("desktop.js", "desktop.css"):
        if files[name] != Path(__file__).with_name(name).read_bytes():
            raise ValueError("Desktop preview changed, use a separate review for " + name)

    changes = {}
    for path in sorted(mobile.rglob("*")):
        if not path.is_file():
            continue
        key = path.relative_to(mobile).as_posix()
        if (not path.resolve().is_relative_to(mobile.resolve()) or
                any(part.startswith(".") for part in Path(key).parts) or
                (key != "index.html" and not key.startswith(("assets/", "static/", "pages/", "uni_modules/"))) or
                path.suffix.lower() not in {".html", ".jpg", ".jpeg", ".png", ".svg", ".webp", ".mp4",
                                            ".json", ".js", ".css", ".ttf", ".woff", ".woff2", ".ico"}):
            raise ValueError("Unexpected H5 file " + key)
        data = path.read_bytes()
        if key == "index.html":
            data = decorate(MOBILE, data, mobile)
        if files.get(key) == data:
            continue
        if key in files and key.startswith("assets/"):
            raise ValueError("Versioned asset collision " + key)
        files[key] = data
        changes[key] = sha256(data).hexdigest()
    if "index.html" not in changes or not all(bit in files["index.html"].decode() for bit in
            ("__LIYUN_OFFLINE_PREVIEW__ = true", "湘ICP备2026063227号-1", "preview-desktop")):
        raise ValueError("Missing preview guards or filing link")
    with ZipFile(delta, "x") as package:
        if installer:
            put(package, "__main__.py", installer.read_bytes())
        for key in sorted(changes):
            put(package, "public/" + key, files[key])
        put(package, "plan.json", json.dumps({"before": before, "changes": changes}, sort_keys=True).encode())
    with ZipFile(test_site, "x") as site:
        lines = []
        for key, data in sorted(files.items()):
            put(site, WEB + key, data)
            lines.append(sha256(data).hexdigest() + "  " + WEB[len(BASE):] + key)
        put(site, MANIFEST, ("\n".join(lines) + "\n").encode())
    with ZipFile(test_site) as site:
        entries(site)
    print(len(before), "original files,", len(changes), "changes,", len(files), "merged files")
    print("SHA256", sha256(delta.read_bytes()).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("base", "mobile", "delta", "test_site"):
        cli.add_argument(arg, type=Path)
    cli.add_argument("--installer", type=Path,
                     help="Optional site-specific installer kept outside the repository")
    args = cli.parse_args()
    build(**vars(args))
