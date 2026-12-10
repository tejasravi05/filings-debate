"""Command line entry point: python -m filings_debate AAPL"""
from __future__ import annotations

import argparse
import json
import sys

from . import agents, edgar, judge, metrics, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="filings_debate", description=__doc__)
    parser.add_argument("ticker", help="stock ticker, e.g. AAPL")
    parser.add_argument("--fixture", help="read a saved companyfacts JSON instead of calling EDGAR")
    parser.add_argument("--json", action="store_true", help="print the ruling as JSON")
    args = parser.parse_args(argv)

    try:
        facts = edgar.load_offline(args.fixture) if args.fixture else edgar.company_facts(edgar.cik_for_ticker(args.ticker))
    except (edgar.EdgarError, OSError) as error:
        print(f"could not load filings: {error}", file=sys.stderr)
        return 1

    try:
        company = metrics.build(facts, args.ticker)
    except ValueError as error:
        print(f"could not build metrics: {error}", file=sys.stderr)
        return 1

    ruling = judge.decide(company, agents.bull_case(company), agents.bear_case(company))
    if args.json:
        print(json.dumps(report.to_dict(ruling), indent=2))
    else:
        print(report.to_markdown(ruling))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
