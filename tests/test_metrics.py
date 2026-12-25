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


class TagSelectionTests(unittest.TestCase):
    """A company can stop using a tag; the report must not answer with the old one."""

    @staticmethod
    def _rows(pairs):
        return {"units": {"USD": [
            {"start": start, "end": end, "val": value, "form": "10-K", "fp": "FY"} for start, end, value in pairs
        ]}}

    def test_picks_the_tag_that_reaches_the_latest_year(self):
        facts = {"facts": {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": self._rows([
                ("2021-01-01", "2021-12-31", 100),
                ("2022-01-01", "2022-12-31", 110),
            ]),
            "Revenues": self._rows([
                ("2022-01-01", "2022-12-31", 110),
                ("2023-01-01", "2023-12-31", 150),
            ]),
        }}}
        tag, series = metrics.first_series(
            facts, ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]
        )
        self.assertEqual(tag, "Revenues")
        self.assertEqual(series[-1]["end"], "2023-12-31")

    def test_ties_keep_the_order_of_the_candidate_tags(self):
        rows = self._rows([("2023-01-01", "2023-12-31", 100)])
        facts = {"facts": {"us-gaap": {"Revenues": rows, "SalesRevenueNet": rows}}}
        tag, _ = metrics.first_series(facts, ["Revenues", "SalesRevenueNet"])
        self.assertEqual(tag, "Revenues")

    def test_build_reports_the_newest_year_not_the_first_matching_tag(self):
        facts = {"entityName": "Example Corp", "cik": 1, "facts": {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": self._rows([
                ("2021-01-01", "2021-12-31", 100),
                ("2022-01-01", "2022-12-31", 120),
            ]),
            "Revenues": self._rows([
                ("2022-01-01", "2022-12-31", 120),
                ("2023-01-01", "2023-12-31", 200),
            ]),
        }}}
        company = metrics.build(facts, "EX")
        self.assertEqual(company.get("revenue").period, "2023")
        self.assertEqual(company.get("revenue").value, 200)


class FormattingTests(unittest.TestCase):
    def test_units_render_for_humans(self):
        metric = metrics.Metric("revenue", "Revenue", 478_800_000_000, metrics.USD, "2026", "tag")
        self.assertEqual(metric.formatted(), "$478.8B")
        pct = metrics.Metric("revenue_growth", "Growth", 15.06, "pct", "2026", "tag")
        self.assertEqual(pct.formatted(), "15.1%")
        ratio = metrics.Metric("debt_to_equity", "Leverage", 0.42, "ratio", "2026", "tag")
        self.assertEqual(ratio.formatted(), "0.42x")

class DebtNamingTests(unittest.TestCase):
    """A company that only reports current debt must not be described as carrying
    long-term debt it never filed."""

    @staticmethod
    def _facts(debt_tag):
        def yearly(pairs):
            return {"units": {"USD": [
                {"start": start, "end": end, "val": value, "form": "10-K", "fp": "FY"}
                for start, end, value in pairs
            ]}}

        def instant(value):
            return {"units": {"USD": [
                {"end": "2023-12-31", "val": value, "form": "10-K", "fp": "FY"}
            ]}}

        return {"entityName": "Example Corp", "cik": 1, "facts": {"us-gaap": {
            "Revenues": yearly([("2022-01-01", "2022-12-31", 100), ("2023-01-01", "2023-12-31", 120)]),
            "CashAndCashEquivalentsAtCarryingValue": instant(80),
            "StockholdersEquity": instant(200),
            debt_tag: instant(50),
        }}}

    def test_current_debt_is_named_current_debt(self):
        company = metrics.build(self._facts("DebtCurrent"), "EX")
        self.assertEqual(company.get("debt_to_equity").label, "Current debt to equity")
        self.assertIn("current debt", company.get("net_cash").label)
        self.assertEqual(company.get("debt_to_equity").noun, "current debt")

    def test_long_term_debt_keeps_its_own_name(self):
        company = metrics.build(self._facts("LongTermDebtNoncurrent"), "EX")
        self.assertEqual(company.get("debt_to_equity").label, "Long-term debt to equity")
        self.assertEqual(company.get("debt_to_equity").noun, "long-term debt")


if __name__ == "__main__":
    unittest.main()
