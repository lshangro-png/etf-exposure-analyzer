"""Forward/inverted index correctness, baseline agreement and updates (SPEC C)."""

import pytest

from helpers import make_etf, random_etfs
from etf_analyzer.index import HoldingsIndex


def test_forward_and_inverted_contain_the_same_pairs(ab_index):
    fwd = {(e, t, w) for e, h in ab_index.forward.items() for t, w in h.items()}
    inv = {(e, t, w) for t, h in ab_index.inverted.items() for e, w in h.items()}
    assert fwd == inv
    assert ab_index.inverted == {"X": {"A": 0.5, "B": 0.8}, "Y": {"A": 0.5}, "Z": {"B": 0.2}}
    assert (ab_index.num_etfs, ab_index.num_records, ab_index.num_securities) == (2, 4, 3)


def test_stock_in_several_etfs_returns_every_holder_with_its_own_weight(ab_index):
    assert ab_index.holders("X") == {"A": 0.5, "B": 0.8}


def test_absent_and_blank_tickers_return_empty(ab_index):
    for t in ("NOPE", "", "   "):
        assert ab_index.holders(t) == {}
        assert ab_index.holders_probe(t) == {}
        assert ab_index.holders_scan(t) == {}


def test_query_input_is_normalized_like_the_loader(ab_index):
    assert ab_index.holders(" x ") == ab_index.holders("X")


def test_query_returns_copy_so_callers_cannot_corrupt_index(ab_index):
    ab_index.holders("X")["A"] = 99
    assert ab_index.inverted["X"]["A"] == 0.5


@pytest.mark.parametrize("seed", range(20))
def test_three_methods_agree_on_random_overlapping_funds(seed):
    idx = HoldingsIndex(random_etfs(seed))
    for t in list(idx.inverted) + ["ABSENT", "S999"]:
        inv = idx.holders(t)
        assert inv == idx.holders_probe(t) == idx.holders_scan(t)


def test_add_and_remove_keep_index_equal_to_a_fresh_build():
    funds = random_etfs(7)
    idx = HoldingsIndex({k: v for k, v in funds.items() if k != "F3"})
    idx.add_etf(funds["F3"])
    assert idx.inverted == HoldingsIndex(funds).inverted
    idx.remove_etf("F3")
    rebuilt = HoldingsIndex({k: v for k, v in funds.items() if k != "F3"})
    assert idx.inverted == rebuilt.inverted
    assert all(idx.inverted.values())  # no empty entries left behind
    assert idx.records and sorted(idx.records) == sorted(rebuilt.records)


def test_replacing_a_fund_drops_its_old_holdings():
    idx = HoldingsIndex({"A": make_etf("A", {"X": 0.5, "Y": 0.5})})
    idx.add_etf(make_etf("A", {"Z": 1.0}))
    assert idx.holders("X") == {} and idx.holders("Z") == {"A": 1.0}


def test_normalized_weights_sum_to_one_and_keep_ratios(cash_index):
    q = cash_index.normalized("A")
    assert sum(q.values()) == pytest.approx(1.0)
    assert q["X"] == pytest.approx(0.10 / 0.95)


def test_security_info_uses_largest_weight_holder(ab_index):
    assert ab_index.security_info("X") == ("X CORP", "Tech")
    with pytest.raises(KeyError):
        ab_index.security_info("NOPE")


def test_empty_index_rejected():
    with pytest.raises(ValueError):
        HoldingsIndex({})


def test_public_views_are_read_only(ab_index):
    with pytest.raises(TypeError):
        ab_index.forward["A"]["X"] = 1.0
    with pytest.raises(TypeError):
        ab_index.inverted["X"]["A"] = 1.0
    with pytest.raises(TypeError):
        ab_index.inverted["NEW"] = {}
    assert isinstance(ab_index.records, tuple)


def test_removing_every_fund_leaves_an_empty_consistent_index(ab_index):
    ab_index.remove_etf("A")
    assert ab_index.holders("Y") == {} and ab_index.holders("X") == {"B": 0.8}
    ab_index.remove_etf("b")                     # input normalised
    assert (ab_index.num_etfs, ab_index.num_records, ab_index.num_securities) == (0, 0, 0)
    assert ab_index.holders("X") == ab_index.holders_probe("X") == ab_index.holders_scan("X") == {}
    with pytest.raises(KeyError):
        ab_index.remove_etf("A")
    ab_index.add_etf(make_etf("C", {"X": 1.0}))  # usable again after being emptied
    assert ab_index.holders("X") == {"C": 1.0}
