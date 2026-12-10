import json
import pathlib
import unittest

from filings_debate import metrics

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "aapl_companyfacts.json"


def load():
    return json.loads(FIXTURE.read_text())


class AnnualSeriesTests(unittest.TestCase):
    def test_keeps_only_full_year_10k_entries(self):
        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
            {"start": "2023-01-01", "end": "2023-12-31", "val": 100, "form": "10-K", "fp": "FY"},
            {"start": "2024-01-01", "end": "2024-03-31", "val": 40, "form": "10-Q", "fp": "Q1"},
            {"start": "2024-01-01", "end": "2024-12-31", "val": 120, "form": "10-K", "fp": "FY"},
        ]}}}}}
        series = metrics.annual_series(facts, "Revenues")
        self.assertEqual([row["val"] for row in series], [100, 120])

    def test_missing_tag_is_empty_not_an_error(self):
        self.assertEqual(metrics.annual_series({}, "Revenues"), [])


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.company = metrics.build(load(), "AAPL")

    def test_growth_is_computed_from_the_two_filed_years(self):
        facts = load()
        series = metrics.annual_series(facts, "RevenueFromContractWithCustomerExcludingAssessedTax")
        expected = (series[-1]["val"] - series[-2]["val"]) / abs(series[-2]["val"]) * 100
        self.assertAlmostEqual(self.company.get("revenue_growth").value, expected, places=6)

    def test_margins_are_ratios_of_the_same_year(self):
        revenue = self.company.get("revenue").value
        operating = self.company.get("operating_margin").value
        self.assertGreater(revenue, 0)
        self.assertGreater(operating, 0)
        self.assertLess(operating, 100)
        self.assertAlmostEqual(self.company.get("fcf").value / revenue * 100,
                               self.company.get("fcf_margin").value, places=6)

    def test_filing_provenance_is_recorded(self):
        self.assertTrue(self.company.filed)
        self.assertTrue(self.company.accession)
        self.assertEqual(self.company.cik, "320193")

    def test_net_cash_is_cash_minus_debt(self):
        company = self.company
        expected = company.get("cash").value
        net = company.get("net_cash").value
        self.assertLess(net, expected)  # Apple carries more long-term debt than cash

    def test_no_revenue_series_is_an_error(self):
        with self.assertRaises(ValueError):
            metrics.build({"facts": {"us-gaap": {}}}, "XXXX")


class FormattingTests(unittest.TestCase):
    def test_units_render_for_humans(self):
        metric = metrics.Metric("revenue", "Revenue", 478_800_000_000, metrics.USD, "2026", "tag")
        self.assertEqual(metric.formatted(), "$478.8B")
        pct = metrics.Metric("revenue_growth", "Growth", 15.06, "pct", "2026", "tag")
        self.assertEqual(pct.formatted(), "15.1%")
        ratio = metrics.Metric("debt_to_equity", "Leverage", 0.42, "ratio", "2026", "tag")
        self.assertEqual(ratio.formatted(), "0.42x")


if __name__ == "__main__":
    unittest.main()
