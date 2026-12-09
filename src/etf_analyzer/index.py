"""Forward index, inverted index, and the two baseline lookups they are compared with.

Terminology (also used in SPEC.md):
    E  number of ETFs loaded
    N  total holding records = sum over ETFs of the number of holdings
    U  number of distinct securities (security keys)
    k  number of ETFs that hold the queried security (0 if absent)

Three ways to answer "which ETFs hold security t, and at what weight?":

* ``query_inverted`` -- one hash lookup in ``key -> {etf -> weight}``;
  O(1 + k) average time.
* ``query_probe``    -- baseline B2: one hash lookup in each ETF's own
  ``{key -> weight}`` dict; O(E).
* ``query_scan``     -- baseline B1: walk the flat list of N
  ``(etf, key, weight)`` records; O(N).

All three must return exactly the same ``{etf: weight}`` mapping; that is
the stock-search contract checked by the falsification test.

Security keys (SPEC 2.6). The files carry no CUSIP/ISIN, so a security is
identified by its ticker. When funds use one ticker for securities whose
``canonical_name`` differs (e.g. ``ADRO`` = Chinook Therapeutics shares in
one fund and the Chinook CVR in another), the ticker is *split*: every
variant gets the key ``"TICKER~CANONICAL NAME"`` and the variants are never
added together. Harmless spelling differences ("Apple Inc." / "APPLE INC")
have the same canonical name and stay one security under the plain ticker.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from types import MappingProxyType

from .models import ETF, canonical_name

Forward = Mapping[str, Mapping[str, float]]
Inverted = Mapping[str, Mapping[str, float]]
Record = tuple[str, str, float]
SPLIT_MARK = "~"


def normalize_ticker(ticker: str) -> str:
    """Apply the loader's identifier rule (strip + upper-case) to user input."""
    return ticker.strip().upper()


def ticker_of(key: str) -> str:
    """The ticker part of a security key ("ADRO~CHINOOK THERAPEUTICS CVR" -> "ADRO")."""
    return key.split(SPLIT_MARK, 1)[0]


def name_counts(etfs: Mapping[str, ETF]) -> dict[str, Counter]:
    """ticker -> {canonical name -> number of funds using it}. O(N)."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for etf in etfs.values():
        for t, h in etf.holdings.items():
            counts[t][canonical_name(h.name)] += 1
    return counts


def security_keys(etf: ETF, split: set[str]) -> dict[str, str]:
    """ticker -> security key for one fund, given the set of split tickers."""
    return {t: f"{t}{SPLIT_MARK}{canonical_name(h.name)}" if t in split else t
            for t, h in etf.holdings.items()}


def build_inverted(forward: Forward) -> dict[str, dict[str, float]]:
    """Invert a forward index: key -> ETF -> weight. O(N) time, O(N) space."""
    inverted: dict[str, dict[str, float]] = defaultdict(dict)
    for etf, holdings in forward.items():
        for key, weight in holdings.items():
            inverted[key][etf] = weight
    return dict(inverted)


def build_records(forward: Forward) -> list[Record]:
    """Flatten a forward index into a list of (etf, key, weight) rows. O(N)."""
    return [(etf, k, w) for etf, holdings in forward.items() for k, w in holdings.items()]


def query_inverted(inverted: Inverted, key: str) -> dict[str, float]:
    """Chosen method: one dictionary lookup, then copy the k entries."""
    return dict(inverted.get(key, {}))


def query_probe(forward: Forward, key: str) -> dict[str, float]:
    """Baseline B2: probe each ETF's holdings dictionary (E lookups)."""
    result = {}
    for etf, holdings in forward.items():
        weight = holdings.get(key)
        if weight is not None:
            result[etf] = weight
    return result


def query_scan(records: list[Record], key: str) -> dict[str, float]:
    """Baseline B1: exhaustive scan of all N holding records."""
    return {etf: w for etf, k, w in records if k == key}


class HoldingsIndex:
    """Forward and inverted views over a set of cleaned ETFs.

    Invariants:
        * ``forward[e][k] == inverted[k][e]`` for every (e, k) pair, and the
          two indexes contain exactly the same N pairs; ``records`` holds the
          same N pairs as a flat list.
        * Every inner mapping of ``inverted`` is non-empty, so
          ``len(inverted) == U``.
        * Keys follow the split rule in the module docstring, computed over
          the funds currently loaded.
        * Weights are fractions of each fund's total market value, copied
          unchanged from ``Holding.weight`` (no renormalisation).

    Encapsulation: ``etfs``, ``forward`` and ``inverted`` are read-only views
    (``MappingProxyType``, inner mappings included) and ``records`` returns a
    tuple copy, so callers cannot break the invariants by mutation. The only
    mutators are ``add_etf`` and ``remove_etf``. ``ETF`` objects are treated
    as immutable once loaded (precondition, not enforced).
    """

    def __init__(self, etfs: Mapping[str, ETF]):
        if not etfs:
            raise ValueError("at least one ETF is required")
        self._rebuild(dict(etfs))

    def _rebuild(self, etfs: dict[str, ETF]) -> None:
        """Build every structure from scratch: O(N)."""
        self._etfs = etfs
        self._names = name_counts(etfs)
        self._split = {t for t, c in self._names.items() if len(c) > 1}
        self._fwd = {e: {k: etf.holdings[t].weight for t, k in security_keys(etf, self._split).items()}
                     for e, etf in etfs.items()}
        self._inv = build_inverted(self._fwd)
        self._records = build_records(self._fwd)
        self._fwd_view = {e: MappingProxyType(h) for e, h in self._fwd.items()}
        self._inv_view = {k: MappingProxyType(h) for k, h in self._inv.items()}

    # --- read-only views ---------------------------------------------------
    @property
    def etfs(self) -> Mapping[str, ETF]:
        return MappingProxyType(self._etfs)

    @property
    def forward(self) -> Forward:
        """ETF -> security key -> weight (read-only)."""
        return MappingProxyType(self._fwd_view)

    @property
    def inverted(self) -> Inverted:
        """Security key -> ETF -> weight (read-only)."""
        return MappingProxyType(self._inv_view)

    @property
    def records(self) -> tuple[Record, ...]:
        """Flat (etf, key, weight) records used by baseline B1 (a copy, O(N))."""
        return tuple(self._records)

    # --- updates -------------------------------------------------------------
    def add_etf(self, etf: ETF) -> None:
        """Add (or replace) one fund with h holdings.

        Usual case O(h): update the per-ticker name counts, then h inserts into
        the forward and inverted indexes and h appends to the flat record
        list. Replacing a fund with the same ticker runs ``remove_etf`` first.
        If the new fund changes which tickers are split (a ticker gains a
        second canonical name), keys of funds already loaded change, so
        everything is rebuilt: O(N).
        """
        if etf.ticker in self._etfs:
            self.remove_etf(etf.ticker)
        self._etfs = {**self._etfs, etf.ticker: etf}
        if self._update_names(etf, +1):
            self._rebuild(self._etfs)
            return
        fwd = {k: etf.holdings[t].weight for t, k in security_keys(etf, self._split).items()}
        self._fwd[etf.ticker] = fwd
        self._fwd_view[etf.ticker] = MappingProxyType(fwd)
        for k, w in fwd.items():
            if k not in self._inv:
                self._inv[k] = {}
                self._inv_view[k] = MappingProxyType(self._inv[k])
            self._inv[k][etf.ticker] = w
        self._records.extend((etf.ticker, k, w) for k, w in fwd.items())

    def remove_etf(self, ticker: str) -> None:
        """Remove one fund with h holdings.

        Cost: O(h) for the name counts and the forward and inverted indexes,
        plus O(N) to filter the flat record list kept for baseline B1. Empty
        inverted entries are deleted so ``len(inverted) == U`` holds. If the
        removal un-splits a ticker, everything is rebuilt (O(N)). Removing
        the last fund leaves an empty index (E = N = U = 0). Raises KeyError
        if the fund is not loaded.
        """
        ticker = normalize_ticker(ticker)
        etf = self._etfs[ticker]
        self._etfs = {e: v for e, v in self._etfs.items() if e != ticker}
        if self._update_names(etf, -1):
            self._rebuild(self._etfs)
            return
        del self._fwd_view[ticker]
        for k in self._fwd.pop(ticker):
            del self._inv[k][ticker]
            if not self._inv[k]:
                del self._inv[k], self._inv_view[k]
        self._records = [r for r in self._records if r[0] != ticker]

    def _update_names(self, etf: ETF, sign: int) -> bool:
        """Add (+1) or remove (-1) one fund's names from the per-ticker counts.
        O(h). Returns True if the set of split tickers changed."""
        changed = False
        for t, h in etf.holdings.items():
            counts = self._names[t]
            was_split = len(counts) > 1
            c = canonical_name(h.name)
            counts[c] += sign
            if counts[c] <= 0:
                del counts[c]
            if not counts:
                del self._names[t]
            changed |= (len(counts) > 1) != was_split
        return changed

    # --- weight views --------------------------------------------------------
    def equity_total(self, etf: str) -> float:
        """Sum of h over the fund's kept equity holdings (equity coverage)."""
        return sum(self._fwd[etf].values())

    def normalized(self, etf: str) -> dict[str, float]:
        """Equity-normalised weights q = h / equity_total; sums to 1. O(h).
        Used for weighted overlap only, and labelled as such in the UI."""
        total = self.equity_total(etf)
        return {k: w / total for k, w in self._fwd[etf].items()} if total > 0 else {}

    # --- sizes -------------------------------------------------------------
    @property
    def num_etfs(self) -> int:
        """E."""
        return len(self._fwd)

    @property
    def num_records(self) -> int:
        """N."""
        return len(self._records)

    @property
    def num_securities(self) -> int:
        """U."""
        return len(self._inv)

    # --- stock search ------------------------------------------------------
    def holders(self, key: str) -> dict[str, float]:
        """ETFs holding security ``key`` -> weight, via the inverted index."""
        return query_inverted(self._inv, normalize_ticker(key))

    def holders_probe(self, key: str) -> dict[str, float]:
        """Same answer via baseline B2 (per-ETF dictionary probes)."""
        return query_probe(self._fwd, normalize_ticker(key))

    def holders_scan(self, key: str) -> dict[str, float]:
        """Same answer via baseline B1 (full scan of all records)."""
        return query_scan(self._records, normalize_ticker(key))

    def resolve(self, query: str) -> list[str]:
        """Security keys a user's ticker refers to: ``[query]`` if it is a key,
        every variant of a split ticker (sorted), or ``[]`` if not held."""
        q = normalize_ticker(query)
        if q in self._inv:
            return [q]
        if q in self._split:
            return sorted(k for k in self._inv if ticker_of(k) == q)
        return []

    # --- security metadata -------------------------------------------------
    def security_info(self, key: str) -> tuple[str, str]:
        """(name, sector) taken from the fund that holds ``key`` at the
        largest weight (ties broken by ETF ticker). O(k). KeyError if absent."""
        key = normalize_ticker(key)
        holders = self._inv[key]
        etf = min(holders, key=lambda e: (-holders[e], e))
        h = self._etfs[etf].holdings[ticker_of(key)]
        return h.name, h.sector

    def split_report(self) -> dict[str, list[str]]:
        """Split tickers -> the security keys they were split into."""
        out: dict[str, list[str]] = defaultdict(list)
        for k in self._inv:
            if SPLIT_MARK in k:
                out[ticker_of(k)].append(k)
        return {t: sorted(keys) for t, keys in sorted(out.items())}

    def name_variants(self) -> dict[str, set[str]]:
        """Keys whose holders spell the name differently but canonically the
        same (merged as one security, e.g. "Apple Inc." / "APPLE INC")."""
        out = {}
        for k, holders in self._inv.items():
            names = {self._etfs[e].holdings[ticker_of(k)].name for e in holders}
            if len(names) > 1:
                out[k] = names
        return out

    def search(self, prefix: str, limit: int = 20) -> list[str]:
        """Security keys starting with ``prefix`` (for the UI's search hint)."""
        p = normalize_ticker(prefix)
        return sorted(k for k in self._inv if k.startswith(p))[:limit]
