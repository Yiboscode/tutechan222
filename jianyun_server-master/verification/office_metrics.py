"""Aggregate Micrometer counters from a test server's loopback management port."""
import http.client
import math
import re

TIMERS = {
    "acquire": "hikaricp_connections_acquire_seconds",
    "hold": "hikaricp_connections_usage_seconds",
    "http": "http_server_requests_seconds",
}
ALLOWED = {key + suffix for key in TIMERS.values() for suffix in ("_count", "_sum")}
ALLOWED.update(("hikaricp_connections_max", "hikaricp_connections_timeout_total",
                "jvm_gc_pause_seconds_sum"))
SAMPLE = re.compile(r"^(\w+)(?:\{.*\})?\s+([0-9eE.+-]+)(?:\s+\d+)?$")


def pool_size(environ):
    size = environ.get("LIYUN_VERIFY_POOL_SIZE")
    if size is None:
        return None
    if size not in ("8", "16", "24", "32"):
        raise ValueError("Unsupported local connection pool size")
    return int(size)


def read_counters(text):
    result = {}
    for line in text.splitlines():
        match = SAMPLE.fullmatch(line)
        if match and match[1] in ALLOWED:
            value = float(match[2])
            if not math.isfinite(value) or value < 0:
                raise ValueError("Invalid pool metric")
            result[match[1]] = result.get(match[1], 0.0) + value
    return result


def snapshot(port):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid local metrics port")
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        client.request("GET", "/actuator/prometheus", headers={"Accept": "text/plain"})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError("Local management endpoint unavailable")
        body = response.read(4 * 1024 * 1024 + 1)
        if len(body) > 4 * 1024 * 1024:
            raise RuntimeError("Local metrics response too large")
        return read_counters(body.decode("utf8"))
    finally:
        client.close()


def pool_delta(before, after, expected_size, seconds):
    def difference(key):
        if key not in before or key not in after or after[key] < before[key]:
            raise ValueError("Missing or reset timer " + key)
        return after[key] - before[key]

    if seconds <= 0 or any(sample.get("hikaricp_connections_max") != expected_size
                           for sample in (before, after)):
        raise ValueError("Unexpected Hikari connection limit or duration")
    result = {"maximum_pool": expected_size,
              "timeouts": int(difference("hikaricp_connections_timeout_total"))}
    for name, prefix in TIMERS.items():
        count = int(difference(prefix + "_count"))
        if count <= 0:
            raise ValueError("No observations for " + name)
        elapsed = difference(prefix + "_sum")
        result[name] = {"count": count, "seconds": round(elapsed, 4),
                        "mean_ms": round(1000 * elapsed / count, 3)}
        if name == "hold":
            # Completed holds only. This is not an instantaneous high-water mark.
            result["avg_busy"] = round(elapsed / seconds, 2)
    if "jvm_gc_pause_seconds_sum" in before and "jvm_gc_pause_seconds_sum" in after:
        result["gc_pause_ms"] = round(1000 * difference("jvm_gc_pause_seconds_sum"), 2)
    return result
