"""Caching has to survive a read-only filesystem, which is what a serverless
function gives you."""
import pathlib
import unittest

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


if __name__ == "__main__":
    unittest.main()
