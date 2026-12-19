"""Keep the continuous trial strict when the local metrics endpoint is incomplete."""
import unittest
from unittest.mock import patch

from soak_metrics import parse_metrics, monitored

SAMPLE = """
hikaricp_connections_active{pool="pool"} 4.0
hikaricp_connections_pending{pool="pool"} 0
hikaricp_connections_max{pool="pool"} 16
jvm_memory_used_bytes{area="heap",id="young"} 1048576
jvm_memory_used_bytes{area="heap",id="old"} 2.097152e+06
jvm_memory_used_bytes{area="nonheap",id="meta"} 4096
"""


class SoakMetricsTest(unittest.IsolatedAsyncioTestCase):
    def test_account_for_all_heap_areas(self):
        self.assertEqual(parse_metrics(SAMPLE), dict(active=4, pending=0, pool_max=16, heap_mib=3))

    def test_do_not_fill_missing_metrics_with_zero(self):
        with self.assertRaises(ValueError):
            parse_metrics(SAMPLE.replace("hikaricp_connections_pending", "other"))

    async def test_monitoring_error_preserves_business_results(self):
        async def exercise():
            return dict(requests=61400, seconds=180)
        with patch("soak_metrics.sample", side_effect=OSError()):
            result = await monitored(12345, exercise)
        self.assertEqual(result["requests"], 61400)
        self.assertFalse(result["monitoring"]["complete"])
        self.assertEqual(result["monitoring"]["failures"], ["OSError", "OSError"])
