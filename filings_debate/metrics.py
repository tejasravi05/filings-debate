"""Turn raw XBRL facts into the handful of metrics the agents argue over.

Everything here is arithmetic on numbers the company itself filed. No estimate,
no forecast, no model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

USD = "USD"
SHARES = "shares"
PER_SHARE = "USD/shares"


@dataclass(frozen=True)
class Metric:
    """One number, with enough provenance to check it."""

    key: str
    label: str
    value: float
    unit: str
    period: str
    tag: str
    higher_is_better: bool | None = None
    weight: float = 1.0
    noun: str = ""  # how the prose should name this figure

    def formatted(self) -> str:
        """Signed, human-readable value. Negative money keeps the minus in front."""
        sign = "-" if self.value < 0 else ""
        magnitude = abs(self.value)
        if self.unit == "pct":
            return f"{self.value:,.1f}%"
        if self.unit == "points":
            return f"{self.value:+,.1f} pts"
        if self.unit == SHARES:
            return f"{magnitude / 1e9:,.1f}B shares"
        if self.unit == "ratio":
            return f"{self.value:,.2f}x"
        if self.unit == PER_SHARE:
            return f"{sign}${magnitude:,.2f}"
        return f"{sign}${magnitude / 1e9:,.1f}B"


@dataclass
class Company:
    name: str
    ticker: str
    metrics: dict[str, Metric] = field(default_factory=dict)
    cik: str = ""
    filed: str = ""       # date the 10-K carrying these figures was filed
    accession: str = ""   # EDGAR accession number for that filing

    def get(self, key: str) -> Metric | None:
        return self.metrics.get(key)


def _days(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def annual_series(facts: dict, tag: str, unit: str = USD, duration: bool = True) -> list[dict]:
    """Annual values for one XBRL tag, oldest first.

    Keeps only facts filed in a 10-K with an annual period, and de-duplicates
    by period end so a restatement replaces the original figure.
    """
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node:
        return []
    rows: dict[str, dict] = {}
    for entry in node.get("units", {}).get(unit, []):
        if entry.get("form") != "10-K" or entry.get("fp") != "FY":
            continue
        if duration and not (340 <= _days(entry.get("start", ""), entry["end"]) <= 380):
            continue
        rows[entry["end"]] = entry
    return [rows[key] for key in sorted(rows)]


def first_series(facts: dict, tags: Iterable[str], unit: str = USD, duration: bool = True) -> tuple[str, list[dict]]:
    """The tag in ``tags`` whose annual series reaches furthest forward.

    Companies rename tags over time: NVIDIA filed revenue under
    ``RevenueFromContractWithCustomerExcludingAssessedTax`` up to FY2022 and
    under ``Revenues`` after that. Taking the first tag in the list that has
    any data at all would answer with the abandoned series and quietly report
    a four-year-old year as the latest one, so pick the series that ends
    latest instead. Ties keep the order of ``tags``.
    """
    best_tag, best_series = "", []
    for tag in tags:
        series = annual_series(facts, tag, unit, duration)
        if not series:
            continue
        if not best_series or series[-1]["end"] > best_series[-1]["end"]:
            best_tag, best_series = tag, series
    return best_tag, best_series


def _growth(latest: float, prior: float) -> float | None:
    if prior == 0:
        return None
    return (latest - prior) / abs(prior) * 100.0


def _add(company: Company, key: str, label: str, value: float | None, unit: str, period: str, tag: str,
         higher_is_better: bool | None, weight: float, noun: str = "") -> None:
    if value is None:
        return
    company.metrics[key] = Metric(key, label, value, unit, period, tag, higher_is_better, weight, noun)


def build(facts: dict, ticker: str = "") -> Company:
    """Build the metric set from a companyfacts payload."""
    company = Company(name=facts.get("entityName", ticker or "the company"), ticker=ticker.upper(),
                      cik=str(facts.get("cik", "")))

    revenue_tag, revenue = first_series(facts, [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
    ])
    gross_tag, gross = first_series(facts, ["GrossProfit"])
    operating_tag, operating = first_series(facts, ["OperatingIncomeLoss"])
    net_tag, net = first_series(facts, ["NetIncomeLoss"])
    cfo_tag, cfo = first_series(facts, ["NetCashProvidedByUsedInOperatingActivities"])
    capex_tag, capex = first_series(facts, ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"])
    rd_tag, rd = first_series(facts, ["ResearchAndDevelopmentExpense"])
    cash_tag, cash = first_series(facts, ["CashAndCashEquivalentsAtCarryingValue"], duration=False)
    debt_tag, debt = first_series(facts, ["LongTermDebtNoncurrent", "LongTermDebt", "DebtCurrent"], duration=False)
    # Call the figure what the filing called it: a company that only tags
    # DebtCurrent would otherwise be described as carrying long-term debt it
    # never reported.
    debt_noun = "current debt" if debt_tag == "DebtCurrent" else "long-term debt"
    equity_tag, equity = first_series(facts, ["StockholdersEquity"], duration=False)
    eps_tag, eps = first_series(facts, ["EarningsPerShareDiluted"], unit=PER_SHARE)
    shares_tag, shares = first_series(facts, ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"], unit=SHARES, duration=False)

    if not revenue:
        raise ValueError("no annual revenue series in these filings")

    latest = revenue[-1]
    period = latest["end"][:4]
    company.filed = latest.get("filed", "")
    company.accession = latest.get("accn", "")
    revenue_now = latest["val"]

    _add(company, "revenue", "Revenue", revenue_now, USD, period, revenue_tag, True, 1.0)
    if len(revenue) >= 2:
        growth_now = _growth(revenue_now, revenue[-2]["val"])
        _add(company, "revenue_growth", "Revenue growth (YoY)", growth_now, "pct", period, revenue_tag, True, 2.0)
        if len(revenue) >= 3:
            growth_prior = _growth(revenue[-2]["val"], revenue[-3]["val"])
            _add(company, "revenue_growth_prior", "Revenue growth the year before", growth_prior,
                 "pct", revenue[-2]["end"][:4], revenue_tag, True, 1.0)
            if growth_now is not None and growth_prior is not None:
                _add(company, "growth_acceleration", "Change in revenue growth (points)",
                     growth_now - growth_prior, "points", period, revenue_tag, True, 1.5)

    def ratio(series: list[dict], tag: str, key: str, label: str, weight: float) -> None:
        if not series:
            return
        # match the same fiscal year as the revenue figure we are dividing by
        same_period = [row for row in series if row["end"][:4] == period]
        if not same_period:
            return
        _add(company, key, label, same_period[-1]["val"] / revenue_now * 100.0, "pct", period, tag, True, weight)

    ratio(gross, gross_tag, "gross_margin", "Gross margin", 1.5)
    ratio(operating, operating_tag, "operating_margin", "Operating margin", 2.0)
    ratio(net, net_tag, "net_margin", "Net margin", 1.5)
    ratio(rd, rd_tag, "rd_intensity", "R&D as % of revenue", 1.0)

    if cfo:
        fcf_rows = []
        capex_by_end = {row["end"]: row["val"] for row in capex}
        for row in cfo:
            fcf_rows.append({"end": row["end"], "val": row["val"] - capex_by_end.get(row["end"], 0)})
        same_period = [row for row in fcf_rows if row["end"][:4] == period]
        if same_period:
            _add(company, "fcf", "Free cash flow", same_period[-1]["val"], USD, period, cfo_tag, True, 2.0)
            _add(company, "fcf_margin", "Free cash flow margin",
                 same_period[-1]["val"] / revenue_now * 100.0, "pct", period, cfo_tag, True, 1.5)

    if cash:
        cash_now = cash[-1]["val"]
        debt_now = debt[-1]["val"] if debt else 0.0
        _add(company, "net_cash", f"Net cash (cash minus {debt_noun})", cash_now - debt_now, USD,
             cash[-1]["end"][:4], cash_tag, True, 2.0, debt_noun)
        _add(company, "cash", "Cash and equivalents", cash_now, USD, cash[-1]["end"][:4], cash_tag, True, 1.0)

    if equity and debt and equity[-1]["val"] > 0:
        _add(company, "debt_to_equity", f"{debt_noun.capitalize()} to equity",
             debt[-1]["val"] / equity[-1]["val"], "ratio", equity[-1]["end"][:4], equity_tag, False, 1.0, debt_noun)

    if eps and len(eps) >= 2:
        _add(company, "eps", "Diluted EPS", eps[-1]["val"], PER_SHARE, eps[-1]["end"][:4], eps_tag, True, 1.0)
        _add(company, "eps_growth", "Diluted EPS growth (YoY)",
             _growth(eps[-1]["val"], eps[-2]["val"]), "pct", eps[-1]["end"][:4], eps_tag, True, 2.0)

    if shares and len(shares) >= 2:
        _add(company, "share_dilution", "Share count change (YoY)",
             _growth(shares[-1]["val"], shares[-2]["val"]), "pct", shares[-1]["end"][:4], shares_tag, False, 1.5)

    return company
