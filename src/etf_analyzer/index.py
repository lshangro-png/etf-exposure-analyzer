"""Forward index, inverted index, and the two baseline lookups they are compared with.

Terminology (also used in SPEC.md):
    E  number of ETFs loaded
    N  total holding records = sum over ETFs of the number of holdings
    U  number of distinct securities (tickers)
    k  number of ETFs that hold the queried security (0 if absent)

Three ways to answer "which ETFs hold ticker t, and at what weight?":

* ``query_inverted`` -- one hash lookup in ``ticker -> {etf -> weight}``;
  O(1 + k) average time.
* ``query_probe``    -- baseline B2: one hash lookup in each ETF's own
  ``{ticker -> weight}`` dict; O(E).
* ``query_scan``     -- baseline B1: walk the flat list of N
  ``(etf, ticker, weight)`` records; O(N).

All three must return exactly the same ``{etf: weight}`` mapping; that is
the stock-search contract checked by the falsification test.
"""

from __future__ import annotations

from collections import defaultdict

from .models import ETF

Forward = dict[str, dict[str, float]]
Inverted = dict[str, dict[str, float]]
Record = tuple[str, str, float]


def normalize_ticker(ticker: str) -> str:
    """Apply the loader's identifier rule (strip + upper-case) to user input."""
    return ticker.strip().upper()


def build_forward(etfs: dict[str, ETF]) -> Forward:
    """ETF -> ticker -> weight (fraction of that fund's total market value). O(N)."""
    return {name: {t: h.weight for t, h in etf.holdings.items()} for name, etf in etfs.items()}


def build_inverted(forward: Forward) -> Inverted:
    """Invert the forward index: ticker -> ETF -> weight. O(N) time, O(N) space."""
    inverted: dict[str, dict[str, float]] = defaultdict(dict)
    for etf, holdings in forward.items():
        for ticker, weight in holdings.items():
            inverted[ticker][etf] = weight
    return dict(inverted)


def build_records(forward: Forward) -> list[Record]:
    """Flatten the forward index into a list of (etf, ticker, weight) rows."""
    return [(etf, t, w) for etf, holdings in forward.items() for t, w in holdings.items()]


def query_inverted(inverted: Inverted, ticker: str) -> dict[str, float]:
    """Chosen method: one dictionary lookup, then copy the k entries."""
    return dict(inverted.get(ticker, {}))


def query_probe(forward: Forward, ticker: str) -> dict[str, float]:
    """Baseline B2: probe each ETF's holdings dictionary (E lookups)."""
    result = {}
    for etf, holdings in forward.items():
        weight = holdings.get(ticker)
        if weight is not None:
            result[etf] = weight
    return result


def query_scan(records: list[Record], ticker: str) -> dict[str, float]:
    """Baseline B1: exhaustive scan of all N holding records."""
    return {etf: w for etf, t, w in records if t == ticker}


class HoldingsIndex:
    """Forward and inverted views over a set of cleaned ETFs.

    Invariants:
        * ``forward[e][t] == inverted[t][e]`` for every (e, t) pair, and the
          two indexes contain exactly the same set of pairs (N of them).
        * Every inner dict of ``inverted`` is non-empty (only held tickers
          are keys), so ``len(inverted) == U``.
        * Weights are fractions of each fund's total market value, copied
          unchanged from ``Holding.weight`` (no renormalisation).
        * Queries return copies, so callers cannot corrupt the index; the
          only mutators are ``add_etf`` and ``remove_etf``, which keep the
          first three invariants.
    """

    def __init__(self, etfs: dict[str, ETF]):
        if not etfs:
            raise ValueError("at least one ETF is required")
        self.etfs = dict(etfs)
        self.forward: Forward = build_forward(self.etfs)
        self.inverted: Inverted = build_inverted(self.forward)
        self.records: list[Record] = build_records(self.forward)

    # --- updates -------------------------------------------------------------
    def add_etf(self, etf: ETF) -> None:
        """Add (or replace) one fund with h holdings: O(h) for the forward and
        inverted indexes and the flat record list. Replacing an existing fund
        first calls ``remove_etf`` (O(h_old) + O(N) for the record list)."""
        if etf.ticker in self.etfs:
            self.remove_etf(etf.ticker)
        self.etfs[etf.ticker] = etf
        self.forward[etf.ticker] = {t: h.weight for t, h in etf.holdings.items()}
        for t, w in self.forward[etf.ticker].items():
            self.inverted.setdefault(t, {})[etf.ticker] = w
        self.records.extend((etf.ticker, t, w) for t, w in self.forward[etf.ticker].items())

    def remove_etf(self, ticker: str) -> None:
        """Remove one fund: O(h) for the inverted index, O(N) to filter the
        flat record list (baseline B1 only). Empty inverted entries are
        deleted so ``len(inverted) == U`` still holds. KeyError if absent."""
        ticker = normalize_ticker(ticker)
        holdings = self.forward.pop(ticker)
        del self.etfs[ticker]
        for t in holdings:
            del self.inverted[t][ticker]
            if not self.inverted[t]:
                del self.inverted[t]
        self.records = [r for r in self.records if r[0] != ticker]

    # --- weight views --------------------------------------------------------
    def equity_total(self, etf: str) -> float:
        """Sum of h over the fund's kept equity holdings (equity coverage)."""
        return sum(self.forward[etf].values())

    def normalized(self, etf: str) -> dict[str, float]:
        """Equity-normalised weights q = h / equity_total; sums to 1.
        Used for weighted overlap only, and labelled as such in the UI."""
        total = self.equity_total(etf)
        return {t: w / total for t, w in self.forward[etf].items()} if total > 0 else {}

    # --- sizes -------------------------------------------------------------
    @property
    def num_etfs(self) -> int:
        """E."""
        return len(self.forward)

    @property
    def num_records(self) -> int:
        """N."""
        return len(self.records)

    @property
    def num_securities(self) -> int:
        """U."""
        return len(self.inverted)

    # --- stock search ------------------------------------------------------
    def holders(self, ticker: str) -> dict[str, float]:
        """ETFs holding ``ticker`` -> weight, via the inverted index."""
        return query_inverted(self.inverted, normalize_ticker(ticker))

    def holders_probe(self, ticker: str) -> dict[str, float]:
        """Same answer via baseline B2 (per-ETF dictionary probes)."""
        return query_probe(self.forward, normalize_ticker(ticker))

    def holders_scan(self, ticker: str) -> dict[str, float]:
        """Same answer via baseline B1 (full scan of all records)."""
        return query_scan(self.records, normalize_ticker(ticker))

    # --- security metadata -------------------------------------------------
    def security_info(self, ticker: str) -> tuple[str, str]:
        """(name, sector) taken from the fund that holds ``ticker`` at the
        largest weight (ties broken by ETF ticker). Raises KeyError if absent."""
        ticker = normalize_ticker(ticker)
        holders = self.inverted[ticker]
        etf = min(holders, key=lambda e: (-holders[e], e))
        h = self.etfs[etf].holdings[ticker]
        return h.name, h.sector

    def name_conflicts(self) -> dict[str, set[str]]:
        """Tickers that carry different security names in different funds."""
        conflicts = {}
        for ticker, holders in self.inverted.items():
            names = {self.etfs[e].holdings[ticker].name for e in holders}
            if len(names) > 1:
                conflicts[ticker] = names
        return conflicts

    def search(self, prefix: str, limit: int = 20) -> list[str]:
        """Tickers starting with ``prefix`` (for the UI's search box)."""
        p = normalize_ticker(prefix)
        return sorted(t for t in self.inverted if t.startswith(p))[:limit]
