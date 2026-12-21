"""The Vercel function, tested as a real HTTP handler.

api/debate.py is the code that actually answers on the deployed site, so it is
worth testing at the same level a browser meets it: a request in, a status and a
JSON body out.
"""
import importlib.util
import json
import os
import pathlib
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
API = HERE.parent / "api" / "debate.py"
FIXTURE = HERE / "fixtures" / "aapl_companyfacts.json"


def load_handler():
    spec = importlib.util.spec_from_file_location("debate_api", API)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handler


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FILINGS_DEBATE_FIXTURE"] = str(FIXTURE)
        cls.server = HTTPServer(("127.0.0.1", 0), load_handler())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        os.environ.pop("FILINGS_DEBATE_FIXTURE", None)

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def test_serves_the_debate_as_json(self):
        status, headers, body = self.get("/api/debate?ticker=AAPL")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        payload = json.loads(body)
        self.assertEqual(payload["ticker"], "AAPL")
        self.assertTrue(payload["bull"]["claims"])
        self.assertTrue(payload["metrics"])

    def test_defaults_to_aapl_when_no_ticker_is_given(self):
        status, _, body = self.get("/api/debate")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["ticker"], "AAPL")

    def test_a_ticker_is_trimmed_and_upper_cased(self):
        status, _, body = self.get("/api/debate?ticker=%20aapl%20")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["ticker"], "AAPL")

    def test_a_ticker_the_sec_does_not_know_is_a_400_with_a_message(self):
        from filings_debate import edgar

        os.environ.pop("FILINGS_DEBATE_FIXTURE", None)
        try:
            with mock.patch.object(edgar, "cik_for_ticker", side_effect=edgar.EdgarError("ticker NOPE is not in the SEC ticker table")):
                status, _, body = self.get("/api/debate?ticker=NOPE")
        finally:
            os.environ["FILINGS_DEBATE_FIXTURE"] = str(FIXTURE)

        self.assertEqual(status, 400)
        payload = json.loads(body)
        self.assertEqual(payload["ticker"], "NOPE")
        self.assertIn("not in the SEC ticker table", payload["error"])

    def test_filings_without_a_revenue_series_are_a_400(self):
        from filings_debate import web

        with mock.patch.object(web, "payload_for_ticker", side_effect=ValueError("no annual revenue series in these filings")):
            status, _, body = self.get("/api/debate?ticker=WEIRD")

        self.assertEqual(status, 400)
        self.assertIn("no annual revenue series", json.loads(body)["error"])

    def test_it_lets_caches_keep_the_answer_briefly(self):
        _, headers, _ = self.get("/api/debate?ticker=AAPL")
        self.assertIn("max-age", headers["Cache-Control"])


if __name__ == "__main__":
    unittest.main()
