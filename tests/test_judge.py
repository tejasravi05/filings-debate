import json
import pathlib
import unittest

from filings_debate import agents, judge, metrics, report
from filings_debate.agents import Claim

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "aapl_companyfacts.json"


class JudgeTests(unittest.TestCase):
    def setUp(self):
        self.company = metrics.build(json.loads(FIXTURE.read_text()), "AAPL")
        self.bull = agents.bull_case(self.company)
        self.bear = agents.bear_case(self.company)

    def test_honest_claims_are_verified(self):
        for claim in self.bull + self.bear:
            verdict = judge.judge_claim(claim, self.company)
            self.assertEqual(verdict.status, judge.VERIFIED, claim.text)
            self.assertGreater(verdict.points, 0)

    def test_a_padded_number_is_caught(self):
        real = self.company.get("revenue_growth").value
        claim = Claim("bull", "revenue_growth", real + 5.0, "2026", "Revenue grew a lot.", "tag")
        verdict = judge.judge_claim(claim, self.company)
        self.assertEqual(verdict.status, judge.MISQUOTED)
        self.assertLess(verdict.points, 0)

    def test_a_real_number_on_the_wrong_side_is_caught(self):
        metric = self.company.get("net_cash")
        self.assertLess(metric.value, 0)  # net debt, so this metric belongs to the bear
        claim = Claim("bull", "net_cash", metric.value, metric.period, "Look at all that cash.", "tag")
        verdict = judge.judge_claim(claim, self.company)
        self.assertEqual(verdict.status, judge.MISREAD)
        self.assertLess(verdict.points, 0)

    def test_a_metric_that_does_not_exist_is_unsupported(self):
        claim = Claim("bull", "magic_ebitda", 1.0, "2026", "Numbers.", "tag")
        verdict = judge.judge_claim(claim, self.company)
        self.assertEqual(verdict.status, judge.UNSUPPORTED)

    def test_rounding_within_tolerance_still_counts(self):
        real = self.company.get("operating_margin").value
        claim = Claim("bull", "operating_margin", round(real, 1), "2026", "Margin.", "tag")
        self.assertEqual(judge.judge_claim(claim, self.company).status, judge.VERIFIED)

    def test_decide_scores_each_side_and_names_a_winner(self):
        ruling = judge.decide(self.company, self.bull, self.bear)
        self.assertEqual(ruling.winner, "bull")
        self.assertGreater(ruling.bull_score, ruling.bear_score)
        self.assertIn("verified", ruling.summary())

    def test_a_clean_sweep_for_one_side_is_a_win(self):
        ruling = judge.decide(self.company, self.bull, [])
        self.assertEqual(ruling.winner, "bull")
        self.assertEqual(ruling.verified("bear"), (0, 0))

    def test_equal_scores_are_a_draw(self):
        # both metrics carry weight 2.0, so one verified claim each is a tie
        bull = [c for c in self.bull if c.metric_key == "revenue_growth"][0]
        bear = [c for c in self.bear if c.metric_key == "net_cash"][0]
        ruling = judge.decide(self.company, [bull], [bear])
        self.assertEqual(ruling.bull_score, ruling.bear_score)
        self.assertEqual(ruling.winner, "draw")
        self.assertIn("draw", ruling.summary())

    def test_report_contains_the_scoreboard(self):
        ruling = judge.decide(self.company, self.bull, self.bear)
        markdown = report.to_markdown(ruling)
        self.assertIn("The bull case", markdown)
        self.assertIn("The bear case", markdown)
        self.assertIn("| bull |", markdown)
        payload = report.to_dict(ruling)
        self.assertEqual(payload["winner"], "bull")
        self.assertTrue(payload["claims"])


if __name__ == "__main__":
    unittest.main()
