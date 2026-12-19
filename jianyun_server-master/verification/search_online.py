"""End-to-end catalog acceptance, always on a new loopback ES + MySQL + test application.
Run with python verification/search_online.py [--online]. No external target or billing.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from contextlib import contextmanager
from urllib.parse import urlencode

import psutil
from application import application, ROOT, verify_test_build
from localdb import free_port, isolated_directory, test_env
from preview_stack import fetch_http

REPORT = ROOT / "target/search-online.json"


def wait_for(fn, seconds=180):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            result = fn()
            if result:
                return result
        except (TimeoutError, ConnectionError, OSError):
            pass
        time.sleep(.45)
    raise TimeoutError("Local check timed out: " + fn.__name__)


class LocalIndex:
    def __init__(self, base):
        self.base, self.port = base, free_port()
        home = Path(os.environ["ES_TEST_HOME"]).resolve(strict=True)
        self.exe = home / "bin" / ("elasticsearch.bat" if os.name == "nt" else "elasticsearch")
        self.conf = base / "config"
        self.conf.mkdir()
        for name in ("jvm.options", "log4j2.properties"):
            shutil.copyfile(home / "config" / name, self.conf / name)
        (self.conf / "jvm.options.d").mkdir()
        # This node is local to the synthetic fixture. Never copy the deployed config or data.
        config = {
            "cluster.name": "ly-r8-fixture", "node.name": "isolated-search",
            "network.host": "127.0.0.1", "http.port": self.port, "transport.port": 0,
            "discovery.type": "single-node", "xpack.security.enabled": False,
            "xpack.security.autoconfiguration.enabled": False, "xpack.ml.enabled": False,
            "ingest.geoip.downloader.enabled": False, "xpack.watcher.enabled": False,
            "path.data": (base / "data").as_posix(), "path.logs": (base / "logs").as_posix(),
        }
        (self.conf / "elasticsearch.yml").write_text(json.dumps(config), encoding="utf8")
        self.proc = None

    def get(self, path):
        status, data = fetch_http(self.port, path)
        return json.loads(data) if status == 200 else {}

    def start(self):
        env = test_env()
        env["ES_PATH_CONF"] = str(self.conf)
        env.pop("ES_JAVA_HOME", None)
        env["ES_JAVA_OPTS"] = "-Xms512m -Xmx512m -XX:ActiveProcessorCount=2"
        with (self.base / "console.log").open("ab") as out:
            self.proc = subprocess.Popen([str(self.exe)], cwd=self.base, env=env,
                                         stdout=out, stderr=out, stdin=subprocess.DEVNULL)
        def version():
            if self.proc.poll() is not None:
                raise RuntimeError((self.base / "console.log").read_text(encoding="utf8",errors="replace")[-1600:])
            return self.get("/").get("version", {}).get("number")
        value = wait_for(version)
        print("Local Elasticsearch", value, flush=True)
        return value

    def stop(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        # Only the process tree created by this test.
        own = psutil.Process(self.proc.pid)
        children = own.children(recursive=True)
        for child in reversed(children):
            try:
                child.terminate()
            except psutil.NoSuchProcess:
                pass
        if self.proc.poll() is None:
            self.proc.terminate()
        self.proc.wait(30)
        _, remaining = psutil.wait_procs(children, timeout=25)
        if remaining:
            raise RuntimeError("Local test node did not exit")


@contextmanager
def search_node():
    with isolated_directory() as folder:
        es = LocalIndex(Path(folder))
        try:
            yield es, es.start()
        finally:
            es.stop()


def metric(port, name, tag=""):
    status, data = fetch_http(port, "/actuator/prometheus")
    assert status == 200
    for line in data.decode().splitlines():
        if line.startswith("liyun_search_" + name + "{") and tag in line:
            return int(float(line.split("} ")[1].split()[0]))
    return 0


def changed(api, entity):
    # Reproduce the transactional catalog journal for synthetic rows created by this test.
    api.query("UPDATE ly_catalog_epoch SET revision=revision+1 WHERE id=1")
    api.query("INSERT INTO ly_catalog_change SELECT revision,%s FROM ly_catalog_epoch WHERE id=1", (entity,))


def search(api, es, stats, checks):
    def has_node_results():
        return metric(stats, "requests_total", 'engine="elasticsearch"')
    def check(term, expected, engine="elasticsearch", **filters):
        before = metric(stats, "requests_total", 'engine="' + engine + '"')
        page = api.call("/catalog/products?" + urlencode(dict(q=term, **filters)))
        assert page["total"] == len(expected) and [p["id"] for p in page["items"]] == expected, (term, page["total"])
        assert metric(stats, "requests_total", 'engine="' + engine + '"') > before, (term, engine)
        return page
    wait_for(lambda: metric(stats, "ready"))
    check("莓茶", [api.goods])
    check("莓茶", [], city_id="other_city")
    check("莓茶", [], category="不存在")
    check("百花蜜", [api.other])
    checks.append("full index, keyword, city and category")
    def edit(name, state):
        old = metric(stats, "indexed_total", 'mode="incremental"')
        api.db.begin()
        api.query("UPDATE products SET name=%s,status=%s WHERE id=%s", (name, state, api.goods))
        changed(api, api.goods)
        api.db.commit()
        # This request must see committed state even before the next index refresh.
        assert api.call("/catalog/products?" + urlencode(dict(q="莓茶")))["total"] == int(state == "approved")
        wait_for(lambda: metric(stats, "indexed_total", 'mode="incremental"') > old)
    edit("莓茶 100%_试样*?!", "approved")
    for term in ["100%", "_试", "*?", "?!", "100%_试样*?!"]:
        check(term, [api.goods])
    check("100X", [])
    edit("莓茶 100%_试样*?!", "pending")
    check("莓茶", [])
    edit("张家界莓茶 · 春芽", "approved")
    check("莓茶", [api.goods])
    checks.append("incremental edit, literal symbols, unpublish, republish")
    es.stop()
    check("莓茶", [api.goods], "mysql")
    check("%", [], "mysql")
    check("_", [], "mysql")
    wait_for(lambda: not metric(stats, "ready"), 20)
    es.start()
    wait_for(lambda: metric(stats, "ready"))
    check("莓茶", [api.goods])
    assert has_node_results() > 0
    checks.append("real node stop, MySQL fallback, restart and recovery")
    print("PASS", checks, flush=True)


def main():
    if not __debug__:
        raise RuntimeError("Requires assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--online", action="store_true")
    cli.add_argument("--pace", type=int, choices=(40,60,90), default=40, help="Seconds per 20,000 actions")
    cli.add_argument("--compare", action="store_true", help="After the primary pace, retest at 40s on the same fixture")
    cli.add_argument("--warmup", action="store_true", help="Prime the read paths before starting all three measured waves")
    cli.add_argument("--soak-rounds", type=int, choices=range(1, 11), default=1,
                     help="Repeat all three waves with the same sessions, collecting pool and heap samples")
    args = cli.parse_args()
    if args.soak_rounds > 1 and (not args.online or args.compare):
        cli.error("--soak-rounds requires --online and cannot be combined with --compare")
    output = REPORT if args.soak_rounds == 1 else REPORT.with_name("online-soak.json")
    if args.compare and (not args.online or args.pace <= 40):
        cli.error("--compare requires --online --pace 60 or 90")
    report = dict(checks=[], passed=False, cleaned=False, sha256=hashlib.sha256(verify_test_build().read_bytes()).hexdigest())
    def save():
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    save()
    with search_node() as (es, version):
        report["elasticsearch"] = version
        stats = free_port()
        with application(metrics_port=stats, search_port=es.port, capacity=True) as api:
            assert api.origin == f"http://127.0.0.1:{api.port}" and api.scalar("SELECT DATABASE()")=="mall_test"
            report["mysql"] = api.scalar("SELECT VERSION()")
            search(api, es, stats, report["checks"])
            save()
            if args.online:
                from online_cohort import prepare, exercise, warmup
                old = metric(stats, "indexed_total", 'mode="full"')
                prepare(api)
                api.db.begin()
                changed(api, "*")
                api.db.commit()
                wait_for(lambda: metric(stats, "indexed_total", 'mode="full"') > old, 300)
                term = "/catalog/products?q=" + urlencode({"q":"地方特产"})[2:]
                for filters, total in [("",80190), ("&city_id=region99",0), ("&city_id=region13&category=type0",81)]:
                    before = metric(stats, "requests_total", 'engine="elasticsearch"')
                    result = api.call(term+filters)
                    assert result["total"] == total, (filters, result["total"])
                    assert metric(stats, "requests_total", 'engine="elasticsearch"') > before
                assert api.call(term+"&page=2")["items"][0]["id"]=="regional_seller022_89"
                assert api.call(term+"&page=501")["total"]==80190
                report["checks"].append("100k products, 99 active cities, sellers, filters, stable order, deep paging")
                if args.warmup:
                    report["warmup"] = asyncio.run(warmup(api))
                    save()
                schedule = [("online",args.pace)] + ([("comparison",40)] if args.compare else [])
                if args.soak_rounds > 1:
                    from soak_metrics import monitored
                    schedule.extend((f"round_{i}",args.pace) for i in range(2, args.soak_rounds + 1))
                    report["soak_rounds"] = args.soak_rounds
                for label, pace in schedule:
                    before = metric(stats, "requests_total", 'engine="elasticsearch"')
                    if args.soak_rounds > 1:
                        trial = asyncio.run(monitored(stats, lambda: exercise(api, pace)))
                    else:
                        trial = asyncio.run(exercise(api,pace))
                    trial["es_requests"] = metric(stats, "requests_total", 'engine="elasticsearch"') - before
                    trial["passed"] = trial["within_budget"] and trial["es_requests"] == trial["calls"].get("search",{}).get("n") == 2000
                    if args.soak_rounds > 1:
                        trial["passed"] = trial["passed"] and trial["monitoring"]["complete"]
                    report[label] = trial
                    save()
                    if not trial["consistent"] or trial["errors"]:
                        break
            api_dir, es_dir = api.base, es.base
    report["cleaned"] = not api_dir.exists() and not es_dir.exists()
    online = report.get("online")
    report["passed"] = report["cleaned"] and (not args.online or
        online["passed"] and all(report.get(k, {}).get("passed",False) for k, _ in schedule))
    save()
    print("Result", output, "passed", report["passed"], flush=True)
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
