"""Vercel Python function: GET /api/debate?ticker=AAPL

Vercel serves this file as a serverless function. It imports the filings_debate
package from the project root, which vercel.json includes in the bundle.
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from filings_debate import edgar, web  # noqa: E402  (path set up above)


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802  (name required by the runtime)
        query = parse_qs(urlparse(self.path).query)
        ticker = (query.get("ticker", ["AAPL"])[0] or "AAPL").strip().upper()
        try:
            body, status = web.payload_for_ticker(ticker), 200
        except (edgar.EdgarError, ValueError) as error:
            body, status = {"error": str(error), "ticker": ticker}, 400

        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, max-age=600")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)
