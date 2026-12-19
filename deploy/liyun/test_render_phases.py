"""Regression checks for cold and connection-primed render measurements."""
import unittest

from verify_render import measure, prime_connection, render_summary


class Page:
    def __init__(self, status):
        self.status = status
        self.visits = []

    def goto(self, url, **opts):
        self.visits.append((url, opts))
        return self


class TestRender(unittest.TestCase):
    def test_warmup_checks_health_read_once(self):
        page = Page(200)
        prime_connection(page, "https://liyunzp.ltd")
        self.assertEqual(page.visits, [
            ("https://liyunzp.ltd/mall-api/health", {"wait_until": "load"})
        ])
        with self.assertRaises(AssertionError):
            prime_connection(Page(502), "https://liyunzp.ltd")

    def test_priming_requires_real_https_preview(self):
        # Loopback fixture is HTTP/1.0 and cannot represent a reused TLS session.
        with self.assertRaisesRegex(ValueError, "--public"):
            measure(None, None, prime=True)

    @staticmethod
    def sample(page, value):
        return dict(page=page, ttfb=value+2, fcp=value+3, lcp=value+4, cls=0,
                    images_ms=value+8, navigation=dict(dns=0, connect=0, tls=0,
                    beforeRequest=value, requestToFirstByte=2, firstByteToLcp=2, protocol="h2"))

    def test_percentile_is_per_page_and_per_metric(self):
        rows = [self.sample("home", n) for n in (20, 80, 10, 100)]
        rows.extend(self.sample("shop", n) for n in (5, 15, 45, 35))
        rows[0]["navigation"]["requestToFirstByte"] = 240
        summary = render_summary(rows, 4)
        self.assertEqual(summary["home"]["lcp"], 84)
        self.assertEqual(summary["shop"]["lcp"], 39)
        self.assertEqual(summary["home"]["beforeRequest"], 80)
        self.assertEqual(summary["home"]["requestToFirstByte"], 2)
        self.assertEqual(summary["shop"]["firstByteToLcp"], 2)

    def test_partial_samples_do_not_produce_a_result(self):
        with self.assertRaises(AssertionError):
            render_summary([self.sample("home", 1)]*4, 4)
        with self.assertRaises(AssertionError):
            render_summary([self.sample("shop", 1), self.sample("home", 1)], 4)


if __name__ == "__main__":
    unittest.main()
