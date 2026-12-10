"""Streamlit front end: pick a ticker, watch two analysts argue, read the judge.

    streamlit run app.py
"""
from __future__ import annotations

import os

import streamlit as st

from filings_debate import agents, edgar, judge, metrics, report

st.set_page_config(page_title="Filings Debate", page_icon="⚖️", layout="wide")


@st.cache_data(ttl=60 * 60, show_spinner=False)
def load_facts(ticker: str, fixture: str) -> dict:
    if fixture:
        return edgar.load_offline(fixture)
    return edgar.company_facts(edgar.cik_for_ticker(ticker))


def run_debate(ticker: str, fixture: str):
    company = metrics.build(load_facts(ticker, fixture), ticker)
    ruling = judge.decide(company, agents.bull_case(company), agents.bear_case(company))
    return company, ruling


st.title("Filings Debate")
st.caption(
    "Two analysts argue one company from its own 10-K. A third re-derives every number "
    "and decides who argued better. No API key, no forecast: the only inputs are the figures the company filed."
)

with st.form("ticker_form"):
    ticker = st.text_input("Ticker", value="AAPL", help="Any US ticker in the SEC company table, e.g. AAPL, MSFT, INTC").strip().upper()
    submitted = st.form_submit_button("Run the debate", type="primary")

if submitted and ticker:
    fixture = os.environ.get("FILINGS_DEBATE_FIXTURE", "")
    try:
        with st.spinner(f"Reading {ticker}'s filings from EDGAR..."):
            company, ruling = run_debate(ticker, fixture)
    except (edgar.EdgarError, ValueError) as error:
        st.error(f"Could not run {ticker}: {error}")
        st.stop()

    st.subheader(ruling.company)
    subtitle = f"Fiscal year {ruling.period}"
    if ruling.filed:
        subtitle += f", from the 10-K filed {ruling.filed}"
    st.write(subtitle)

    left, right = st.columns(2)
    for column, side, heading in ((left, "bull", "The bull case"), (right, "bear", "The bear case")):
        with column:
            st.markdown(f"#### {heading}")
            claims = [v for v in ruling.verdicts if v.claim.side == side]
            if not claims:
                st.info(f"The {side} found nothing in these filings worth arguing.")
            for verdict in claims:
                st.markdown(f"- {verdict.claim.text}")
                if verdict.status != judge.VERIFIED:
                    st.caption(f"{verdict.status}: {verdict.note}")

    st.divider()
    st.markdown("#### The judge")
    score_left, score_right, verdict_column = st.columns(3)
    score_left.metric("Bull", f"{ruling.bull_score:.1f} pts")
    score_right.metric("Bear", f"{ruling.bear_score:.1f} pts")
    verdict_column.metric("Verdict", ruling.winner.upper())
    st.write(ruling.summary())

    st.dataframe(
        [
            {
                "Side": verdict.claim.side,
                "Claim": verdict.claim.text,
                "Filed value": ruling.values.get(verdict.claim.metric_key, ""),
                "Status": verdict.status,
                "Points": verdict.points,
                "Checked against": verdict.note,
            }
            for verdict in ruling.verdicts
        ],
        hide_index=True,
        width="stretch",
    )

    with st.expander("Every metric the agents were allowed to use"):
        st.dataframe(
            [
                {
                    "Metric": metric.label,
                    "Value": metric.formatted(),
                    "Period": metric.period,
                    "XBRL tag": metric.tag,
                    "Weight": metric.weight,
                }
                for metric in company.metrics.values()
            ],
            hide_index=True,
            width="stretch",
        )

    source = report.filing_url(ruling)
    if source:
        st.caption(f"Source: {source}")

st.divider()
st.caption(
    "The judge does not read the prose. For every claim it looks up the metric, recomputes it from the filing, "
    "and checks that the number matches and that the metric actually favours the side quoting it. "
    "A padded number, or a real number argued by the wrong side, loses points."
)
