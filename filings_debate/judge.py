"""The judge.

It does not read the prose for quality. It takes every claim, finds the metric
it names, re-computes the number from the filings, and checks whether the side
that made the claim is actually the side that metric favours. Claims that do not
survive that check lose points, which is the whole point of having a judge.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .agents import Claim, rules
from .metrics import Company

RELATIVE_TOLERANCE = 0.005   # 0.5% of the stated figure
ABSOLUTE_FLOOR = 0.05        # and never tighter than this, for small numbers

VERIFIED = "verified"
MISQUOTED = "misquoted"
UNSUPPORTED = "unsupported"
MISREAD = "misread"


@dataclass
class ClaimVerdict:
    claim: Claim
    status: str
    points: float
    note: str


@dataclass
class Ruling:
    company: str
    period: str
    bull_score: float
    bear_score: float
    verdicts: list[ClaimVerdict]
    values: dict[str, str] = field(default_factory=dict)   # metric key -> formatted value
    filed: str = ""
    accession: str = ""
    cik: str = ""

    @property
    def winner(self) -> str:
        if self.bull_score == self.bear_score:
            return "draw"
        return "bull" if self.bull_score > self.bear_score else "bear"

    def verified(self, side: str) -> tuple[int, int]:
        side_verdicts = [v for v in self.verdicts if v.claim.side == side]
        return sum(1 for v in side_verdicts if v.status == VERIFIED), len(side_verdicts)

    def summary(self) -> str:
        bull_ok, bull_all = self.verified("bull")
        bear_ok, bear_all = self.verified("bear")
        if self.winner == "draw":
            head = "The judge calls it a draw"
        else:
            head = f"The judge rules for the {self.winner}"
        return (
            f"{head}: {self.bull_score:.1f} points to {self.bear_score:.1f}. "
            f"The bull verified {bull_ok} of {bull_all} claims, the bear {bear_ok} of {bear_all}."
        )


def _disposition(company: Company, metric_key: str) -> str | None:
    """Which side this metric belongs to, worked out from the rule table again."""
    metric = company.get(metric_key)
    if metric is None:
        return None
    for rule in rules():
        if rule.metric != metric_key:
            continue
        if rule.bull_when(company, metric):
            return "bull"
        if rule.bear_when(company, metric):
            return "bear"
        return None
    return None


def _number_matches(stated: float, actual: float) -> bool:
    return abs(stated - actual) <= max(ABSOLUTE_FLOOR, abs(actual) * RELATIVE_TOLERANCE)


def judge_claim(claim: Claim, company: Company) -> ClaimVerdict:
    metric = company.get(claim.metric_key)
    if metric is None:
        return ClaimVerdict(claim, UNSUPPORTED, -1.0, "no such metric in these filings")

    weight = metric.weight
    if not _number_matches(claim.value, metric.value):
        return ClaimVerdict(
            claim, MISQUOTED, -weight,
            f"the filing says {metric.formatted()} ({metric.period}), not the figure stated",
        )

    disposition = _disposition(company, claim.metric_key)
    if disposition is not None and disposition != claim.side:
        return ClaimVerdict(
            claim, MISREAD, -0.5 * weight,
            f"real number, wrong side: this metric favours the {disposition}",
        )

    return ClaimVerdict(claim, VERIFIED, weight, f"matches {metric.tag} for {metric.period}")


def decide(company: Company, bull: list[Claim], bear: list[Claim]) -> Ruling:
    verdicts = [judge_claim(claim, company) for claim in bull + bear]
    bull_score = sum(v.points for v in verdicts if v.claim.side == "bull")
    bear_score = sum(v.points for v in verdicts if v.claim.side == "bear")
    period = ""
    revenue = company.get("revenue")
    if revenue:
        period = revenue.period
    return Ruling(
        company=company.name,
        period=period,
        bull_score=round(bull_score, 2),
        bear_score=round(bear_score, 2),
        verdicts=verdicts,
        values={key: metric.formatted() for key, metric in company.metrics.items()},
        filed=company.filed,
        accession=company.accession,
        cik=company.cik,
    )
