# Video script (target 4 minutes; must be 3–5)

Order follows the Final Deliverables: (1) system running, (2) DS&A decision,
(3) falsification line + test, (4) one limitation. Numbers below come from
the 2026-12-07 snapshot; if you re-download data on a later date, read the
numbers off the screen instead.

**Before recording**
- Terminal 1: `cd etf-exposure-analyzer && source .venv/bin/activate`
- Terminal 2 (same folder, venv active) for pytest.
- Browser zoom 125 % or more; terminal font 18 pt or more.
- Sidebar portfolio left at the default: IVV 33.34 / ITOT 33.33 / IVW 33.33.

---

## Part 1 — The system running (≈ 1:45)

**Screen:** Terminal 1 → `streamlit run app.py`. Browser opens on *Portfolio Exposure*.

> "This is my ETF Exposure Analyzer. It loads the official holdings files of
> eighteen iShares ETFs — about thirteen thousand positions — and looks
> through a portfolio to the stocks underneath.
> My question was: does owning more ETFs really diversify you?
> In the sidebar I hold IVV, ITOT and IVW, one third each. That sounds diversified:
> it owns 2,409 different stocks. But look at *effective holdings*: 41.9.
> Effective holdings is one over the HHI — the number of equal-weight stocks
> with the same concentration. The info box compares this with the best single
> fund in the mix, ITOT, at 65."

**Action:** Concentration & Comparison page (Portfolio B defaults to IVV 100 %).

> "Here I compare it with just holding IVV. IVV alone has 505 stocks but
> effective holdings of 51.4 and a top-10 share of 35.8 percent. My three-fund
> mix has *more* stocks, but its top-10 share goes up to 41.8 percent. Adding the
> growth fund doubled down on Apple, Microsoft and Nvidia."

**Action:** ETF Overlap page. Point at the weighted-overlap heatmap, then the pair detail IVV vs ITOT.

> "The overlap page explains why. IVV and ITOT share only 21 percent of their
> names — that's Jaccard — but 89 percent of their money — that's weighted
> overlap, the sum of the smaller weight for each shared stock. ITOT's extra
> 1,900 names are tiny."

**Action:** Stock Lookup page, type `NVDA` (then `AAPL`).

> "Stock Lookup answers: which of my funds hold Nvidia, and how much does each
> one add to my exposure? It reads this from the inverted index. Each
> contribution is my allocation times the fund's weight, and they add up to
> my total exposure."

## Part 2 — DS&A decision (≈ 1:00)

**Action:** Algorithm Benchmark page.

> "The core structure is an inverted index: a dictionary from ticker to a
> dictionary of ETF and weight, built once from the forward index, ETF to
> ticker to weight. My SPEC compares it with two honest alternatives: scanning
> all N holding records, which is O(N) per lookup, and probing each ETF's
> dictionary, which is O(E). The index is O(1 + k), where k is the number of
> funds holding the stock, after an O(N) build.
> On my real data, N is 13,171. One lookup takes 0.21 microseconds with the
> index, 1.5 with probing, and 440 with the scan. For one search a user would
> not notice the difference — I say that in the SPEC. Where it matters is the
> exposure table: it needs a lookup for every security, about 3,000 per
> refresh. That's under a millisecond with the index but about 1.3 seconds with
> the scan, on every click. Against probing, the index costs 1.6 milliseconds and
> 0.76 megabytes to build and only pays off after about 1,200 lookups — but in my
> synthetic test with a million records and 2,000 funds, probing takes 181
> microseconds while the index stays under one."

## Part 3 — Falsification line (≈ 0:50)

**Screen:** open `SPEC.md`, section 4, and read it:

> "On any valid allocation, if the exposure engine reports a security exposure
> that differs by more than 10 to the minus 10 from the sum of allocation times
> holding weight computed independently by scanning the cleaned holdings, or if
> the inverted-index lookup returns a different set of ETFs or weights than
> that scan for any ticker, the system does not meet its spec."

**Screen:** open `tests/test_falsification.py`, scroll to `reference_exposures` and `test_falsification_line_on_real_snapshot`. Terminal 2:

```bash
python -m pytest tests/test_falsification.py -v
```

> "The reference implementation reads the cleaned holdings directly and shares
> no code with the engine or the index. It runs on 25 random synthetic fund
> sets and on the real snapshot: 11 portfolios and every one of the 3,031
> securities. If, say, the engine overwrote a weight instead of adding it, the
> exposure would be off by far more than 1e-10 and this fails — and
> test_mutants.py shows the checks do reject broken versions like that."

## Part 4 — One limitation (≈ 0:25)

> "One limitation: securities are matched by ticker, because iShares files have
> no CUSIP or ISIN. I handle the collisions I found — for example ITOT uses the
> ticker SOC for two different companies — but if two funds used the same
> ticker for different securities with the same name, my system would merge
> them and my tests would not catch it. Also, HHI measures how concentrated the
> weights are; it is not volatility or VaR."

(End — about 4:00.)
