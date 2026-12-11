"""Security identity when funds share a ticker (SPEC 2.6).

Rule: rows with the same ticker are one security when their canonical names
match (harmless spelling differences); otherwise the ticker is split into
"TICKER~CANONICAL NAME" keys that are never added together.
"""

from pathlib import Path

import pytest

from helpers import make_etf
from etf_analyzer.concentration import PortfolioAnalyzer
from etf_analyzer.index import HoldingsIndex, ticker_of
from etf_analyzer.loader import load_directory, load_ishares_csv
from etf_analyzer.models import canonical_name
from etf_analyzer.overlap import overlap
from etf_analyzer.portfolio import Portfolio

FIX = Path(__file__).parent / "fixtures"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

SHARE, CVR = "CHINOOK THERAPEUTICS INC", "CHINOOK THERAPEUTICS INC CVR"
SHARE_KEY, CVR_KEY = "ADRO~CHINOOK THERAPEUTICS", "ADRO~CHINOOK THERAPEUTICS CVR"


@pytest.mark.parametrize("a, b", [
    ("Apple Inc.", "APPLE INC"),
    ("COCA-COLA CO", "Coca Cola Company"),
    ("ALPHABET INC CLASS A", "Alphabet Inc Cl A"),
    ("ASML HOLDING N.V.", "ASML HOLDING NV"),
])
def test_harmless_name_variations_are_the_same_security(a, b):
    assert canonical_name(a) == canonical_name(b)


@pytest.mark.parametrize("a, b", [
    (SHARE, CVR),                                   # share vs contingent value right
    ("SABLE OFFSHORE CLASS A", "SRAX INC"),         # two companies
    ("ALPHABET INC CLASS A", "ALPHABET INC CLASS C"),
    ("ACME CORP", "ACME CORP WARRANT"),
])
def test_different_instruments_keep_different_names(a, b):
    assert canonical_name(a) != canonical_name(b)


def collision_index():
    """F1 holds the ADRO share, F2 the ADRO CVR, both hold AAPL (spelled differently)."""
    return HoldingsIndex({
        "F1": make_etf("F1", {"ADRO": 0.30, "AAPL": 0.70}, names={"ADRO": SHARE, "AAPL": "Apple Inc."}),
        "F2": make_etf("F2", {"ADRO": 0.10, "AAPL": 0.90}, names={"ADRO": CVR, "AAPL": "APPLE INC"}),
    })


def test_genuine_collision_is_split_and_never_aggregated():
    idx = collision_index()
    assert set(idx.inverted) == {"AAPL", SHARE_KEY, CVR_KEY}
    assert idx.holders(SHARE_KEY) == {"F1": 0.30} and idx.holders(CVR_KEY) == {"F2": 0.10}
    assert idx.holders("ADRO") == {}                      # the bare ticker is ambiguous
    assert idx.resolve("adro") == [SHARE_KEY, CVR_KEY]
    assert idx.split_report() == {"ADRO": [SHARE_KEY, CVR_KEY]}
    assert idx.security_info(CVR_KEY)[0] == CVR
    x = Portfolio.from_percent({"F1": 50, "F2": 50}, idx).exposures(idx)
    assert x[SHARE_KEY] == pytest.approx(0.15) and x[CVR_KEY] == pytest.approx(0.05)
    assert "ADRO" not in x                                # not merged into 0.20
    for key in idx.inverted:
        assert idx.holders(key) == idx.holders_probe(key) == idx.holders_scan(key)


def test_harmless_variation_stays_one_security_everywhere():
    idx = collision_index()
    assert idx.holders("AAPL") == {"F1": 0.70, "F2": 0.90}
    assert idx.name_variants() == {"AAPL": {"Apple Inc.", "APPLE INC"}}
    r = overlap(idx, "F1", "F2")
    assert r.common == 1                                  # AAPL only; ADRO variants differ
    assert r.jaccard == pytest.approx(1 / 3)
    a = PortfolioAnalyzer(idx, Portfolio.from_percent({"F1": 50, "F2": 50}, idx))
    rows = {row["ticker"]: row for row in a.exposure_table()}
    assert rows["AAPL"]["n_etfs"] == 2 and rows[CVR_KEY]["n_etfs"] == 1
    assert a.report().distinct_securities == 3


def test_split_follows_add_and_remove():
    f1 = make_etf("F1", {"ADRO": 0.3, "X": 0.7}, names={"ADRO": SHARE})
    f2 = make_etf("F2", {"ADRO": 0.1, "X": 0.9}, names={"ADRO": CVR})
    idx = HoldingsIndex({"F1": f1})
    assert "ADRO" in idx.inverted
    idx.add_etf(f2)                                       # creates the split: rebuild
    assert dict(idx.inverted) == dict(HoldingsIndex({"F1": f1, "F2": f2}).inverted)
    idx.remove_etf("F2")                                  # removes it again
    assert dict(idx.inverted) == dict(HoldingsIndex({"F1": f1}).inverted)
    assert idx.resolve("ADRO") == ["ADRO"]


def test_loader_merges_harmless_variants_inside_one_fund(tmp_path):
    src = (FIX / "FUNDB_holdings.csv").read_text().replace('"SRAX INC"', '"Sable Offshore Inc."')
    f = tmp_path / "FUNDE_holdings.csv"
    f.write_text(src)
    etf = load_ishares_csv(f)
    assert etf.holdings["SOC"].market_value == pytest.approx(6010)   # merged, not excluded
    assert etf.holdings["SOC"].name == "SABLE OFFSHORE"              # larger row's spelling
    assert "ambiguous_identifier" not in etf.report.excluded
    assert etf.report.merged_duplicates == 1


@pytest.mark.skipif(not list(RAW.glob("*_holdings.csv")), reason="real data not downloaded")
def test_real_snapshot_follows_the_identity_rule():
    """Snapshot-independent checks of SPEC 2.6 on whatever data is loaded
    (the 2026-12-07 files split only ADRO; a later download may differ)."""
    idx = HoldingsIndex(load_directory(RAW))
    splits = idx.split_report()
    for key, holders in idx.inverted.items():
        names = {canonical_name(idx.etfs[e].holdings[ticker_of(key)].name) for e in holders}
        assert len(names) == 1, key                       # one key = one security everywhere
        if "~" in key:
            assert key.split("~", 1)[1] in names          # key names its own security
    for ticker, keys in splits.items():
        assert len(keys) >= 2 and all(k.startswith(ticker + "~") for k in keys)
        assert ticker not in idx.inverted                 # the bare ticker is never merged
        assert idx.resolve(ticker) == keys
    unsplit = {ticker_of(k) for k in idx.inverted if "~" not in k}
    assert not unsplit & set(splits)
