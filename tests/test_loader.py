"""Tests for the iShares CSV loader and cleaning rules (see SPEC.md, Data Contract).

All inputs are synthetic fixtures in tests/fixtures/ with hand-computed answers.
"""

from datetime import date
from pathlib import Path

import pytest

from etf_analyzer.loader import load_ishares_csv, parse_number, as_of_dates_consistent
from etf_analyzer.models import Holding

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def fund_a():
    return load_ishares_csv(FIX / "FUNDA_holdings.csv", "FUNDA")


@pytest.fixture
def fund_b():
    return load_ishares_csv(FIX / "FUNDB_holdings.csv", "FUNDB")


@pytest.mark.parametrize("text, expected", [
    ("1,234.50", 1234.5), ("8.01", 8.01), ("8.01%", 8.01),
    ("-", None), ("", None), ("abc", None), (None, None),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_metadata_and_as_of_date_formats(fund_a, fund_b):
    assert fund_a.as_of == date(2026, 12, 4)      # "Dec 04, 2026"
    assert fund_b.as_of == date(2026, 12, 3)      # "2026-12-03"
    assert not as_of_dates_consistent({"A": fund_a, "B": fund_b})


def test_weight_denominator_is_total_fund_market_value_not_equity_only(fund_a):
    # Total MV over all rows = 1000+3000+2500+2500+100+900+0 = 10,000.
    assert fund_a.total_market_value == pytest.approx(10_000)
    assert fund_a.holdings["XXX"].weight == pytest.approx(0.10)
    # Equity-only renormalisation would give 1000/9000 = 0.111..; must not happen.
    assert fund_a.holdings["XXX"].weight != pytest.approx(1000 / 9000)
    assert fund_a.equity_weight_total == pytest.approx(0.90)


def test_exact_duplicate_rows_are_merged_by_summing(fund_a):
    z = fund_a.holdings["ZZZ"]
    assert z.market_value == pytest.approx(5000)
    assert z.weight == pytest.approx(0.50)
    assert fund_a.report.merged_duplicates == 1


def test_non_equity_and_non_common_equity_rows_excluded(fund_a):
    assert set(fund_a.holdings) == {"XXX", "YYY", "ZZZ"}
    assert fund_a.report.excluded == {"non_equity_asset": 2, "non_common_equity": 1}


def test_row_accounting_identity(fund_a, fund_b):
    for etf in (fund_a, fund_b):
        r = etf.report
        assert r.raw_rows == r.kept_source_rows + sum(r.excluded.values())
        assert len(etf.holdings) == r.kept_source_rows - r.merged_duplicates


def test_itot_style_layout_missing_ids_ambiguous_tickers_and_bad_values(fund_b):
    # Ticker normalised: "xxx " -> "XXX".
    assert "XXX" in fund_b.holdings
    # SOC names two different securities: keep the larger, record the other.
    assert fund_b.holdings["SOC"].name == "SABLE OFFSHORE"
    assert fund_b.holdings["SOC"].market_value == pytest.approx(6000)
    assert fund_b.report.excluded["ambiguous_identifier"] == 1
    assert fund_b.report.excluded["missing_identifier"] == 1
    assert fund_b.report.excluded["invalid_market_value"] == 1
    assert any("SOC" in w for w in fund_b.report.warnings)
    # Reported "Weight (%)" column read as percent and compared with recomputation.
    assert fund_b.holdings["XXX"].reported_weight_pct == pytest.approx(20.0)
    assert fund_b.report.weight_check_max_abs_diff_pct < 0.01


def test_percent_is_converted_to_fraction(fund_b):
    # 2000 / 10000 total = 20 %, stored as 0.20 (not 20.0).
    assert fund_b.holdings["XXX"].weight == pytest.approx(0.20)


@pytest.mark.parametrize("kwargs", [
    dict(ticker="", name="n", sector="s", market_value=1, weight=0.1),
    dict(ticker="aapl", name="n", sector="s", market_value=1, weight=0.1),
    dict(ticker="AAPL", name="n", sector="s", market_value=1, weight=8.0),
    dict(ticker="AAPL", name="n", sector="s", market_value=-1, weight=0.1),
])
def test_holding_invariants_reject_invalid_values(kwargs):
    with pytest.raises(ValueError):
        Holding(**kwargs)


def test_missing_header_raises(tmp_path):
    bad = tmp_path / "BAD_holdings.csv"
    bad.write_text('Some Fund\nFund Holdings as of,"Dec 04, 2026"\nno header here\n')
    with pytest.raises(ValueError):
        load_ishares_csv(bad)


def test_empty_file_raises(tmp_path):
    f = tmp_path / "EMPTY_holdings.csv"
    f.write_text("")
    with pytest.raises(ValueError, match="empty"):
        load_ishares_csv(f)


def test_missing_required_column_raises(tmp_path):
    f = tmp_path / "BAD_holdings.csv"
    f.write_text('Fund\nFund Holdings as of,"Dec 04, 2026"\nTicker,Name,Sector\n"X","X","Tech"\n')
    with pytest.raises(ValueError, match="missing required columns"):
        load_ishares_csv(f)


@pytest.mark.parametrize("text", ["inf", "-inf", "nan", "1e400"])
def test_non_finite_numbers_are_treated_as_missing(text):
    assert parse_number(text) is None


def test_missing_sector_becomes_unknown_and_exchange_is_kept(tmp_path):
    src = (FIX / "FUNDB_holdings.csv").read_text().replace('"VVV","V LTD","Energy"', '"VVV","V LTD","-"')
    f = tmp_path / "FUNDC_holdings.csv"
    f.write_text(src)
    etf = load_ishares_csv(f)
    assert etf.holdings["VVV"].sector == "Unknown"
    assert etf.holdings["XXX"].exchange == "NASDAQ"


def test_inf_market_value_row_is_excluded_not_kept_as_zero(tmp_path):
    src = (FIX / "FUNDB_holdings.csv").read_text().replace('"1,985.00","19.85"', '"inf","19.85"')
    f = tmp_path / "FUNDD_holdings.csv"
    f.write_text(src)
    etf = load_ishares_csv(f)
    assert "VVV" not in etf.holdings
    assert etf.report.excluded["invalid_market_value"] == 2
