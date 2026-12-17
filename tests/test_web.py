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


if __name__ == "__main__":
    unittest.main()
