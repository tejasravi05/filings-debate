"""The JSON the browser gets, tested without a server."""
import json
import pathlib
import unittest

from filings_debate import web

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "aapl_companyfacts.json"


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.data = web.payload_for_ticker("AAPL", str(FIXTURE))

    def test_every_field_the_page_reads_is_present(self):
        for key in ("company", "ticker", "period", "filed", "source", "winner", "summary",
                    "bull", "bear", "claims", "metrics"):
            self.assertIn(key, self.data)

    def test_cases_are_split_by_side_and_carry_their_score(self):
        self.assertEqual(self.data["bull"]["score"], self.data["bull_score"])
        self.assertTrue(self.data["bull"]["claims"])
        self.assertTrue(all(claim["side"] == "bull" for claim in self.data["bull"]["claims"]))
        self.assertTrue(all(claim["side"] == "bear" for claim in self.data["bear"]["claims"]))

    def test_metrics_say_which_year_they_came_from(self):
        self.assertTrue(self.data["metrics"])
        for metric in self.data["metrics"]:
            self.assertRegex(metric["period"], r"^\d{4}$")

    def test_metrics_keep_their_xbrl_tag(self):
        self.assertTrue(self.data["metrics"])
        for metric in self.data["metrics"]:
            self.assertTrue(metric["tag"])
            self.assertTrue(metric["value"])

    def test_the_payload_is_json_serialisable(self):
        json.dumps(self.data)

class PageCopyTests(unittest.TestCase):
    """The page translates the API's messages; keep it doing that."""

    def setUp(self):
        self.page = (pathlib.Path(__file__).resolve().parent.parent / "public" / "index.html").read_text()

    def test_the_page_explains_an_unknown_ticker_in_words(self):
        self.assertIn("not in the SEC ticker table", self.page)  # what the API says
        self.assertIn("ticker table has no", self.page)          # what the page says
        self.assertIn("explain(", self.page)

    def test_the_page_explains_a_company_without_an_annual_figure(self):
        self.assertIn("no annual revenue series", self.page)
        self.assertIn("nothing for the two sides to argue over", self.page)


if __name__ == "__main__":
    unittest.main()
