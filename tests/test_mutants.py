"""Negative controls: does the real test suite catch plausible broken code?

Each case below swaps one production function for a plausible wrong version
(with pytest's ``monkeypatch``, so the change lasts for that test only) and
then runs the project's own known-answer tests against it. At least one of
those tests must fail. The wrong versions live only in this file; nothing in
``src/`` uses them.
"""

import inspect
from collections import defaultdict

import pytest

import test_concentration as tc
import test_index as ti
import test_overlap as to
import test_portfolio as tp
from helpers import build_ab_index, build_cash_index
from etf_analyzer import concentration, index as idxmod, overlap
from etf_analyzer.portfolio import Portfolio

FIXTURES = {"ab_index": build_ab_index, "cash_index": build_cash_index}


def suite_fails(tests) -> bool:
    """Run test functions (building their fixtures fresh); True if any fails."""
    for test in tests:
        kwargs = {name: FIXTURES[name]() for name in inspect.signature(test).parameters}
        try:
            test(**kwargs)
        except Exception:  # an assertion or a crash both count as "caught"
            return True
    return False


EXPOSURE_TESTS = [tp.test_proposal_example_exposures,
                  tp.test_overlapping_stock_is_allocation_weighted_sum_not_average,
                  tp.test_single_etf_portfolio_reproduces_fund_weights,
                  tp.test_exposure_conservation_and_residual_is_not_renormalized]
INDEX_TESTS = [ti.test_forward_and_inverted_contain_the_same_pairs,
               ti.test_stock_in_several_etfs_returns_every_holder_with_its_own_weight]
OVERLAP_TESTS = [to.test_proposal_example_jaccard_and_weighted_overlap,
                 to.test_identical_funds_overlap_fully,
                 to.test_weighted_overlap_uses_equity_normalized_weights]
CONCENTRATION_TESTS = [tc.test_proposal_example_hhi_and_effective_n,
                       tc.test_hhi_normalizes_to_equity_shares_and_uses_fractions,
                       tc.test_sector_exposure_keeps_unknown_in_denominator]


def test_real_implementations_pass():
    assert not suite_fails(EXPOSURE_TESTS + INDEX_TESTS + OVERLAP_TESTS + CONCENTRATION_TESTS)


# --- exposure engine -----------------------------------------------------------
def _overwrite(self, index):              # later fund overwrites instead of adding
    out = {}
    for e, a in self.allocations.items():
        for t, w in index.forward[e].items():
            out[t] = a * w
    return out


def _average(self, index):                # simple average of fund weights
    seen = defaultdict(list)
    for e in self.allocations:
        for t, w in index.forward[e].items():
            seen[t].append(w)
    return {t: sum(v) / len(v) for t, v in seen.items()}


def _adds_allocation(self, index):        # a + w instead of a * w
    out = defaultdict(float)
    for e, a in self.allocations.items():
        for t, w in index.forward[e].items():
            out[t] += a + w
    return dict(out)


def _percent_units(self, index):          # allocations left in percent
    out = defaultdict(float)
    for e, a in self.allocations.items():
        for t, w in index.forward[e].items():
            out[t] += 100 * a * w
    return dict(out)


_REAL_EXPOSURES = Portfolio.exposures


def _renormalised(self, index):           # silently scales stocks to 100 %
    x = _REAL_EXPOSURES(self, index)
    s = sum(x.values())
    return {t: v / s for t, v in x.items()}


@pytest.mark.parametrize("broken", [_overwrite, _average, _adds_allocation, _percent_units, _renormalised])
def test_exposure_tests_catch(broken, monkeypatch):
    monkeypatch.setattr(Portfolio, "exposures", broken)
    assert suite_fails(EXPOSURE_TESTS)


# --- inverted index ------------------------------------------------------------
def _inverted_last_write_wins(forward):   # key -> only the last ETF seen
    inv = {}
    for e, h in forward.items():
        for t, w in h.items():
            inv[t] = {e: w}
    return inv


_REAL_BUILD = idxmod.build_inverted


def _inverted_skips_last_fund(forward):   # off-by-one over funds
    return _REAL_BUILD(dict(list(forward.items())[:-1]))


@pytest.mark.parametrize("broken", [_inverted_last_write_wins, _inverted_skips_last_fund])
def test_index_tests_catch(broken, monkeypatch):
    monkeypatch.setattr(idxmod, "build_inverted", broken)
    assert suite_fails(INDEX_TESTS)


# --- overlap -------------------------------------------------------------------
@pytest.mark.parametrize("broken", [
    lambda common, a, b: common / (a + b) if a + b else 0.0,          # sum of sizes as denominator
    lambda common, a, b: common / min(a, b) if min(a, b) else 0.0,    # overlap coefficient
    lambda common, a, b: float(common),                               # raw count
])
def test_jaccard_tests_catch(broken, monkeypatch):
    monkeypatch.setattr(overlap, "jaccard_from_counts", broken)
    assert suite_fails(OVERLAP_TESTS)


def test_weighted_overlap_on_raw_weights_is_caught(monkeypatch):
    # Uses h (total-fund weights) instead of q (equity-normalised).
    def raw(index, a, b):
        return overlap._result(a, b, index.forward[a], index.forward[b])
    monkeypatch.setattr(overlap, "overlap", raw)
    monkeypatch.setattr(to, "overlap", raw)
    assert suite_fails(OVERLAP_TESTS)


# --- concentration -------------------------------------------------------------
@pytest.mark.parametrize("name, broken", [
    ("hhi", lambda x: sum((100 * v) ** 2 for v in x.values())),        # percent units
    ("hhi", lambda x: sum(v * v for v in x.values())),                 # not normalised
    ("effective_n_from_hhi", lambda h: h),                             # forgot the reciprocal
])
def test_concentration_tests_catch(name, broken, monkeypatch):
    monkeypatch.setattr(concentration, name, broken)
    monkeypatch.setattr(tc, name, broken, raising=False)
    assert suite_fails(CONCENTRATION_TESTS)


_REAL_SECTORS = concentration.sector_exposure


def _sectors_drop_unknown(index, x):      # missing sector treated as zero exposure
    s = _REAL_SECTORS(index, x)
    s.pop("Unknown", None)
    return s


def test_sector_tests_catch_dropped_unknown(monkeypatch):
    monkeypatch.setattr(concentration, "sector_exposure", _sectors_drop_unknown)
    monkeypatch.setattr(tc, "sector_exposure", _sectors_drop_unknown)
    assert suite_fails(CONCENTRATION_TESTS)
