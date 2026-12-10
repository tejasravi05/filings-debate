"""Render a ruling as markdown, so the CLI, the UI and the README all agree."""
from __future__ import annotations

from .judge import Ruling, VERIFIED


def filing_url(ruling: Ruling) -> str:
    """EDGAR filing index for the 10-K these figures came from, if we know it."""
    if not (ruling.cik and ruling.accession):
        return ""
    cik = str(int(ruling.cik))
    accession = ruling.accession.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/"


def _case(ruling: Ruling, side: str, heading: str) -> list[str]:
    lines = [f"### {heading}", ""]
    verdicts = [v for v in ruling.verdicts if v.claim.side == side]
    if not verdicts:
        lines.append(f"_The {side} found nothing in the filings worth arguing._")
        lines.append("")
        return lines
    for verdict in verdicts:
        mark = "" if verdict.status == VERIFIED else f" **({verdict.status})**"
        lines.append(f"- {verdict.claim.text}{mark}")
    lines.append("")
    return lines


def to_markdown(ruling: Ruling) -> str:
    source = f"Fiscal year {ruling.period}"
    if ruling.filed:
        source += f", from the 10-K filed {ruling.filed}"
    lines = [f"# Filings debate: {ruling.company}", "", source + ".", ""]
    url = filing_url(ruling)
    if url:
        lines += [f"Source: {url}", ""]

    lines += _case(ruling, "bull", "The bull case")
    lines += _case(ruling, "bear", "The bear case")
    lines += [
        "### The judge",
        "",
        f"- Bull: **{ruling.bull_score:.1f}** points",
        f"- Bear: **{ruling.bear_score:.1f}** points",
        f"- Verdict: **{ruling.winner.upper()}**",
        "",
        ruling.summary(),
        "",
        "| Side | Claim | Filed value | Status | Points |",
        "| --- | --- | --- | --- | --- |",
    ]
    for verdict in ruling.verdicts:
        claim = verdict.claim
        short = claim.text if len(claim.text) <= 70 else claim.text[:67] + "..."
        shown = ruling.values.get(claim.metric_key, f"{claim.value:,.2f}")
        lines.append(f"| {claim.side} | {short} | {shown} | {verdict.status} | {verdict.points:+.1f} |")
    lines.append("")
    return "\n".join(lines)


def to_dict(ruling: Ruling) -> dict:
    return {
        "company": ruling.company,
        "period": ruling.period,
        "filed": ruling.filed,
        "source": filing_url(ruling),
        "bull_score": ruling.bull_score,
        "bear_score": ruling.bear_score,
        "winner": ruling.winner,
        "summary": ruling.summary(),
        "claims": [
            {
                "side": v.claim.side,
                "metric": v.claim.metric_key,
                "value": v.claim.value,
                "filed_value": ruling.values.get(v.claim.metric_key),
                "period": v.claim.period,
                "text": v.claim.text,
                "status": v.status,
                "points": v.points,
                "note": v.note,
            }
            for v in ruling.verdicts
        ],
    }
