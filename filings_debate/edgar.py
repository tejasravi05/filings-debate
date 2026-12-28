"""Thin SEC EDGAR client.

Two endpoints are enough for this project:

* ``company_tickers.json`` maps a ticker to a zero-padded CIK.
* ``/api/xbrl/companyfacts/CIK##########.json`` returns every XBRL fact the
  company has ever tagged, which is where all the numbers come from.

EDGAR asks for a descriptive ``User-Agent`` with a contact address and asks
clients to stay under roughly ten requests a second. Set one before running:

    export SEC_USER_AGENT="filings-debate you@example.com"

Responses are cached on disk for a day so a second run costs nothing.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

SEC_HOST = "https://data.sec.gov"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
# SEC answers 403 to a User-Agent that carries no contact address, and it also
# rejects one that wraps the address in a URL, so keep this to "name email".
# Put your own address in SEC_USER_AGENT before heavy use.
DEFAULT_AGENT = "filings-debate admin@example.com"
CACHE_DIR = Path(os.environ.get("FILINGS_DEBATE_CACHE", ".cache"))
CACHE_TTL_SECONDS = 24 * 60 * 60


class EdgarError(RuntimeError):
    """Raised when EDGAR cannot be reached or answers with something unusable."""


def user_agent() -> str:
    return os.environ.get("SEC_USER_AGENT") or os.environ.get("FILINGS_DEBATE_USER_AGENT") or DEFAULT_AGENT


def _cache_path(name: str) -> Path | None:
    """Cache file for a response, or None when the filesystem will not take it.

    Serverless platforms such as Vercel mount the code read-only, so caching has
    to be optional: the request still works, it just costs one EDGAR call.
    """
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        return CACHE_DIR / name
    except OSError:
        return None


RETRY_DELAY_SECONDS = 0.5


def _get(url: str) -> dict:
    """One EDGAR request, retried once when the failure looks transient.

    A deployed page gets no second chance to look good: one dropped connection or
    one 503 would show up as an error in front of whoever is reading. A 4xx is the
    server saying no, so it is passed straight through instead of retried.
    """
    request = urllib.request.Request(url, headers={"User-Agent": user_agent(), "Accept": "application/json"})
    attempts = 2
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            transient = error.code >= 500 or error.code == 429
            if not transient or attempt == attempts:
                raise EdgarError(f"EDGAR returned HTTP {error.code} for {url}") from error
        except urllib.error.URLError as error:
            if attempt == attempts:
                raise EdgarError(f"could not reach EDGAR: {error.reason}") from error
        time.sleep(RETRY_DELAY_SECONDS)
    raise EdgarError(f"could not reach EDGAR: {url}")


def _fetch(url: str, cache_name: str) -> dict:
    path = _cache_path(cache_name)
    if path is not None and path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL_SECONDS:
        return json.loads(path.read_text())

    payload = _get(url)

    if path is not None:
        try:
            path.write_text(json.dumps(payload))
        except OSError:
            pass
    return payload


def cik_for_ticker(ticker: str) -> str:
    """Return the ten-digit CIK for a ticker, e.g. ``AAPL`` -> ``0000320193``."""
    wanted = ticker.strip().upper()
    if not wanted:
        raise EdgarError("empty ticker")
    table = _fetch(TICKERS_URL, "company_tickers.json")
    for row in table.values():
        if row.get("ticker", "").upper() == wanted:
            return str(row["cik_str"]).zfill(10)
    raise EdgarError(f"ticker {wanted} is not in the SEC ticker table")


def company_facts(cik: str) -> dict:
    """Every XBRL fact for the company, keyed by taxonomy and tag."""
    return _fetch(f"{SEC_HOST}/api/xbrl/companyfacts/CIK{cik}.json", f"companyfacts_{cik}.json")


def load_offline(path: str | Path) -> dict:
    """Load a saved companyfacts payload, for demos and tests without network."""
    return json.loads(Path(path).read_text())
