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
TECH_PAGES = ["Algorithm Benchmark"]
PAGES = ["Portfolio Exposure", "ETF Overlap", "Stock Lookup", "Concentration & Comparison",
         "Algorithm Benchmark", "Data & Method", "Fundamentals (experimental)"]


def run_page(page, monkeypatch=None):
    at = AppTest.from_file(APP, default_timeout=60).run()
    if page in TECH_PAGES:
        at.radio(key="nav_tech").set_value(page).run()
    else:
        at.radio(key="nav_main").set_value(page).run()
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


def test_split_ticker_lookup_offers_each_security():
    at = run_page("Stock Lookup")
    at.text_input[0].set_value("adro").run()
    assert not at.exception
    assert any("different securities" in w.value for w in at.warning)
    options = at.radio(key="lookup_variant").options
    # the split key is escaped so Markdown does not turn "~…~" into strikethrough
    assert len(options) == 2 and at.subheader[0].value.startswith("ADRO\\~")


def test_benchmark_page_names_its_dataset_and_matches_the_loaded_snapshot():
    at = run_page("Algorithm Benchmark")
    assert not at.exception
    assert any("Benchmark dataset:" in c.value for c in at.caption)
    assert not any("different holdings snapshot" in w.value for w in at.warning)


def test_exposure_page_shows_computed_insights_and_explanations():
    at = run_page("Portfolio Exposure")
    text = " ".join(str(i.value) for i in at.info)
    assert "effective holdings" in text and "equally weighted securities" in text
    assert any("What this tool shows" in e.label for e in at.expander)


def test_overlap_matrix_needs_two_funds():
    at = run_page("ETF Overlap")
    at.multiselect(key="ov_matrix").set_value(["IVV"]).run()
    assert not at.exception
    assert any("at least two" in i.value for i in at.info)


def test_empty_portfolio_selection_is_handled():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.multiselect(key="pa_etfs").set_value([]).run()
    assert not at.exception
    assert any("Select at least one ETF" in i.value for i in at.sidebar.info)


def test_fundamentals_page_is_disabled_without_contact(monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    at = run_page("Fundamentals (experimental)")
    assert any("Disabled" in i.value for i in at.info)


def test_navigation_keeps_technical_evaluation_separate_from_analysis_pages():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.header[0].value == "Portfolio Exposure"
    assert "Algorithm Benchmark" not in at.radio(key="nav_main").options
    at.radio(key="nav_tech").set_value("Algorithm Benchmark").run()
    assert at.header[0].value == "Algorithm Benchmark" and at.radio(key="nav_main").value is None
    assert any(c.value == "Complexity" for c in at.subheader)
    at.radio(key="nav_main").set_value("ETF Overlap").run()
    assert at.header[0].value == "ETF Overlap" and at.radio(key="nav_tech").value is None
