"""Only extract aggregate timing counters for a disposable office database."""
import unittest
from unittest.mock import patch

from office_metrics import read_counters, pool_delta, pool_size, snapshot


def sample(count, sec, label="fixture"):
    return f"""
# HELP hikaricp_connections_max Max
hikaricp_connections_max{{pool="{label}"}} 16.0
hikaricp_connections_acquire_seconds_sum{{pool="{label}"}} {sec}
hikaricp_connections_acquire_seconds_count{{pool="{label}"}} {count}
hikaricp_connections_usage_seconds_sum{{pool="{label}"}} {sec*3}
hikaricp_connections_usage_seconds_count{{pool="{label}"}} {count}
hikaricp_connections_timeout_total{{pool="{label}"}} 0
http_server_requests_seconds_sum{{uri="a"}} {sec}
http_server_requests_seconds_sum{{uri="b"}} {sec*2}
http_server_requests_seconds_count{{uri="a"}} {count}
http_server_requests_seconds_count{{uri="b"}} {count*2}
http_server_requests_seconds_bucket{{le="0.5"}} 556
jvm_gc_pause_seconds_sum{{cause="a"}} 2e-03
unrelated_debug_line{{secret="not a metric"}} 42
"""


class OfficeMetricsTest(unittest.TestCase):
    def test_only_numeric_options_in_local_fixture(self):
        self.assertEqual(pool_size({}), None)
        for size in (8, 16, 24, 32):
            self.assertEqual(pool_size({"LIYUN_VERIFY_POOL_SIZE": str(size)}), size)
        for raw in ("0", "100", "-1", "16;1", "16 ", "08", "1.6e1"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                pool_size({"LIYUN_VERIFY_POOL_SIZE": raw})

    def test_counters_only_and_sum_across_labels(self):
        values = read_counters(sample(3, 0.5, "confidential"))
        self.assertEqual(values["http_server_requests_seconds_sum"], 1.5)
        self.assertEqual(values["jvm_gc_pause_seconds_sum"], 0.002)
        self.assertNotIn("confidential", repr(values))
        self.assertNotIn("bucket", repr(values))
        self.assertNotIn("unrelated", repr(values))

    def test_acquire_and_hold_deltas_not_lifetime(self):
        a = read_counters(sample(3, 0.5))
        b = read_counters(sample(13, 0.75))
        change = pool_delta(a, b, 16, 2.5)
        self.assertEqual(change["acquire"]["mean_ms"], 25)
        self.assertEqual(change["hold"]["mean_ms"], 75)
        self.assertEqual(change["acquire"]["count"], 10)
        self.assertEqual(change["http"]["count"], 30)
        self.assertEqual(change["avg_busy"], 0.3)
        self.assertEqual(change["timeouts"], 0)
        self.assertEqual(change["maximum_pool"], 16)
        for args in [(b, a, 16), (a, b, 8), (a, a, 16), (a, {}, 16)]:
            with self.assertRaises(ValueError):
                pool_delta(*args, 2.5)

    def test_loopback_only(self):
        with patch("office_metrics.http.client.HTTPConnection") as client:
            raw = client.return_value.getresponse.return_value
            raw.status = 200
            raw.read.return_value = sample(3, 0.5).encode()
            self.assertEqual(snapshot(19081)["hikaricp_connections_max"], 16)
            client.assert_called_once_with("127.0.0.1", 19081, timeout=8)
            client.return_value.close.assert_called_once()
            with self.assertRaises(ValueError):
                snapshot("example.net:2222")
            self.assertEqual(client.call_count, 1)
            raw.status = 502
            with self.assertRaises(RuntimeError):
                snapshot(19083)


if __name__ == "__main__":
    unittest.main()
