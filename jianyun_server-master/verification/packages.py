"""Validate emitted Mini Program routes, referenced components and byte budgets offline."""

import argparse
import json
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
            child = folder / comp[1:] if comp.startswith("/") else path.parent / comp
            components(child)

    for row in config["tabBar"]["list"]:
        for key in ("iconPath", "selectedIconPath"):
            check(folder / row[key])
    for route in routes:
        components(folder / route)
    # These are in a subpackage. A successful main-package build alone cannot prove they shipped.
    work = folder / "pages/liyun-work"
    for part in ("WorkHero", "WorkNav", "ActorPicker", "StopActions", "DutyPanel", "RouteSketch", "RidePreview"):
        assert (work / part).resolve() in visited, f"Missing linked component {part}"
    for page in ("index", "mine", "route", "approval", "delivery", "apply", "orders", "counter", "board", "manage"):
        linked = read(work / (page + ".json"))["usingComponents"]
        assert linked.get("work-nav") == "./WorkNav", page
    for page in ("route", "delivery"):
        linked = read(work / (page + ".json"))["usingComponents"]
        assert linked.get("ride-preview") == "./RidePreview"
        assert linked.get("stop-actions") == "./StopActions"
    assert read(work / "RidePreview.json")["usingComponents"].get("route-sketch") == "./RouteSketch"
    assert read(work / "route.json")["usingComponents"].get("route-sketch") == "./RouteSketch"
    for stem in ("RidePreview", "RouteSketch", "trip", "StopActions"):
        source = (work / (stem + ".js")).read_text(encoding="utf8")
        assert all(token not in source for token in ("openLocation", "getLocation", "amap.com", "callnative="))
    assets = (folder / "common/assets.js").read_text(encoding="utf8")
    for art in ("rider.svg", "office.svg", "voucher.svg", "courier.svg", "neighborhood.svg"):
        dest = work / "static" / art
        check(dest)
        assert "/pages/liyun-work/static/" + art in assets
        assert dest.read_bytes() == (SOURCE / "pages/liyun-work/static" / art).read_bytes(), art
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
        "total_bytes": sum(byte_count.values()),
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
