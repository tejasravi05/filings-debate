import json
import pathlib
import unittest

from filings_debate import agents, metrics

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "aapl_companyfacts.json"


class CaseTests(unittest.TestCase):
    def setUp(self):
        self.company = metrics.build(json.loads(FIXTURE.read_text()), "AAPL")
        self.bull = agents.bull_case(self.company)
        self.bear = agents.bear_case(self.company)

    def test_both_sides_find_something_to_say(self):
        self.assertTrue(self.bull, "the bull should have claims on a profitable company")
        self.assertTrue(self.bear, "the bear should have at least the balance sheet")

    def test_agents_only_quote_numbers_from_the_metrics(self):
        for claim in self.bull + self.bear:
            metric = self.company.get(claim.metric_key)
            self.assertIsNotNone(metric, claim.metric_key)
            self.assertEqual(claim.value, metric.value)
            self.assertEqual(claim.period, metric.period)

    def test_no_metric_is_claimed_by_both_sides(self):
        bull_keys = {claim.metric_key for claim in self.bull}
        bear_keys = {claim.metric_key for claim in self.bear}
        self.assertEqual(bull_keys & bear_keys, set())

    def test_claims_are_ordered_by_weight(self):
        weights = [self.company.get(claim.metric_key).weight for claim in self.bull]
        self.assertEqual(weights, sorted(weights, reverse=True))

    def test_every_claim_has_a_sentence(self):
        for claim in self.bull + self.bear:
            self.assertGreater(len(claim.text), 20)
            self.assertNotIn("{", claim.text)


if __name__ == "__main__":
    unittest.main()


class SpinGuardTests(unittest.TestCase):
    """Cases where a real number would be misleading if the agent were allowed to use it."""

    def _company(self, **overrides):
        from filings_debate.metrics import Company, Metric
        company = Company(name="Test Co", ticker="TST")
        base = {
            "revenue": Metric("revenue", "Revenue", 100e9, metrics.USD, "2025", "tag", True, 1.0),
            "revenue_growth": Metric("revenue_growth", "Revenue growth", -0.5, "pct", "2025", "tag", True, 2.0),
            "eps": Metric("eps", "Diluted EPS", -0.06, metrics.PER_SHARE, "2025", "tag", True, 1.0),
            "eps_growth": Metric("eps_growth", "EPS growth", 98.6, "pct", "2025", "tag", True, 2.0),
            "growth_acceleration": Metric("growth_acceleration", "Acceleration", 1.6, "points", "2025", "tag", True, 1.5),
        }
        base.update(overrides)
        company.metrics = {k: v for k, v in base.items() if v is not None}
        return company

    def test_losing_less_per_share_is_not_claimed_as_growth(self):
        company = self._company()
        keys = {claim.metric_key for claim in agents.bull_case(company)}
        self.assertNotIn("eps_growth", keys)

    def test_a_negative_eps_is_a_bear_point(self):
        company = self._company()
        claims = {claim.metric_key: claim for claim in agents.bear_case(company)}
        self.assertIn("eps", claims)
        self.assertIn("loses money", claims["eps"].text)

    def test_accelerating_while_still_shrinking_is_not_a_bull_point(self):
        company = self._company()
        keys = {claim.metric_key for claim in agents.bull_case(company)}
        self.assertNotIn("growth_acceleration", keys)

    def test_acceleration_counts_once_growth_is_positive(self):
        company = self._company(
            revenue_growth=metrics.Metric("revenue_growth", "Revenue growth", 4.0, "pct", "2025", "tag", True, 2.0))
        keys = {claim.metric_key for claim in agents.bull_case(company)}
        self.assertIn("growth_acceleration", keys)
