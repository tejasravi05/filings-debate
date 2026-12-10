"""Smoke test for the Streamlit front end, run offline against the saved fixture."""
import os
import pathlib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "aapl_companyfacts.json"
APP = HERE.parent / "app.py"

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # the UI is optional, the rest of the project runs without it
    AppTest = None


@unittest.skipIf(AppTest is None, "streamlit is not installed")
class AppTests(unittest.TestCase):
    def test_the_page_runs_and_shows_a_debate(self):
        os.environ["FILINGS_DEBATE_FIXTURE"] = str(FIXTURE)
        app = AppTest.from_file(str(APP), default_timeout=60)
        app.run()
        self.assertFalse(app.exception, app.exception)

        app.text_input[0].set_value("AAPL")
        app.button[0].click().run()
        self.assertFalse(app.exception, app.exception)

        headings = " ".join(item.value for item in app.markdown)
        self.assertIn("The bull case", headings)
        self.assertIn("The bear case", headings)
        verdicts = [metric.value for metric in app.metric]
        self.assertIn("BULL", verdicts)


if __name__ == "__main__":
    unittest.main()
