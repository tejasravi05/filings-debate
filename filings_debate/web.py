"""The JSON payload the web front end reads.

Keeping this out of the HTTP handler means the shape can be tested without a
server, and the Streamlit page and the API agree on it.
"""
from __future__ import annotations

import os

from . import agents, edgar, judge, metrics, report


def payload(company: metrics.Company, ruling: judge.Ruling) -> dict:
    data = report.to_dict(ruling)
    data["ticker"] = company.ticker
    for side in ("bull", "bear"):
        data[side] = {
            "score": data[f"{side}_score"],
            "claims": [claim for claim in data["claims"] if claim["side"] == side],
        }
    data["metrics"] = [
        {
            "label": metric.label,
            "value": metric.formatted(),
            "tag": metric.tag,
            "weight": metric.weight,
            "period": metric.period,  # the fiscal year this number came from
        }
        for metric in company.metrics.values()
    ]
    return data


def payload_for_ticker(ticker: str, fixture: str | None = None) -> dict:
    """Run the whole debate for one ticker.

    ``FILINGS_DEBATE_FIXTURE`` switches it to a saved payload, which is how the
    tests and the offline demo run without touching the network.
    """
    fixture = fixture or os.environ.get("FILINGS_DEBATE_FIXTURE")
    facts = edgar.load_offline(fixture) if fixture else edgar.company_facts(edgar.cik_for_ticker(ticker))
    company = metrics.build(facts, ticker)
    ruling = judge.decide(company, agents.bull_case(company), agents.bear_case(company))
    return payload(company, ruling)
