# filings-debate

Two analyst agents argue a company from its own 10-K. A third agent judges the
argument by re-deriving every number from the filing, and declares a winner.

No API key, no language model, no forecast. The only inputs are the figures the
company filed with the SEC.

Live at **https://filings-debate.vercel.app**

```
$ python -m filings_debate AAPL

### The bull case
- Revenue grew 15.1% year over year to $478.8B in FY2026.
- Operating margin is 33.0%, so roughly $33 of every $100 of revenue reaches operating profit.
- Free cash flow is $136.1B, a 28.4% margin on revenue.

### The bear case
- Net of cash, long-term debt is $31.9B. That is leverage, not a war chest.

### The judge
- Bull: 10.5 points, Bear: 2.0 points, Verdict: BULL
```

## Why this is built the way it is

The obvious version of this project is three prompts to an LLM. That version is
easy to demo and impossible to trust: the bear will happily invent a number, and
nothing catches it. So here the agents are not allowed to invent anything. Each
one can only make a claim from a fixed rule table over metrics computed from the
filing, and each claim carries the metric it came from and the exact figure.

The judge then does the thing that makes the project worth building: it ignores
the prose, looks up the metric behind every claim, recomputes it from the filing,
and checks two things.

1. Does the stated number match what was filed?
2. Does that metric actually favour the side quoting it?

A claim that fails either check loses points. That is why the judge can say
"real number, wrong side" instead of just agreeing with whoever wrote more.

## How it works

```
EDGAR XBRL facts ──► metrics.py ──► agents.py ──► judge.py ──► report.py
  (companyfacts)      (ratios)      (bull, bear)   (verdict)    (markdown, JSON)
                                                       ▲
                                            re-derives each number
```

| File | What it does |
| --- | --- |
| `filings_debate/edgar.py` | Ticker to CIK, then the XBRL `companyfacts` payload, with a one day disk cache |
| `filings_debate/metrics.py` | Turns tagged facts into a small metric set: growth, margins, free cash flow, net cash, EPS, dilution, leverage |
| `filings_debate/agents.py` | The rule table, and the bull and bear that build claims from it |
| `filings_debate/judge.py` | Verifies every claim and scores both sides |
| `filings_debate/report.py` | Markdown and JSON output |
| `filings_debate/web.py` | The JSON payload the browser reads |
| `app.py` | Streamlit front end, for local use |
| `api/debate.py` | Vercel serverless function that serves that payload |
| `public/index.html` | The deployed page: plain HTML and JS, no build step |

### What the agents may argue about

| Metric | Bull uses it when | Bear uses it when | Weight |
| --- | --- | --- | --- |
| Revenue growth (YoY) | growth is positive | growth is negative | 2.0 |
| Change in revenue growth | growth accelerated and is positive | growth decelerated | 1.5 |
| Operating margin | positive | zero or negative | 2.0 |
| Free cash flow margin | positive | negative | 1.5 |
| Net cash (cash minus long-term debt) | net cash | net debt | 2.0 |
| Diluted EPS growth | growing, and EPS is positive | falling | 2.0 |
| Diluted EPS level | never | negative | 1.0 |
| Share count change | flat or falling | rising (dilution) | 1.5 |
| Long-term debt to equity | under 0.6x | over 1.0x | 1.0 |

Two guards exist because a real number can still be spin: "EPS grew 98.6%" is
not a bull point when EPS is still negative, and "growth accelerated" is not one
while revenue is still shrinking. Both are tested.

### What the judge can return

| Status | Meaning | Points |
| --- | --- | --- |
| `verified` | number matches the filing and the metric favours that side | `+weight` |
| `misread` | real number, but the metric favours the other side | `-0.5 x weight` |
| `misquoted` | the number does not match the filing | `-weight` |
| `unsupported` | there is no such metric in these filings | `-1.0` |

A strong company gets a short bear case, and sometimes no bear case at all. That
is the honest outcome, and the judge reports coverage ("the bull verified 6 of 6
claims, the bear 1 of 1") instead of inventing balance.

## Quickstart

Python 3.10 or newer. The library, the CLI and the tests use only the standard
library.

```bash
git clone https://github.com/tejasravi05/filings-debate.git
cd filings-debate

python -m filings_debate AAPL          # markdown
python -m filings_debate INTC --json   # machine readable
python -m unittest discover -s tests   # 43 tests
```

The first run downloads the filing payload and caches it in `.cache/` for a day. If EDGAR drops the connection or answers with a 5xx, the request is retried once before giving up; a 4xx is passed straight through. Inside a running process the payloads are also held in memory for ten minutes, up to eight of them, which is what makes the second request for a ticker cheap on the deployed site; `FILINGS_DEBATE_MEMORY_TTL` and `FILINGS_DEBATE_MEMORY_ENTRIES` change both numbers.
GitHub Actions runs the same tests on every push (`.github/workflows/tests.yml`).

### The web UI, locally

```bash
pip install -r requirements-ui.txt
streamlit run app.py
```

Ticker in, both cases side by side, the judge's scoreboard underneath, and an
expander with every metric the agents were allowed to use, the fiscal year each
number came from and the XBRL tag behind it.

### Live on Vercel

Streamlit needs a long-lived server, so it cannot run on Vercel. The deployed
version is the same debate behind a static page and one Python function:

- `public/index.html` is the page: plain HTML and JS, no build step, no framework.
- `api/debate.py` is a Vercel Python function. `GET /api/debate?ticker=AAPL`
  returns the ruling as JSON.
- `vercel.json` includes the `filings_debate` package in the function bundle.

### The JSON

`GET /api/debate?ticker=AAPL` answers with:

| Key | What it holds |
| --- | --- |
| `company`, `ticker`, `period`, `filed`, `source` | who it is, the fiscal year the figures come from, the filing date and the EDGAR link |
| `winner`, `summary`, `bull_score`, `bear_score` | the judge's ruling |
| `bull`, `bear` | `score` and `claims` for each side |
| `claims` | every claim, with `side`, `text`, `status` (verified, misread or unsupported), `points` and `filed_value` |
| `metrics` | the numbers the agents were allowed to use, each with `label`, `value`, `period`, `tag` and `weight` |

A ticker the SEC does not list, or filings with no annual revenue figure, come back
as HTTP 400 with `{error, ticker}`. The page turns those into a sentence; the API
keeps the SEC's own wording for anything reading the JSON directly.

Import the repo in the Vercel dashboard with the framework preset "Other", no
build command and no output directory, or run `vercel` from the CLI. The
Streamlit app is unaffected and still runs locally.

### Offline

Every example and test runs against `tests/fixtures/aapl_companyfacts.json`, a
trimmed copy of a real Apple filing payload:

```bash
python -m filings_debate AAPL --fixture tests/fixtures/aapl_companyfacts.json
FILINGS_DEBATE_FIXTURE=tests/fixtures/aapl_companyfacts.json streamlit run app.py
```

## A bear win, from real data

Intel, FY2025:

```
### The bull case
- Long-term debt is 0.39x equity, a conservative balance sheet for a company this size.

### The bear case
- Revenue shrank 0.5% year over year in FY2025, so the top line is moving backwards.
- Operating margin is -4.2%: the core business does not cover its own costs.
- Net of cash, long-term debt is $29.8B. That is leverage, not a war chest.
- Free cash flow margin is -9.4%: after capital spending the business consumes cash.
- The share count rose 15.3% year over year: every per-share figure is being diluted.
- Diluted EPS is -$0.06: the company loses money on every share it issues.

### The judge
- Bull: 1.0 points, Bear: 10.0 points, Verdict: BEAR
```

## Where the data comes from

Everything is from SEC EDGAR: `company_tickers.json` for the ticker to CIK map,
and `/api/xbrl/companyfacts/` for the facts. Every metric keeps the XBRL tag it
came from, and the report links the filing index page it used.

EDGAR's fair access policy asks for a descriptive `User-Agent` with a contact
address, and returns 403 without one. The default carries a placeholder; set
your own before heavy use:

```bash
export SEC_USER_AGENT="filings-debate you@example.com"
```

## Limits

- US listed companies only, and only what is tagged in XBRL.
- One fiscal year of comparison, plus the year before for growth. No five year
  trend, no seasonality, no quarterly view.
- No price, so no valuation. This argues about the business, not the stock.
- Annual reports only. A 10-Q can contradict a 10-K for up to a year.
- Tag names change between filers. `metrics.py` tries the common alternatives for
  revenue and debt, and skips a metric it cannot find rather than guessing.
- Restatements replace the original figure for the same period, which is what you
  want, but the original is not kept.
- The agents are rule based, not language models. The prose is templated, which
  is the price of every number being checkable.

## Roadmap

- Optional LLM narrator that rewrites each case in prose, with the judge still
  verifying every number it quotes
- Five year trend per metric, so the bear has something to say about a strong year
- Quarterly (10-Q) view
- Peer comparison: run the same debate across a sector and rank the winners
- Cache the popular tickers so a repeat run is instant instead of re-reading EDGAR

## License

MIT
