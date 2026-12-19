"""Synchronized request diagnostics, without sockets, a JAR or MySQL."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import capacity


class SpikeStageTest(unittest.IsolatedAsyncioTestCase):
    async def test_trace_records_only_completed_stages_and_separates_reuse(self):
        trace = capacity.spike_trace()
        trace.freeze()
        rows = [{"started":1.1}, {"started":1.2}, {"started":1.3}]
        fresh, pooled, partial = (trace.trace_config_ctx(trace_request_ctx=r) for r in rows)
        with patch.object(capacity, "time") as clock:
            clock.perf_counter.side_effect = [1.11, 1.15, 1.16, 1.21, 1.24, 1.25, 1.31]
            await trace.on_connection_create_start.send(None, fresh, None)
            await trace.on_connection_create_end.send(None, fresh, None)
            await trace.on_request_headers_sent.send(None, fresh, None)
            await trace.on_connection_queued_start.send(None, pooled, None)
            await trace.on_connection_queued_end.send(None, pooled, None)
            await trace.on_connection_reuseconn.send(None, pooled, None)
            await trace.on_connection_create_start.send(None, partial, None)
            await trace.on_request_headers_sent.send(None, trace.trace_config_ctx(), None)
        summary = capacity.timing_breakdown(rows, 1.0)
        self.assertEqual(summary["new_connections"], 1)
        self.assertEqual(summary["reused_connections"], 1)
        self.assertEqual(summary["dispatch"]["p95_ms"], 300)
        self.assertEqual(summary["connector_wait"]["p95_ms"], 30)
        self.assertEqual(summary["tcp_connect"]["p95_ms"], 40)
        self.assertEqual(summary["tcp_connect"]["n"], 1)
        self.assertEqual(summary["time_to_send"]["p95_ms"], 60)
        self.assertEqual(summary["response_headers"], {"n":0})

    async def test_read_includes_dispatch_in_existing_latency_gate(self):
        app = Mock(port=1234, origin="http://127.0.0.1:1234")
        app.scalar.return_value = "mall_test"
        client = Mock()
        response = AsyncMock(status=200)
        response.json.return_value = {"data":{"items":[{},{}]}}
        client.get.return_value = response
        response.__aenter__.return_value = response
        with patch.object(capacity, "lock_metrics", return_value={}), patch.object(capacity, "time") as clock:
            clock.perf_counter.side_effect = [0, 1, 1.70, 1.71, 1.73, 1.74, 1.75]
            result = await capacity.synchronized_reads(app,client,1)
        self.assertTrue(result["consistent"])
        self.assertFalse(result["within_budget"])
        self.assertEqual(result["p95_ms"], 750)
        self.assertEqual(result["stages"]["dispatch"]["p95_ms"], 700)
        self.assertEqual(result["stages"]["response_body"]["p95_ms"], 20)
        self.assertEqual(result["stages"]["json_decode"]["p95_ms"], 10)
        self.assertFalse(result["java_handler"]["complete"])

    def test_only_current_batch_order_handlers_count(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "java.log"
            entry = b"mall_api method=POST route=/mall-api/orders status=200 duration_ms=15\n"
            log.write_bytes(entry + entry.replace(b"200 duration_ms=15", b"409 duration_ms=5")
                            + entry.replace(b"orders", b"orders/{id}/cancel"))
            report = capacity.order_durations(log, len(entry), 1)
            self.assertTrue(report["complete"])
            self.assertEqual(report["p95_ms"], 5)
            self.assertFalse(capacity.order_durations(log, len(entry), 2)["complete"])
            self.assertEqual(capacity.order_durations(log,None,1), {"n":0,"complete":False})

    async def test_stock_conflicts_count_and_cancellation_locks_are_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Mock(port=1234, origin="http://127.0.0.1:1234", base=Path(folder),
                       tokens={f"scale_{i}":"test" for i in range(5)})
            app.scalar.side_effect = ["mall_test",0,1,0]
            client = Mock()
            winner, sold_out = AsyncMock(status=200), AsyncMock(status=409)
            winner.__aenter__.return_value = winner
            sold_out.__aenter__.return_value = sold_out
            winner.json.return_value = {"data":{"orders":[{"id":"one"}]}}
            sold_out.json.return_value = {"error":{"code":"OUT_OF_STOCK"}}
            client.post.side_effect = [winner] + [sold_out] * 4
            counters = [{"waits":n,"time_max":n} for n in (3,10,12)]
            with patch.object(capacity, "lock_metrics", side_effect=counters), \
                    patch.dict("sys.modules", business=Mock()):
                result = await capacity.spike(app,client,5)
        self.assertTrue(result["consistent"])
        self.assertEqual(result["outcomes"],{"reserved":1,"409:OUT_OF_STOCK":4})
        self.assertEqual(result["submit_locks"],{"waits":7})
        self.assertEqual(result["cancel_locks"],{"waits":2})
        self.assertEqual(result["locks"],{"waits":9})
        self.assertEqual(result["stages"]["dispatch"]["n"],5)
        app.call.assert_called_once_with("/orders/one/cancel", "scale_0", {})
