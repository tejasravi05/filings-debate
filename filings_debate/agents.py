"""The two analysts.

Each side reads the same metric set and claims the strongest points it can
support. Every claim carries the metric it came from and the number, so the
judge can re-derive it instead of taking the prose on trust.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .metrics import Company, Metric


@dataclass(frozen=True)
class Claim:
    side: str          # "bull" or "bear"
    metric_key: str
    value: float       # the number as the agent states it
    period: str
    text: str
    tag: str


@dataclass(frozen=True)
class Rule:
    """When a metric is fair game for a side, and how that side puts it."""

    metric: str
    bull_when: Callable[[Company, Metric], bool]
    bear_when: Callable[[Company, Metric], bool]
    bull_text: Callable[[Company, Metric], str]
    bear_text: Callable[[Company, Metric], str]


def _from_to(company: Company, tail: str) -> str:
    """`from X% to Y%.` when both years are known, otherwise just a full stop."""
    prior, now = company.get("revenue_growth_prior"), company.get("revenue_growth")
    if prior is None or now is None:
        return "."
    return f": from {prior.value:.1f}%{tail}{now.value:.1f}%."


def _money(value: float) -> str:
    return f"${abs(value) / 1e9:,.1f}B"


def _debt_noun(metric) -> str:
    """The debt figure's own name, capitalised, for the start of a sentence."""
    noun = metric.noun or "long-term debt"
    return noun[:1].upper() + noun[1:]


def _rules() -> list[Rule]:
    return [
        Rule(
            "revenue_growth",
            bull_when=lambda c, m: m.value > 0,
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: (
                f"Revenue grew {m.value:.1f}% year over year to {c.get('revenue').formatted() if c.get('revenue') else 'a new high'} in FY{m.period}."
            ),
            bear_text=lambda c, m: (
                f"Revenue shrank {abs(m.value):.1f}% year over year in FY{m.period}, so the top line is moving backwards."
            ),
        ),
        Rule(
            "growth_acceleration",
            # growth can speed up while still shrinking; that is not a bull point
            bull_when=lambda c, m: m.value > 0 and (c.get("revenue_growth") or m).value > 0,
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: (
                f"Growth accelerated by {m.value:.1f} points"
                + _from_to(c, " to ")
            ),
            bear_text=lambda c, m: (
                f"Growth decelerated by {abs(m.value):.1f} points"
                + _from_to(c, f" in FY{m.period} to ")
            ),
        ),
        Rule(
            "operating_margin",
            bull_when=lambda c, m: m.value > 0,
            bear_when=lambda c, m: m.value <= 0,
            bull_text=lambda c, m: (
                f"Operating margin is {m.value:.1f}%, so roughly ${m.value:.0f} of every $100 of revenue reaches operating profit."
            ),
            bear_text=lambda c, m: (
                f"Operating margin is {m.value:.1f}%: the core business does not cover its own costs."
            ),
        ),
        Rule(
            "fcf_margin",
            bull_when=lambda c, m: m.value > 0,
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: (
                f"Free cash flow is {c.get('fcf').formatted() if c.get('fcf') else 'positive'}, "
                f"a {m.value:.1f}% margin on revenue. That is cash the company actually keeps."
            ),
            bear_text=lambda c, m: (
                f"Free cash flow margin is {m.value:.1f}%: after capital spending the business consumes cash."
            ),
        ),
        Rule(
            "net_cash",
            bull_when=lambda c, m: m.value > 0,
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: (
                f"Cash of {c.get('cash').formatted() if c.get('cash') else 'the balance'} outweighs {m.noun or 'long-term debt'}, "
                f"leaving {_money(m.value)} of net cash to fund the next move."
            ),
            bear_text=lambda c, m: (
                f"Net of cash, {m.noun or 'long-term debt'} is {_money(m.value)}. That is leverage, not a war chest."
            ),
        ),
        Rule(
            "eps_growth",
            # losing less money per share is not earnings growth
            bull_when=lambda c, m: m.value > 0 and (c.get("eps") is None or c.get("eps").value > 0),
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: (
                f"Diluted EPS grew {m.value:.1f}% year over year to "
                f"{c.get('eps').formatted() if c.get('eps') else 'a higher level'}."
            ),
            bear_text=lambda c, m: (
                f"Diluted EPS fell {abs(m.value):.1f}% year over year, so the per-share story is weaker than the headline."
            ),
        ),
        Rule(
            "share_dilution",
            bull_when=lambda c, m: m.value <= 0,
            bear_when=lambda c, m: m.value > 0,
            bull_text=lambda c, m: (
                f"The share count fell {abs(m.value):.1f}% year over year, so per-share numbers are being helped, not diluted."
            ),
            bear_text=lambda c, m: (
                f"The share count rose {m.value:.1f}% year over year: every per-share figure is being diluted."
            ),
        ),
        Rule(
            "eps",
            bull_when=lambda c, m: False,
            bear_when=lambda c, m: m.value < 0,
            bull_text=lambda c, m: "",
            bear_text=lambda c, m: (
                f"Diluted EPS is {m.formatted()}: the company loses money on every share it issues."
            ),
        ),
        Rule(
            "debt_to_equity",
            bull_when=lambda c, m: m.value < 0.6,
            bear_when=lambda c, m: m.value > 1.0,
            bull_text=lambda c, m: (
                f"{_debt_noun(m)} is {m.value:.2f}x equity, a conservative balance sheet for a company this size."
            ),
            bear_text=lambda c, m: (
                f"{_debt_noun(m)} is {m.value:.2f}x equity, so the balance sheet is doing part of the work."
            ),
        ),
    ]


def _claims(side: str, company: Company, rules: list[Rule]) -> list[Claim]:
    claims: list[Claim] = []
    for rule in rules:
        metric = company.get(rule.metric)
        if metric is None:
            continue
        wanted = rule.bull_when if side == "bull" else rule.bear_when
        if not wanted(company, metric):
            continue
        text = rule.bull_text(company, metric) if side == "bull" else rule.bear_text(company, metric)
        claims.append(Claim(side, metric.key, metric.value, metric.period, text, metric.tag))
    claims.sort(key=lambda claim: company.get(claim.metric_key).weight, reverse=True)
    return claims


def bull_case(company: Company) -> list[Claim]:
    return _claims("bull", company, _rules())


def bear_case(company: Company) -> list[Claim]:
    return _claims("bear", company, _rules())


def rules() -> list[Rule]:
    """The rule table, exposed so the judge can re-derive each metric's direction."""
    return _rules()
