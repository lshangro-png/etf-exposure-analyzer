"""EXPERIMENTAL optional extension: deterministic fundamentals from SEC EDGAR.

Status: parsing and growth rules are unit-tested offline with mocked
payloads. Live use is DISABLED unless the environment variable
``SEC_USER_AGENT`` is set to a real "Name email" contact, because SEC
rejects anonymous clients (www.sec.gov returned HTTP 403 to a generic agent
on 2026-12-08). No API key or payment is involved. The core ETF analysis
never imports this module's network code.

Data sources (official, free, public domain):
    https://www.sec.gov/files/company_tickers.json            ticker -> CIK
    https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json

What is computed, per company, from 10-K XBRL facts only:
    * latest fiscal-year revenue and net income (USD), period end, fiscal year
    * year-over-year growth vs the immediately preceding fiscal year
    * net margin = net income / revenue for the same period
    * the filing date (when the number became public) and the filing URL

Rules:
    * Annual = form 10-K or 10-K/A and a duration of 350-380 days.
    * When several filings report the same period, the EARLIEST filing is
      kept (the number as first published), with its ``filed`` date.
    * YoY growth needs a prior period ending 330-400 days earlier and a
      prior value > 0; otherwise it is ``None`` ("not meaningful").
    * Revenue uses the first concept in ``REVENUE_CONCEPTS`` that has an
      annual value; many banks and insurers report none of them, which is
      shown as missing, not estimated.

Network etiquette: one request at a time, at most ~6 per second, 30 s timeout,
two retries with back-off, and an on-disk JSON cache (data/cache/sec, not
committed) so repeated views make no new requests.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REVENUE_CONCEPTS = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                    "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax")
NET_INCOME_CONCEPT = "NetIncomeLoss"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
CONCEPT_URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{concept}.json"


@dataclass(frozen=True)
class AnnualFact:
    """One annual value as first reported.

    Invariants: ``end - start`` is 350-380 days; ``filed >= end``;
    ``form`` starts with "10-K"; ``value`` is in USD.
    """

    start: date
    end: date
    value: float
    fiscal_year: int | None
    form: str
    filed: date
    accession: str


@dataclass(frozen=True)
class Fundamentals:
    """Deterministic fundamentals for one company (fields may be None = missing)."""

    ticker: str
    cik: int | None
    revenue: AnnualFact | None
    revenue_prior: AnnualFact | None
    net_income: AnnualFact | None
    net_income_prior: AnnualFact | None
    revenue_concept: str | None
    note: str = ""

    @property
    def revenue_growth(self) -> float | None:
        return yoy_growth(self.revenue, self.revenue_prior)

    @property
    def net_income_growth(self) -> float | None:
        return yoy_growth(self.net_income, self.net_income_prior)

    @property
    def net_margin(self) -> float | None:
        """Net income / revenue when both exist for the same period end and revenue > 0."""
        if self.revenue and self.net_income and self.revenue.end == self.net_income.end and self.revenue.value > 0:
            return self.net_income.value / self.revenue.value
        return None

    @property
    def periods_match(self) -> bool | None:
        """True if revenue and net income are for the same fiscal period end,
        False if they differ (e.g. the revenue concept stopped being reported),
        None if either is missing."""
        if self.revenue is None or self.net_income is None:
            return None
        return self.revenue.end == self.net_income.end

    def filing_url(self) -> str | None:
        """EDGAR folder of the filing that first reported the latest revenue (or net income)."""
        fact = self.revenue or self.net_income
        if fact is None or self.cik is None:
            return None
        return f"https://www.sec.gov/Archives/edgar/data/{self.cik}/{fact.accession.replace('-', '')}/"


def to_sec_ticker(ticker: str) -> str:
    """iShares writes share classes with a space ("BRK B"); SEC uses a dash ("BRK-B")."""
    return ticker.strip().upper().replace(" ", "-").replace(".", "-")


def annual_facts(concept_json: dict) -> list[AnnualFact]:
    """Annual USD facts from a companyconcept payload, one per period end
    (earliest filing kept), sorted by period end."""
    by_end: dict[date, AnnualFact] = {}
    for item in concept_json.get("units", {}).get("USD", []):
        form = str(item.get("form", ""))
        if not form.startswith("10-K") or "start" not in item or "end" not in item:
            continue
        try:
            start, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
            filed = date.fromisoformat(item["filed"])
            value = float(item["val"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 350 <= (end - start).days <= 380:
            continue
        fact = AnnualFact(start, end, value, item.get("fy"), form, filed, str(item.get("accn", "")))
        if end not in by_end or fact.filed < by_end[end].filed:
            by_end[end] = fact
    return [by_end[e] for e in sorted(by_end)]


def latest_pair(facts: list[AnnualFact]) -> tuple[AnnualFact | None, AnnualFact | None]:
    """(latest, immediately preceding) annual facts; prior is None unless its
    period ends 330-400 days before the latest one."""
    if not facts:
        return None, None
    latest = facts[-1]
    prior = facts[-2] if len(facts) >= 2 else None
    if prior is not None and not 330 <= (latest.end - prior.end).days <= 400:
        prior = None
    return latest, prior


def yoy_growth(cur: AnnualFact | None, prev: AnnualFact | None) -> float | None:
    """(cur - prev) / prev when both exist and prev > 0; otherwise None."""
    if cur is None or prev is None or prev.value <= 0:
        return None
    return (cur.value - prev.value) / prev.value


class FundamentalsClient:
    """Fetches and caches SEC EDGAR data and builds ``Fundamentals``.

    Invariants: a live client always has a non-empty contact User-Agent;
    every network response is written to ``cache_dir`` before it is used,
    and a cached file is never re-requested; requests are spaced by at least
    ``min_interval`` seconds. ``fetch_json`` may be replaced (tests pass a
    fake) so no test touches the network.
    """

    def __init__(self, cache_dir: str | Path, user_agent: str | None = None,
                 min_interval: float = 0.17, timeout: float = 30.0, retries: int = 2, fetch_json=None):
        self.cache_dir = Path(cache_dir)
        self.user_agent = user_agent or os.environ.get("SEC_USER_AGENT", "").strip()
        if not self.user_agent and fetch_json is None:
            raise ValueError('SEC requires a contact User-Agent: set SEC_USER_AGENT="Your Name you@example.com"')
        self.min_interval, self.timeout, self.retries = min_interval, timeout, retries
        self._last_request = 0.0
        self._fetch_json = fetch_json or self._http_json
        self._tickers: dict[str, int] | None = None

    # --- network + cache ---------------------------------------------------
    def _http_json(self, url: str):
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                req = urllib.request.Request(url, headers={"User-Agent": self.user_agent,
                                                           "Accept-Encoding": "identity"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                if err.code == 404:
                    return None  # concept not reported by this company
                last_error = err
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
                last_error = err
            time.sleep(1.0 * (attempt + 1))
        raise ConnectionError(f"SEC request failed after retries: {url} ({last_error})")

    def _cached(self, name: str, url: str):
        path = self.cache_dir / name
        if path.exists():
            return json.loads(path.read_text())
        data = self._fetch_json(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return data

    # --- public API ----------------------------------------------------------
    def cik_for(self, ticker: str) -> int | None:
        """SEC CIK for a ticker, or None if SEC's list has no match."""
        if self._tickers is None:
            raw = self._cached("company_tickers.json", TICKERS_URL) or {}
            self._tickers = {str(v["ticker"]).upper(): int(v["cik_str"]) for v in raw.values()}
        return self._tickers.get(to_sec_ticker(ticker))

    def concept(self, cik: int, concept: str) -> dict | None:
        return self._cached(f"CIK{cik:010d}_{concept}.json", CONCEPT_URL.format(cik=cik, concept=concept))

    def fundamentals(self, ticker: str) -> Fundamentals:
        """Build Fundamentals for one ticker; missing pieces become None with a note."""
        cik = self.cik_for(ticker)
        if cik is None:
            return Fundamentals(ticker, None, None, None, None, None, None, "no SEC CIK for this ticker")
        rev = rev_prior = None
        used = None
        for concept in REVENUE_CONCEPTS:
            facts = annual_facts(self.concept(cik, concept) or {})
            if facts:
                cand, cand_prior = latest_pair(facts)
                if rev is None or cand.end > rev.end:
                    rev, rev_prior, used = cand, cand_prior, concept
        ni, ni_prior = latest_pair(annual_facts(self.concept(cik, NET_INCOME_CONCEPT) or {}))
        note = "" if rev else "no annual revenue concept reported (common for banks/insurers)"
        return Fundamentals(ticker, cik, rev, rev_prior, ni, ni_prior, used, note)
