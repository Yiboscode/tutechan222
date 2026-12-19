"""Verify the optional settings cache using a disposable local Redis and the test JAR."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import time

import redis

from application import ROOT, application, verify_test_build
from localdb import free_port, isolated_directory, test_env

REPORT = ROOT / "target" / "redis-cache.json"
FIELD = "video_max_seconds"
PREFIX = "jianyun:settings:"


class LocalCache:
    """Spawn only a child process, on loopback, without persistence or any system service."""

    def __init__(self, base):
        self.base = Path(base)
        self.exe = Path(os.environ["REDIS_TEST_SERVER"]).resolve(strict=True)
        self.port = free_port()
        self.password = secrets.token_hex(24)
        self.proc = None
        (self.base / "fixture.conf").write_text(
            f"bind 127.0.0.1\nport {self.port}\nprotected-mode yes\n"
            f"requirepass {self.password}\n"
            'daemonize no\nsave ""\nappendonly no\nlogfile ""\n',
            encoding="ascii",
        )
        self.client = redis.Redis(host="127.0.0.1", port=self.port, password=self.password,
                                  decode_responses=True, socket_connect_timeout=1, socket_timeout=2,
                                  retry=redis.retry.Retry(redis.backoff.NoBackoff(), 0),
                                  protocol=2, health_check_interval=0)

    def start(self):
        assert self.proc is None
        with (self.base / "fixture.log").open("ab") as log:
            self.proc = subprocess.Popen([str(self.exe), "fixture.conf"], cwd=self.base, env=test_env(),
                                         stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Local Redis exited ({self.proc.returncode})")
            try:
                if self.client.ping():
                    assert self.client.dbsize() == 0
                    version = self.client.info("server")["redis_version"]
                    print("Temporary Redis", version, "ready", flush=True)
                    return version
            except (redis.ConnectionError, redis.TimeoutError):
                pass
            time.sleep(.15)
        raise TimeoutError("Local Redis startup")

    def stop(self):
        self.client.connection_pool.disconnect()
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(8)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(8)
            self.proc = None


@contextmanager
def cache_node():
    with isolated_directory() as folder:
        node = LocalCache(folder)
        try:
            yield node, node.start()
        finally:
            node.stop()


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    report = {"passed": False, "cleaned": False, "checks": [],
              "jar_sha256": hashlib.sha256(verify_test_build().read_bytes()).hexdigest()}
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf8")
    try:
        with cache_node() as (cache, version):
            report["redis"] = version
            with application(redis_port=cache.port, redis_password=cache.password, capacity=True) as api:
                assert api.origin == f"http://127.0.0.1:{api.port}"
                assert api.scalar("SELECT DATABASE()") == "mall_test"
                report["mysql"] = api.scalar("SELECT VERSION()")
                report["jar_sha256"] = hashlib.sha256((api.base / "mall.jar").read_bytes()).hexdigest()
                exercise(api, cache, report)
        report["cleaned"] = not api.base.exists() and not cache.base.exists()
        assert report["cleaned"]
        report["passed"] = True
    finally:
        REPORT.write_text(json.dumps(report, indent=2), encoding="utf8")
    print("Result", REPORT, flush=True)


def read_config(api):
    return api.call("/bootstrap")["config"]


def concurrent(api, expected, requests=1000, workers=32):
    def once(_):
        start = time.monotonic()
        assert read_config(api) == expected
        return (time.monotonic() - start) * 1000

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        times = sorted(pool.map(once, range(requests)))
    elapsed = time.monotonic() - start
    return {"workers": workers, "requests": requests, "errors": 0,
            "seconds": round(elapsed, 2), "rps": round(requests / elapsed, 2),
            "p95_ms": round(times[(requests * 95 - 1) // 100], 2),
            "p99_ms": round(times[(requests * 99 - 1) // 100], 2)}


def exercise(api, cache, report):
    r = cache.client

    def passed(message):
        api.passed(message)
        report["checks"].append(message)

    def counters():
        stats = r.info("stats")
        return stats["keyspace_hits"], stats["keyspace_misses"]

    def keys():
        return set(r.scan_iter(match=PREFIX + "*"))

    def update(value):
        result = api.call("/admin/settings", "demo_admin", {FIELD: value}, method="PATCH")
        assert result[FIELD] == value
        assert int(api.scalar("SELECT value FROM settings WHERE `key`=%s",
                              (FIELD,))) == value

    baseline = read_config(api)
    assert "session_seconds" not in baseline
    before = counters()
    assert read_config(api) == baseline
    hit, miss = counters()
    assert hit > before[0] and miss == before[1]
    original_keys = keys()
    assert original_keys
    passed("Redis GET hit confirmed on public bootstrap with the same response")

    # A cached old digest may still exist, but a committed change must pick a new key immediately.
    first = 117 if baseline[FIELD] != 117 else 118
    assert baseline["video_min_seconds"] < first
    update(first)
    expected = dict(baseline, **{FIELD: first})
    assert read_config(api) == expected
    new_keys = keys() - original_keys
    assert len(new_keys) == 1
    key = next(iter(new_keys))
    assert original_keys <= keys() and json.loads(r.get(key))[FIELD] == first
    report["ttl_ms"] = r.pttl(key)
    assert 270000 <= report["ttl_ms"] <= 300000
    passed("Committed setting supersedes old cached value; Redis TTL verified at five minutes")

    assert r.pexpire(key, 100)
    time.sleep(.25)
    assert not r.exists(key)
    before = counters()
    assert read_config(api) == expected
    assert counters()[1] > before[1] and 270000 <= r.pttl(key) <= 300000
    passed("Accelerated expiry causes a cache miss and refill with the database value")

    for damaged in ("invalid-json", "null", "{}"):
        r.set(key, damaged, ex=30)
        assert read_config(api) == expected
        assert json.loads(r.get(key))[FIELD] == first
    passed("Malformed, null and incomplete cached JSON replaced with the committed settings")

    before = counters()
    report["concurrent"] = concurrent(api, expected)
    hit, miss = counters()
    report["concurrent"].update(cache_hits=hit - before[0], cache_misses=miss - before[1])
    assert hit - before[0] >= 1000 and miss == before[1]
    print("Concurrent settings reads", report["concurrent"], flush=True)
    passed("1,000 HTTP reads on 32 workers all returned the current public configuration")

    cache.stop()
    start = time.monotonic()
    assert read_config(api) == expected
    report["first_offline_read_ms"] = round((time.monotonic() - start) * 1000, 2)
    update(119)
    offline = dict(expected, **{FIELD: 119})
    assert read_config(api) == offline
    report["offline"] = concurrent(api, offline, requests=24, workers=6)
    assert report["offline"]["p95_ms"] < 500 and report["offline"]["p99_ms"] < 1000, report["offline"]
    passed("Redis stopped: MySQL served bootstrap and an admin change, then 24 concurrent reads")

    assert cache.start() == report["redis"]
    deadline = time.monotonic() + 65
    recovered = time.monotonic()
    while time.monotonic() < deadline:
        assert read_config(api) == offline
        if keys():
            break
        time.sleep(.3)
    else:
        raise TimeoutError("Redis client did not reconnect")
    report["recovery_ms"] = round((time.monotonic() - recovered) * 1000, 2)
    before = counters()
    assert read_config(api) == offline
    assert counters()[0] > before[0]
    assert all(json.loads(r.get(k))[FIELD] == 119 for k in keys())
    passed("Redis restart: application reconnected without a restart and re-cached the offline change")


if __name__ == "__main__":
    main()
