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
> it owns 2,409 different securities. But look at *effective holdings*: 41.9.
> Effective holdings is one over the HHI — the number of equal-weight stocks
> with the same concentration. The 'What this shows' box is generated from
> these numbers, no AI involved: 659 of my 3,068 positions are repeats, and the
> best single fund in the mix, ITOT, alone has 65 effective holdings."

**Action:** Concentration & Comparison page (Portfolio B defaults to IVV 100 %).

> "Here I compare it with just holding IVV — the box at the top says it in one
> sentence. IVV alone has 505 stocks but effective holdings of 51.4 and a
> top-10 share of 35.8 percent. My three-fund
> mix has *more* stocks, but its top-10 share goes up to 41.8 percent. Adding the
> growth fund doubled down on Apple, Microsoft and Nvidia."

**Action:** ETF Overlap page. The pair detail (IVV vs ITOT) is at the top; then scroll down to the weighted-overlap heatmap.

> "The overlap page explains why. IVV and ITOT share only 21 percent of their
> names — that's Jaccard — but 89 percent of their money — that's weighted
> overlap, the sum of the smaller weight for each shared stock. ITOT's extra
> 1,900 names are tiny. The heatmap below shows the same comparison for all
> eighteen funds."

**Action:** Stock Lookup page, type `NVDA` (then `AAPL`).

> "Stock Lookup answers: which of my funds hold Nvidia, and how much does each
> one add to my exposure? It reads this from the inverted index. Each
> contribution is my allocation times the fund's weight, and they add up to
> my total exposure."

## Part 2 — DS&A decision (≈ 1:00)

**Action:** In the sidebar, open **Technical evaluation** → Algorithm Benchmark.

> "The core structure is an inverted index: a dictionary from stock to a
> dictionary of ETF and weight, built once from the forward index, ETF to
> stock to weight. The top of this page shows the idea for Apple: a full scan
> reads all 13,171 records, probing asks each of the 18 funds, and the index
> does one lookup and reads the 13 funds that hold it. In Big-O terms that is
> O(N), O(E) and O(1 + k) after an O(N) build — the complexity table just
> below lists every operation.
> Measured on my real data: 0.21 microseconds per lookup with the index, 1.5
> with probing, 400 with the scan. For one search a user would not notice — I
> say that in the SPEC. So I also measured a controlled workload: the core of
> the exposure table — exposures, sorting, and one lookup per stock. For my
> default portfolio that takes 2.2 milliseconds with the index, 6.3 with
> probing, and almost a second with the scan. The complete production function,
> with names and sectors, takes about 6 milliseconds with the index, and I did
> not benchmark the page rendering itself. Against probing, the index is only a
> few times faster here and costs 1.6 milliseconds and 0.76 megabytes to build; its
> advantage grows with the number of funds — in my synthetic test with a
> million records and 2,000 funds, probing takes 185 microseconds while the
> index stays under one."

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
> tickers. If, say, the engine overwrote a weight instead of adding it, the
> exposure would be off by far more than 1e-10 and this fails — and
> test_mutants.py swaps in broken versions like that and shows my real tests
> fail on every one of them."

## Part 4 — One limitation (≈ 0:25)

> "One limitation: iShares files have no CUSIP or ISIN, so a security is
> identified by its ticker plus its name. When funds use one ticker for two
> different things — ADRO is a company's shares in one fund and its CVR in
> another — I keep them apart instead of adding them up. But if two funds used
> the same ticker for different securities with the *same* name, my system
> could not tell them apart. Also, HHI measures how concentrated the weights
> are; it is not volatility or VaR."

(End — about 4:00.)
