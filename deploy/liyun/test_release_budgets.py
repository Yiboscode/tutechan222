"""A capacity run can reconcile inventory while missing its response-time targets."""
from contextlib import redirect_stdout
from io import StringIO
import unittest

from verify_release import measured_budgets, finish_run


class BudgetTest(unittest.TestCase):
    def test_early_city_stop_not_reported_as_an_overall_pass(self):
        samples = [{"users": n, "correct": True, "within_budget": n < 1000}
                   for n in (100, 500, 1000)]
        result = measured_budgets("cities", samples)
        self.assertEqual(result["measured"], 3)
        self.assertEqual(result["missed"], [{"users": 1000}])
        out = StringIO()
        with redirect_stdout(out):
            finish_run(["cities"], {"cities": result}, False)
        self.assertIn("MISSED", out.getvalue())
        self.assertNotIn("PASS", out.getvalue())
        with redirect_stdout(out), self.assertRaises(SystemExit):
            finish_run(["cities"], {"cities": result}, True)

    def test_independent_spike_series_and_no_sensitive_labels(self):
        good = {"batch": 100, "within_budget": True}
        bad = {"batch": 1000, "within_budget": False, "secrets": "never-export-this"}
        report = {"read": [good, bad, good], "campaign": [bad]}
        self.assertEqual(measured_budgets("spikes", report), {
            "measured": 4, "missed": [{"series": "read", "batch": 1000},
                                     {"series": "campaign", "batch": 1000}]})

    def test_all_pass_and_non_performance_checks(self):
        self.assertIsNone(measured_budgets("inbox", {"misc": []}))
        result = measured_budgets("regional", {"samples":[
            {"batch": 16, "group": "national", "within_budget": True}]})
        self.assertEqual(result, {"measured": 1, "missed": []})
        out = StringIO()
        with redirect_stdout(out):
            finish_run(["regional"], {"regional":result}, True)
        self.assertIn("PASS", out.getvalue())

    def test_missing_or_malformed_budget_does_not_pass(self):
        for g, value in [("cities", []), ("limits", {"dense": []}), ("capacity", [{}]),
                         ("capacity", [{"within_budget": "false"}]),
                         ("spikes", {"campaign": [{"within_budget": True}]})]:
            with self.subTest(g=g), self.assertRaises(ValueError):
                measured_budgets(g, value)


if __name__ == "__main__":
    unittest.main()
