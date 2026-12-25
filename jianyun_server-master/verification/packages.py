"""Validate emitted Mini Program routes, referenced components and byte budgets offline."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / "liyun-miniapp"
WECHAT = SOURCE / "dist/build/mp-weixin"


def read(file):
    return json.loads(file.read_text(encoding="utf-8-sig"))


def verify(folder=WECHAT, write=True):
    folder = folder.resolve()
    config = read(folder / "app.json")
    source = read(SOURCE / "pages.json")
    routes = set(config["pages"])
    packages = config.get("subPackages", [])
    roots = [part["root"] for part in packages]
    for part in packages:
        routes.update(part["root"] + "/" + route for route in part["pages"])
    intended = {p["path"] for p in source["pages"]}
    for chunk in source.get("subPackages", []):
        intended.update(chunk["root"] + "/" + p["path"] for p in chunk["pages"])
    assert routes == intended, (routes - intended, intended - routes)
    assert len(routes) == len(config["pages"]) + sum(len(p["pages"]) for p in packages)
    assert {x["pagePath"] for x in config["tabBar"]["list"]}.issubset(set(config["pages"]))
    for tab in config["tabBar"]["list"]:
        for name in ("iconPath", "selectedIconPath"):
            assert (folder / tab[name]).is_file() and 0 < (folder / tab[name]).stat().st_size <= 40 * 1024, tab[name]
    local = list((SOURCE / "static/liyun/figma").glob("*.*"))
    assert len(local) == 7
    local.append(SOURCE / "static/ly-home/dragon.png")
    for original in local:
        packed = folder / original.relative_to(SOURCE)
        assert packed.is_file() and 0 < packed.stat().st_size <= original.stat().st_size, packed
    for filename in ("wechat-mini-code.png", "wechat-mini-code-white.png"):
        code = Path("pages/liyun-water/static/print") / filename
        assert (folder / code).read_bytes() == (SOURCE / code).read_bytes(), code
    manifest = read(folder.parent / "mp-media.json")
    public = manifest["origin"]
    meta = read(folder / "project.config.json")
    if folder == WECHAT.resolve():
        assert public == "https://liyunzp.ltd"
        assert public + "/mall-api" in (folder / "pages/mall-client.js").read_text(encoding="utf8")
        assert meta["setting"]["urlCheck"] is True
        assert re.fullmatch(r"wx[a-f0-9]{16}|touristappid", meta["appid"])
    else:
        assert public == "https://liyunzp.ltd" or (
            re.fullmatch(r"https://127\.0\.0\.1:\d{4,5}", public) and meta["appid"] == "touristappid"
        )
    media = manifest["files"]
    assert len(media) == len({item["path"] for item in media}) and len(media) >= 100
    for item in media:
        rel = Path(item["path"])
        assert not rel.is_absolute() and ".." not in rel.parts
        assert not (folder / rel).exists()
        source = SOURCE / rel
        assert source.stat().st_size == item["bytes"]
        assert hashlib.sha256(source.read_bytes()).hexdigest() == item["sha256"], rel
        site = SOURCE / "dist/build/h5" / rel
        assert site.is_file() and hashlib.sha256(site.read_bytes()).hexdigest() == item["sha256"], rel
    assert manifest["bytes"] == sum(item["bytes"] for item in media)
    assert public + "/static/liyun/" in (folder / "mock/catalog.js").read_text(encoding="utf8")
    assert public + "/static/liyun/reference-home/" in (folder / "pages/liyun-shop/home.js").read_text(encoding="utf8")
    assert all(
        "pages/liyun-work/" + p in routes
        for p in (
            "index",
            "customer",
            "delivery",
            "approval",
            "apply",
            "counter",
            "manage",
            "orders",
            "board",
            "route",
            "mine",
        )
    )

    def check(path):
        assert path.is_relative_to(folder) and path.is_file() and path.stat().st_size > 0, str(path)

    def group_of(file):
        entry = file.relative_to(folder).as_posix()
        return next((r for r in roots if entry.startswith(r + "/")), "main")

    # A require can only resolve synchronously inside its own package or the main
    # package. A previously visited page must never be a prerequisite for checkout.
    import_errors = []
    edges = Counter()

    def linked(owner, rel, extension, kind):
        child = ((folder / rel[1:]) if rel.startswith("/") else (owner.parent / rel)).resolve()
        if not child.suffix:
            child = child.with_suffix(extension)
        check(child)
        edges[kind] += 1
        if group_of(child) not in ("main", group_of(owner)):
            import_errors.append(f"{owner.relative_to(folder)} -> {child.relative_to(folder)}")

    for script in folder.rglob("*.js"):
        for match in re.finditer(r"""\brequire\(\s*(['"])([./][^'"]+)\1\s*\)""", script.read_text("utf8")):
            linked(script, match[2], ".js", "require")

    visited = set()

    def components(path):
        path = path.resolve()
        if path in visited:
            return
        visited.add(path)
        for extension in (".js", ".json", ".wxml"):
            check(path.parent / (path.name + extension))
        children = read(path.parent / (path.name + ".json")).get("usingComponents", {})
        for comp in children.values():
            if comp.startswith(("plugin://", "ext://")):
                continue
            linked(path, comp, ".json", "components")
            child = folder / comp[1:] if comp.startswith("/") else path.parent / comp
            components(child)

    for row in config["tabBar"]["list"]:
        for key in ("iconPath", "selectedIconPath"):
            check(folder / row[key])
    for route in routes:
        components(folder / route)
    assert min(edges["require"], edges["components"]) > 0
    assert not import_errors, "Cross-package dependencies:\n" + "\n".join(sorted(import_errors))
    print("PASS cold start dependencies:", dict(edges))
    # WXSS for components rejects tag names, IDs and attribute selectors, even
    # after Vue has appended its generated data-v class to a selector.
    invalid_styles = {}
    for component in visited - {folder / r for r in routes}:
        css = component.with_suffix(".wxss")
        if not css.is_file():
            continue
        text = re.sub(r"/\*.*?\*/", "", css.read_text("utf8"), flags=re.S)
        unsupported = []
        for selector in re.findall(r"(?:^|[{}])([^{}]+)(?=\{)", text):
            if selector.lstrip().startswith("@") or re.fullmatch(r"\s*(?:from|to|\d+%)\s*", selector):
                continue
            if re.search(r"(^|[\s,>+~])(?:[a-z]+|#[\w-]+)|\[", selector):
                unsupported.append(re.sub(r"\.data-v-[a-f0-9]+", "", selector))
        if unsupported:
            invalid_styles[component.name] = unsupported
    assert not invalid_styles, invalid_styles
    # These are in a subpackage. A successful main-package build alone cannot prove they shipped.
    work = folder / "pages/liyun-work"
    for part in ("WorkHero", "WorkNav", "ActorPicker", "StopActions", "DutyPanel", "RidePreview"):
        assert (work / part).resolve() in visited, f"Missing linked component {part}"
    for page in ("index", "mine", "route", "approval", "delivery", "apply", "orders", "counter", "board", "manage"):
        linked = read(work / (page + ".json"))["usingComponents"]
        assert linked.get("work-nav") == "./WorkNav", page
    for page in ("route", "delivery"):
        linked = read(work / (page + ".json"))["usingComponents"]
        assert linked.get("ride-preview") == "./RidePreview"
        assert linked.get("stop-actions") == "./StopActions"
    shared = folder / "pages/liyun-shared"
    for part in ("RouteSketch", "ShopSheet", "WaterQr"):
        assert (shared / part).resolve() in visited, part
    for owner in (work / "RidePreview", work / "route", folder / "pages/liyun-water/community", folder / "pages/liyun-water/workbench"):
        path = read(owner.with_suffix(".json"))["usingComponents"]["route-sketch"]
        assert (owner.parent / path).resolve() == (shared / "RouteSketch").resolve()
    for stem in ("RidePreview", "RouteSketch", "trip", "StopActions"):
        base = shared if stem in ("RouteSketch", "trip") else work
        source = (base / (stem + ".js")).read_text(encoding="utf8")
        assert all(token not in source for token in ("openLocation", "getLocation", "amap.com", "callnative="))
    assets = (folder / "common/assets.js").read_text(encoding="utf8")
    for art in ("rider.svg", "office.svg", "voucher.svg", "courier.svg", "neighborhood.svg"):
        group = "static/ly-map" if art in ("courier.svg", "neighborhood.svg") else "pages/liyun-work/static"
        dest = folder / group / art
        check(dest)
        assert "/" + group + "/" + art in assets
        assert dest.read_bytes() == (SOURCE / group / art).read_bytes(), art
    byte_count = Counter()
    for f in folder.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(folder).as_posix()
        if rel in ("project.config.json", "project.private.config.json"):
            continue
        assert f.suffix.lower() not in (".pem", ".key", ".sql", ".jar", ".env", ".zip", ".log")
        group = next((r for r in roots if rel.startswith(r + "/")), "main")
        byte_count[group] += f.stat().st_size
    for name, size in sorted(byte_count.items()):
        print(f"{name:<28} {size:10,d} B")
        assert size <= 2 * 1024 * 1024, f"{name} exceeds the per-package budget"
    report = {
        "pages": len(routes),
        "routes": sorted(routes),
        "components": len(visited) - len(routes),
        "groups": dict(sorted(byte_count.items())),
        "dependencies": dict(sorted(edges.items())),
        "total_bytes": sum(byte_count.values()),
        "external_files": len(media),
        "external_bytes": manifest["bytes"],
        "origin": public,
    }
    if write:
        dst = ROOT / "target/package-check.json"
        dst.parent.mkdir(exist_ok=True)
        dst.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PASS", len(routes), "pages and", report["components"], "components with local files")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=WECHAT)
    verify(parser.parse_args().dir)
