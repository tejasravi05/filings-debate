"""Caching has to survive a read-only filesystem, which is what a serverless
function gives you, and one bad response should not become an error page."""
import json
import pathlib
import unittest
import urllib.error

from filings_debate import edgar


class CachePathTests(unittest.TestCase):
    def test_returns_a_path_when_the_directory_is_writable(self):
        edgar.CACHE_DIR = pathlib.Path(".cache-test")
        path = edgar._cache_path("thing.json")
        self.assertIsNotNone(path)
        self.assertEqual(path.name, "thing.json")
        path.unlink(missing_ok=True)
        edgar.CACHE_DIR.rmdir()

    def test_returns_none_instead_of_raising_when_read_only(self):
        edgar.CACHE_DIR = pathlib.Path("/proc/filings-debate-cache")
        self.assertIsNone(edgar._cache_path("thing.json"))


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class RetryTests(unittest.TestCase):
    """One transient failure is worth a second try; a refusal is not."""

    def setUp(self):
        self.original_urlopen = edgar.urllib.request.urlopen
        self.original_delay = edgar.RETRY_DELAY_SECONDS
        edgar.RETRY_DELAY_SECONDS = 0
        edgar.CACHE_DIR = pathlib.Path("/proc/filings-debate-cache")
        self.calls = []

    def tearDown(self):
        edgar.urllib.request.urlopen = self.original_urlopen
        edgar.RETRY_DELAY_SECONDS = self.original_delay

    def _urlopen(self, failures):
        def fake(request, timeout=None):
            self.calls.append(request.full_url)
            if len(self.calls) <= failures:
                raise urllib.error.URLError("connection reset by peer")
            return FakeResponse({"ok": True})
        edgar.urllib.request.urlopen = fake

    def test_retries_once_after_a_dropped_connection(self):
        self._urlopen(failures=1)
        self.assertEqual(edgar._get("https://example.test/x"), {"ok": True})
        self.assertEqual(len(self.calls), 2)

    def test_gives_up_after_the_second_failure(self):
        self._urlopen(failures=2)
        with self.assertRaises(edgar.EdgarError):
            edgar._get("https://example.test/x")
        self.assertEqual(len(self.calls), 2)

    def test_a_404_is_not_retried(self):
        def fake(request, timeout=None):
            self.calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
        edgar.urllib.request.urlopen = fake
        with self.assertRaises(edgar.EdgarError):
            edgar._get("https://example.test/x")
        self.assertEqual(len(self.calls), 1)

    def test_a_503_is_retried(self):
        def fake(request, timeout=None):
            self.calls.append(request.full_url)
            if len(self.calls) == 1:
                raise urllib.error.HTTPError(request.full_url, 503, "Service Unavailable", {}, None)
            return FakeResponse({"ok": True})
        edgar.urllib.request.urlopen = fake
        self.assertEqual(edgar._get("https://example.test/x"), {"ok": True})
        self.assertEqual(len(self.calls), 2)


if __name__ == "__main__":
    unittest.main()
