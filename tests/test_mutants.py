"""Negative controls: do the checks catch plausible broken implementations?

Each ``check_*`` function holds the known-answer assertions used elsewhere in
the suite. The test passes the real implementation (must pass) and several
deliberately wrong versions (each must FAIL the check). The wrong versions
live only in this test file, as test doubles; nothing in ``src/`` uses them.
"""

from collections import defaultdict

import pytest

from helpers import make_etf
from etf_analyzer import concentration, index as idxmod, overlap
from etf_analyzer.index import HoldingsIndex
from etf_analyzer.portfolio import Portfolio

A = make_etf("A", {"X": 0.10, "Y": 0.85}, {"X": "Tech", "Y": "Energy"})
B = make_etf("B", {"X": 0.20, "W": 0.78}, {"X": "Tech"})          # W sector Unknown
C = make_etf("C", {"X": 0.40, "V": 0.60}, {"X": "Tech", "V": "Utilities"})
FUNDS = {"A": A, "B": B, "C": C}
INDEX = HoldingsIndex(FUNDS)
ALLOC = {"A": 0.6, "B": 0.4}


# --- checks ------------------------------------------------------------------
def check_exposures(fn):
    x = fn(INDEX, ALLOC)
    assert x["X"] == pytest.approx(0.14, abs=1e-12)          # 0.6*0.10 + 0.4*0.20
    assert x["Y"] == pytest.approx(0.51, abs=1e-12)
    assert x["W"] == pytest.approx(0.312, abs=1e-12)
    assert sum(x.values()) == pytest.approx(0.962, abs=1e-12)  # cash not renormalised away


def check_inverted(build):
    inv = build(INDEX.forward)
    assert inv["X"] == {"A": 0.10, "B": 0.20, "C": 0.40}
    assert inv["V"] == {"C": 0.60} and "Q" not in inv


def check_jaccard(fn):
    assert fn({"X", "Y"}, {"X", "W"}) == pytest.approx(1 / 3)
    assert fn({"X", "Y"}, {"X", "Y"}) == 1.0


def check_hhi(fn_hhi, fn_eff):
    x = {"X": 0.45, "Y": 0.27, "Z": 0.18}           # 10 % cash; shares 0.5/0.3/0.2
    assert fn_hhi(x) == pytest.approx(0.38)
    assert fn_eff(x) == pytest.approx(1 / 0.38)


def check_sectors(fn):
    x = Portfolio(ALLOC).exposures(INDEX)
    s = fn(INDEX, x)
    assert s["Unknown"] == pytest.approx(0.312)
    assert sum(s.values()) == pytest.approx(sum(x.values()))


# --- real implementations pass -----------------------------------------------
def test_real_implementations_pass_every_check():
    check_exposures(lambda i, a: Portfolio(a).exposures(i))
    check_inverted(idxmod.build_inverted)
    check_jaccard(overlap.jaccard)
    check_hhi(concentration.hhi, concentration.effective_n)
    check_sectors(concentration.sector_exposure)


# --- broken implementations fail ---------------------------------------------
def _overwrite(i, alloc):                 # later fund overwrites instead of adding
    out = {}
    for e, a in alloc.items():
        for t, w in i.forward[e].items():
            out[t] = a * w
    return out


def _average(i, alloc):                   # simple average of fund weights
    seen = defaultdict(list)
    for e in alloc:
        for t, w in i.forward[e].items():
            seen[t].append(w)
    return {t: sum(v) / len(v) for t, v in seen.items()}


def _adds_allocation(i, alloc):           # a + w instead of a * w
    out = defaultdict(float)
    for e, a in alloc.items():
        for t, w in i.forward[e].items():
            out[t] += a + w
    return out


def _percent_units(i, alloc):             # allocations left in percent
    return Portfolio({e: 100 * a for e, a in alloc.items()}).exposures(i)


def _renormalised(i, alloc):              # silently scales stocks to 100 %
    x = Portfolio(alloc).exposures(i)
    s = sum(x.values())
    return {t: v / s for t, v in x.items()}


@pytest.mark.parametrize("broken", [_overwrite, _average, _adds_allocation, _percent_units, _renormalised])
def test_exposure_check_catches(broken):
    with pytest.raises(AssertionError):
        check_exposures(broken)


def _inverted_last_write_wins(forward):   # ticker -> only the last ETF seen
    inv = {}
    for e, h in forward.items():
        for t, w in h.items():
            inv[t] = {e: w}
    return inv


def _inverted_skips_last_fund(forward):   # off-by-one over funds
    return idxmod.build_inverted(dict(list(forward.items())[:-1]))


@pytest.mark.parametrize("broken", [_inverted_last_write_wins, _inverted_skips_last_fund])
def test_inverted_index_check_catches(broken):
    with pytest.raises(AssertionError):
        check_inverted(broken)


@pytest.mark.parametrize("broken", [
    lambda a, b: len(a & b) / (len(a) + len(b)),      # sum of sizes as denominator
    lambda a, b: len(a & b) / min(len(a), len(b)),    # overlap coefficient
    lambda a, b: float(len(a & b)),                   # raw count
])
def test_jaccard_check_catches(broken):
    with pytest.raises(AssertionError):
        check_jaccard(broken)


@pytest.mark.parametrize("bad_hhi, bad_eff", [
    (lambda x: sum((100 * v) ** 2 for v in x.values()), concentration.effective_n),   # percent units
    (lambda x: sum(v * v for v in x.values()), concentration.effective_n),            # not normalised
    (concentration.hhi, lambda x: float(len(x))),                                     # count, not effective N
])
def test_hhi_check_catches(bad_hhi, bad_eff):
    with pytest.raises(AssertionError):
        check_hhi(bad_hhi, bad_eff)


def _sectors_drop_unknown(i, x):          # missing sector treated as zero exposure
    s = concentration.sector_exposure(i, x)
    s.pop("Unknown", None)
    return s


def test_sector_check_catches_dropped_unknown():
    with pytest.raises((AssertionError, KeyError)):
        check_sectors(_sectors_drop_unknown)
