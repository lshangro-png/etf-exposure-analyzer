# Rubric self-assessment (spec §6.1)

Honest estimate against the written rubric; the grader decides. A needs
Minimum in all five and Strong or better in at least four.

| Category | Estimated tier | Main evidence | What is weaker / not met |
|---|---|---|---|
| Source and Structure | **Strong** (some Exceptional elements) | 18 real funds from official files; genuine cleaning (two layouts, rounded weights recomputed, swaps/warrants/CVRs, ticker collisions SOC/ADRO/JPM, with a documented ticker + canonical-name identity rule that keeps different securities apart) — `loader.py`, `index.py`, SPEC §2; domain classes `Holding`, `ETF`, `CleaningReport`, `HoldingsIndex`, `Portfolio`, `PortfolioAnalyzer`, `FundamentalsClient` with invariants; UI separated from calculations | One data source family (iShares), so "multiple datasets" rests on many funds plus the optional SEC source. Exceptional asks that the DS&A choice be *the reason the project works*; here the index is clearly useful (exposure table, lookup) but a per-ETF probe would also work at today's scale — SPEC says so |
| Contract and Spec | **Strong → Exceptional** | SPEC §1 lists guarantees G1–G8 each tied to a test file and limitations L1–L8; §2 defines every field, rule and weight basis precisely; §3 names inputs/scales where methods differ with measured numbers; §4 falsification line checked by a dedicated test | Exactness depends on keeping SPEC numbers in sync if data are re-downloaded (they describe the 2026-12-07 snapshot) |
| Eval Quality | **Exceptional (likely)** | 184 tests; known-answer financial fixtures (65/25/10, 14 %); agreement of three lookup methods on 20 random fund sets; falsification test on synthetic + real data; `test_mutants.py` patches 15 plausible broken implementations into the production code and shows the real known-answer tests fail on each; identity tests for genuine collisions vs harmless name variants; edge cases (empty file, inf, missing sector, invalid allocations, absent tickers); Streamlit `AppTest` page tests | Real-data tests and app tests skip if data are not downloaded (by design, since raw data are not committed); no property-based framework |
| Complexity and Scale | **Strong** (arguably Exceptional on evidence) | Complexity table for build / lookup / Q lookups / updates, with the full exposure-table cost separated from the lookup part; reproducible benchmark (medians, seed, environment saved) on real data E = 1…18 and four workloads; a controlled exposure-table workload measured with each method (2.15 / 6.33 / 968 ms), the complete production function timed separately; build and memory cost; break-even Q; update cost vs a full rebuild; labelled synthetic scaling to 10⁶ records | Real data (N = 13,171) are not large enough for the naive *probe* to fail: on the controlled exposure-table workload the index beats probing by only 2–3×; only the full scan is clearly too slow. SPEC states this instead of overclaiming |
| User and Insight | **Strong → Exceptional** | Streamlit app with 7 pages, shared sidebar portfolio, plain-English introduction, tooltips and method expanders, findings generated from the computed numbers, validation messages, charts, heatmaps, CSV export, data provenance page; non-obvious finding: IVV+ITOT+IVW holds 4.8× more stocks than IVV alone but has *lower* effective holdings (41.9 vs 51.4); Jaccard 0.21 vs weighted overlap 0.89 for IVV/ITOT | Not deployed publicly; experimental fundamentals page is off by default |

**Overall:** evidence supports Strong or better in all five categories, so
the A requirement (4 of 5 Strong) appears met with margin. The weakest claim
is Complexity and Scale at the Exceptional level.

## Remaining actions for the student
1. Review the final-review changes (AI_LOG Session 6) and write your own
   "kept / changed / why" for Session 6; confirm the Session 1 date and the
   ChatGPT models of Sessions 1 and 5, and whether you edited any code by hand.
2. Authorize pushing the final commit to GitHub (the Actions workflow then runs).
3. Record the 3–5 minute video (`docs/video_script.md`) and submit the repo
   link + video on Canvas.
4. Optional: set `SEC_USER_AGENT` and try the Fundamentals page if you want
   to show it; it is not needed for the rubric.
