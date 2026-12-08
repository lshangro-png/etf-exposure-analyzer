"""Smoke tests for the Streamlit app (headless, via streamlit.testing.AppTest).

They check that every page renders without an exception on the real snapshot,
that invalid allocations show an error instead of crashing, and that the
Stock Lookup page handles absent and blank tickers. Skipped when the real
data has not been downloaded.
"""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")
pytestmark = pytest.mark.skipif(not list((ROOT / "data" / "raw").glob("*_holdings.csv")),
                                reason="real data not downloaded; run scripts/fetch_holdings.py")
PAGES = ["Portfolio Exposure", "ETF Overlap", "Stock Lookup", "Concentration & Comparison",
         "Algorithm Benchmark", "Data & Method", "Fundamentals (experimental)"]


def run_page(page, monkeypatch=None):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(page).run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_exception(page, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)  # never touch the network in tests
    at = run_page(page)
    assert not at.exception, at.exception
    assert any(h.value == page for h in at.header)


def test_invalid_allocation_shows_error_not_crash():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.number_input(key="pa_IVV").set_value(90.0).run()
    assert not at.exception
    assert any("sum to" in e.value for e in at.error)


@pytest.mark.parametrize("ticker, expect", [("NVDA", "NVDA"), ("NOTREAL", "not held"), ("", "Enter a ticker")])
def test_stock_lookup_inputs(ticker, expect):
    at = run_page("Stock Lookup")
    at.text_input[0].set_value(ticker).run()
    assert not at.exception
    text = " ".join(str(x.value) for x in [*at.subheader, *at.warning, *at.info])
    assert expect in text


def test_fundamentals_page_is_disabled_without_contact(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    at = run_page("Fundamentals (experimental)")
    assert any("Disabled" in i.value for i in at.info)
