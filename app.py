"""Streamlit dashboard: ETF Portfolio Exposure and Concentration Risk Analyzer.

Run with:  streamlit run app.py

Pages
    Portfolio Exposure          look-through stock exposure of the sidebar portfolio
    ETF Overlap                 Jaccard / weighted overlap matrices and pair detail
    Stock Lookup                inverted-index search: which ETFs hold a stock
    Concentration & Comparison  compare two portfolios' concentration
    Algorithm Benchmark         saved results of scripts/run_benchmark.py
    Data & Method               sources, as-of dates, cleaning report, definitions
    Fundamentals (experimental) SEC EDGAR revenue / net income for top holdings;
                                off unless SEC_USER_AGENT is set

All calculations live in src/etf_analyzer; this file only gathers input and
renders tables and charts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from etf_analyzer.concentration import PortfolioAnalyzer, compare, top_n  # noqa: E402
from etf_analyzer.index import HoldingsIndex, normalize_ticker  # noqa: E402
from etf_analyzer.loader import as_of_dates_consistent, load_snapshot  # noqa: E402
from etf_analyzer.overlap import common_holdings, overlap, overlap_matrix, unique_holdings  # noqa: E402
from etf_analyzer.portfolio import Portfolio, PortfolioError  # noqa: E402

st.set_page_config(page_title="ETF Exposure Analyzer", page_icon="📊", layout="wide")

BLUE, GREY = "#1f4e79", "#9aa5b1"
PAGES = ["Portfolio Exposure", "ETF Overlap", "Stock Lookup",
         "Concentration & Comparison", "Algorithm Benchmark", "Data & Method", "Fundamentals (experimental)"]


# ---------------------------------------------------------------- data ------
def _data_signature() -> tuple:
    raw = ROOT / "data" / "raw"
    return tuple(sorted((p.name, p.stat().st_mtime) for p in raw.glob("*_holdings.csv")))


@st.cache_resource(show_spinner="Loading holdings snapshot…")
def load(signature: tuple):
    etfs, funds, log = load_snapshot(ROOT)
    return (HoldingsIndex(etfs) if etfs else None), etfs, funds, log


def pct(x: float, digits: int = 2) -> str:
    return f"{100 * x:.{digits}f}%"


def bar_chart(df: pd.DataFrame, x: str, y: str, title: str, fmt: str = ".1%", color: str = BLUE, height: int | None = None):
    chart = (alt.Chart(df).mark_bar(color=color)
             .encode(x=alt.X(f"{x}:Q", title=None, axis=alt.Axis(format=fmt)),
                     y=alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
                     tooltip=[y, alt.Tooltip(f"{x}:Q", format=".3%")])
             .properties(title=title, height=height or max(140, 24 * len(df))))
    st.altair_chart(chart, use_container_width=True)


def heatmap(df: pd.DataFrame, value: str, title: str, order: list[str]):
    base = alt.Chart(df).encode(x=alt.X("ETF B:N", sort=order, title=None),
                                y=alt.Y("ETF A:N", sort=order, title=None))
    rect = base.mark_rect().encode(
        color=alt.Color(f"{value}:Q", scale=alt.Scale(scheme="blues", domain=[0, 1]), title=None),
        tooltip=["ETF A", "ETF B", alt.Tooltip(f"{value}:Q", format=".3f")])
    text = base.mark_text(fontSize=10).encode(
        text=alt.Text(f"{value}:Q", format=".2f"),
        color=alt.condition(f"datum['{value}'] > 0.6", alt.value("white"), alt.value("#222")))
    st.altair_chart((rect + text).properties(title=title, height=32 * len(order) + 40), use_container_width=True)


def allocation_editor(index: HoldingsIndex, key: str, default: dict[str, float]) -> Portfolio | None:
    """ETF multiselect + percentage inputs; returns a validated Portfolio or None."""
    funds = list(index.forward)
    chosen = st.multiselect("ETFs", funds, default=[f for f in default if f in funds], key=f"{key}_etfs")
    if not chosen:
        st.info("Select at least one ETF.")
        return None
    if st.button("Equal weights", key=f"{key}_eq"):
        share = round(100 / len(chosen), 2)
        for i, f in enumerate(chosen):
            st.session_state[f"{key}_{f}"] = share if i < len(chosen) - 1 else round(100 - share * (len(chosen) - 1), 2)
    alloc = {}
    for f in chosen:
        if f"{key}_{f}" not in st.session_state:
            st.session_state[f"{key}_{f}"] = float(default.get(f, 0.0))
        alloc[f] = st.number_input(f"{f} (%)", min_value=0.0, max_value=100.0, step=1.0, format="%.2f",
                                   key=f"{key}_{f}")
    total = sum(alloc.values())
    st.caption(f"Total: **{total:.2f}%** (must be 100.00% ± 0.01; inputs are never rescaled)")
    try:
        return Portfolio.from_percent(alloc, index)
    except PortfolioError as err:
        st.error(str(err))
        return None


# ------------------------------------------------------------- pages --------
def page_exposure(index: HoldingsIndex, analyzer: PortfolioAnalyzer):
    st.header("Portfolio Exposure")
    st.caption("Look-through exposure: x(i) = Σ_j allocation(j) × weight of stock i in ETF j, "
               "as a share of the whole portfolio (total-fund basis).")
    r = analyzer.report()
    c = st.columns(4)
    c[0].metric("Underlying securities", f"{r.distinct_securities:,}",
                help="Distinct securities held through the chosen ETFs.")
    c[1].metric(f"Largest stock: {r.largest_security[0]}", pct(r.largest_security[1]),
                help="Largest single-security exposure, share of the whole portfolio.")
    c[2].metric("Top 10 exposure", pct(r.top[10]), help="Sum of the 10 largest exposures, share of whole portfolio.")
    c[3].metric("Portfolio HHI", f"{r.hhi:.4f}",
                help="Σ p², p = equity-normalised exposure. 1/U (equal weights) to 1 (one stock).")
    c = st.columns(4)
    c[0].metric("Effective holdings", f"{r.effective_n:.1f}",
                help="1 / HHI: the number of equal-weight stocks with the same concentration.")
    c[1].metric(f"Largest sector: {r.largest_sector[0]}", pct(r.largest_sector[1]),
                help=f"{r.largest_sector[0]}, share of the whole portfolio.")
    c[2].metric("Sector effective number", f"{r.sector_effective_n:.2f}", help="1 / sector HHI ('Unknown' kept as a sector).")
    c[3].metric("Equity coverage", pct(r.equity_coverage),
                help="Share of the portfolio in included equities; the rest is cash, futures, swaps or excluded rows.")

    if r.position_records > r.distinct_securities:
        dup = r.position_records - r.distinct_securities
        st.info(f"**{dup:,} of {r.position_records:,} positions are repeats** of a security already held through "
                f"another chosen ETF. Effective holdings: **{r.effective_n:.1f}** for this mix vs "
                f"**{r.best_single_fund_effective_n:.1f}** for the most diversified single ETF in it.")

    left, right = st.columns([3, 2])
    table = analyzer.exposure_table()
    with left:
        top = pd.DataFrame([{"Ticker": row["ticker"], "Exposure": row["exposure"]} for row in table[:15]])
        bar_chart(top, "Exposure", "Ticker", "Top 15 underlying exposures (share of portfolio)")
    with right:
        alloc = pd.DataFrame({"ETF": list(analyzer.portfolio.allocations),
                              "Allocation": list(analyzer.portfolio.allocations.values())})
        bar_chart(alloc, "Allocation", "ETF", "ETF allocation", color=GREY)
        sectors = pd.DataFrame(sorted(analyzer.sectors().items(), key=lambda kv: -kv[1]), columns=["Sector", "Exposure"])
        sectors.loc[len(sectors)] = ["Non-equity / excluded (residual)", r.residual]
        bar_chart(sectors, "Exposure", "Sector", "Sector exposure (share of portfolio)")

    st.subheader("Contribution by ETF (top 15 stocks)")
    contrib = pd.DataFrame([{"Ticker": row["ticker"], "ETF": e, "Contribution": v}
                            for row in table[:15] for e, v in row["contributions"].items()])
    order = [row["ticker"] for row in table[:15]]
    st.altair_chart(alt.Chart(contrib).mark_bar().encode(
        x=alt.X("Contribution:Q", stack="zero", axis=alt.Axis(format=".1%"), title=None),
        y=alt.Y("Ticker:N", sort=order, title=None), color=alt.Color("ETF:N", scale=alt.Scale(scheme="tableau10")),
        tooltip=["Ticker", "ETF", alt.Tooltip("Contribution:Q", format=".3%")]).properties(height=380),
        use_container_width=True)

    st.subheader("All underlying securities")
    df = pd.DataFrame([{"Ticker": row["ticker"], "Name": row["name"], "Sector": row["sector"],
                        "Exposure %": 100 * row["exposure"], "# ETFs": row["n_etfs"],
                        "Via": ", ".join(f"{e} {100 * v:.3f}%" for e, v in sorted(row["contributions"].items(), key=lambda kv: -kv[1]))}
                       for row in table])
    st.dataframe(df, hide_index=True, use_container_width=True, height=360,
                 column_config={"Exposure %": st.column_config.NumberColumn(format="%.4f")})
    st.download_button("Download exposure table (CSV)", df.to_csv(index=False).encode(), "portfolio_exposure.csv",
                       help="Your computed exposures only; the raw iShares files are not included.")


def page_overlap(index: HoldingsIndex):
    st.header("ETF Overlap")
    st.caption("**Jaccard** = shared names ÷ all names (counts securities). **Weighted overlap** = Σ min(q_A, q_B) "
               "over shared names, with q = equity-normalised weight (counts money). Neither is return correlation.")
    funds = list(index.forward)
    chosen = st.multiselect("ETFs in the matrix", funds, default=funds, key="ov_matrix")
    if len(chosen) >= 2:
        m = overlap_matrix(index, chosen)
        df = pd.DataFrame([{"ETF A": a, "ETF B": b, "Jaccard": r.jaccard, "Weighted overlap": r.weighted_overlap}
                           for (a, b), r in m.items()])
        t1, t2 = st.tabs(["Weighted overlap (money in common)", "Jaccard similarity (names in common)"])
        with t1:
            heatmap(df, "Weighted overlap", "Weighted overlap: Σ min(q_A, q_B)", chosen)
        with t2:
            heatmap(df, "Jaccard", "Jaccard: |A ∩ B| / |A ∪ B|", chosen)
    st.subheader("Pair detail")
    c1, c2 = st.columns(2)
    a = c1.selectbox("ETF A", funds, index=funds.index("IVV") if "IVV" in funds else 0)
    b = c2.selectbox("ETF B", funds, index=funds.index("ITOT") if "ITOT" in funds else min(1, len(funds) - 1))
    r = overlap(index, a, b)
    c = st.columns(5)
    c[0].metric("Common holdings", f"{r.common:,}")
    c[1].metric(f"Only in {a}", f"{r.only_a:,}")
    c[2].metric(f"Only in {b}", f"{r.only_b:,}")
    c[3].metric("Jaccard", f"{r.jaccard:.3f}")
    c[4].metric("Weighted overlap", f"{r.weighted_overlap:.3f}")
    if r.jaccard < 0.5 <= r.weighted_overlap:
        st.info(f"{a} and {b} share only {pct(r.jaccard, 1)} of their names but {pct(r.weighted_overlap, 1)} of their "
                "equity weight: the shared names are the large ones, so the extra names add little diversification.")
    tabs = st.tabs(["Common holdings (ranked by shared weight)", f"Only in {a}", f"Only in {b}"])
    with tabs[0]:
        rows = common_holdings(index, a, b)
        st.dataframe(pd.DataFrame([{"Ticker": t, "Name": index.security_info(t)[0], f"q in {a} %": 100 * x,
                                    f"q in {b} %": 100 * y, "Shared (min) %": 100 * m_} for t, x, y, m_ in rows]),
                     hide_index=True, use_container_width=True, height=320)
    for tab, (x, y) in zip(tabs[1:], [(a, b), (b, a)]):
        with tab:
            st.dataframe(pd.DataFrame([{"Ticker": t, "Name": index.security_info(t)[0], f"q in {x} %": 100 * q}
                                       for t, q in unique_holdings(index, x, y)]),
                         hide_index=True, use_container_width=True, height=320)


def page_lookup(index: HoldingsIndex, portfolio: Portfolio | None):
    st.header("Stock Lookup")
    st.caption("Answered by the inverted index (ticker → {ETF → weight}): one hash lookup, "
               "then one row per holding ETF. Weights are shares of each fund's total market value.")
    raw = st.text_input("Ticker (e.g. AAPL, NVDA, BRK B)", value="AAPL")
    ticker = normalize_ticker(raw)
    if not ticker:
        st.info("Enter a ticker.")
        return
    holders = index.holders(ticker)
    if not holders:
        st.warning(f"**{ticker}** is not held by any loaded ETF.")
        close = index.search(ticker[:2]) if len(ticker) >= 2 else []
        if close:
            st.caption("Tickers starting with the same letters: " + ", ".join(close))
        return
    name, sector = index.security_info(ticker)
    conflicts = index.name_conflicts().get(ticker)
    st.subheader(f"{ticker} · {name}")
    st.caption(f"Sector: {sector} · held by {len(holders)} of {index.num_etfs} loaded ETFs")
    if conflicts:
        st.warning(f"This ticker carries different names in different funds: {sorted(conflicts)}. "
                   "Matching is by ticker only (the source files have no CUSIP/ISIN).")
    df = pd.DataFrame([{"ETF": e, "Weight in ETF": w} for e, w in sorted(holders.items(), key=lambda kv: -kv[1])])
    left, right = st.columns([3, 2])
    with left:
        bar_chart(df, "Weight in ETF", "ETF", f"Weight of {ticker} in each ETF", fmt=".2%")
    with right:
        if portfolio is None:
            st.info("Set a valid portfolio in the sidebar to see your exposure.")
        else:
            contrib = portfolio.contributions(index, ticker)
            total = sum(contrib.values())
            st.metric("Your portfolio exposure", pct(total, 3))
            if contrib:
                cdf = pd.DataFrame([{"ETF": e, "Allocation": portfolio.allocations[e], "Weight in ETF": holders[e],
                                     "Contribution": v} for e, v in sorted(contrib.items(), key=lambda kv: -kv[1])])
                st.dataframe(cdf.style.format({"Allocation": "{:.2%}", "Weight in ETF": "{:.3%}", "Contribution": "{:.3%}"}),
                             hide_index=True, use_container_width=True)
                st.caption("Contribution = allocation × weight in ETF; contributions add up to your exposure.")
            else:
                st.caption("None of your portfolio's ETFs hold this security.")
    with st.expander("All ETFs and weights (table)"):
        st.dataframe(df.style.format({"Weight in ETF": "{:.4%}"}), hide_index=True, use_container_width=True)


def page_concentration(index: HoldingsIndex, portfolio: Portfolio | None):
    st.header("Concentration & Comparison")
    st.caption("Portfolio A is the sidebar portfolio. Build Portfolio B here. HHI and effective holdings use "
               "equity-normalised weights; top-N and sectors use shares of the whole portfolio. These measure weight "
               "concentration, not covariance risk or VaR.")
    if portfolio is None:
        st.info("Set a valid Portfolio A in the sidebar.")
        return
    with st.expander("Portfolio B", expanded=True):
        p_b = allocation_editor(index, "pb", {"IVV": 100.0})
    if p_b is None:
        return
    a, b = PortfolioAnalyzer(index, portfolio), PortfolioAnalyzer(index, p_b)
    cmp_ = compare(a, b)
    ra, rb = cmp_.a, cmp_.b

    def label(p):
        return " + ".join(f"{e} {100 * w:.0f}%" for e, w in p.allocations.items())

    rows = [("Underlying securities", ra.distinct_securities, rb.distinct_securities, "{:,.0f}"),
            ("Position records", ra.position_records, rb.position_records, "{:,.0f}"),
            ("Effective holdings (1/HHI)", ra.effective_n, rb.effective_n, "{:.1f}"),
            ("HHI (equity-normalised)", ra.hhi, rb.hhi, "{:.4f}"),
            ("Largest stock exposure", ra.largest_security[1], rb.largest_security[1], "{:.2%}"),
            ("Top 1", ra.top[1], rb.top[1], "{:.2%}"), ("Top 5", ra.top[5], rb.top[5], "{:.2%}"),
            ("Top 10", ra.top[10], rb.top[10], "{:.2%}"), ("Top 20", ra.top[20], rb.top[20], "{:.2%}"),
            ("Largest sector share", ra.largest_sector[1], rb.largest_sector[1], "{:.2%}"),
            ("Sector effective number", ra.sector_effective_n, rb.sector_effective_n, "{:.2f}"),
            ("Equity coverage", ra.equity_coverage, rb.equity_coverage, "{:.2%}")]
    st.dataframe(pd.DataFrame([{"Metric": m, f"A: {label(portfolio)}": f.format(x), f"B: {label(p_b)}": f.format(y)}
                               for m, x, y, f in rows]), hide_index=True, use_container_width=True)
    more = "B" if rb.distinct_securities > ra.distinct_securities else "A"
    fewer = "A" if more == "B" else "B"
    r_more, r_fewer = (rb, ra) if more == "B" else (ra, rb)
    if r_more.distinct_securities != r_fewer.distinct_securities:
        verdict = "lower" if r_more.effective_n < r_fewer.effective_n else "higher"
        st.info(f"Portfolio {more} holds more securities ({r_more.distinct_securities:,} vs "
                f"{r_fewer.distinct_securities:,}) yet has **{verdict}** effective holdings "
                f"({r_more.effective_n:.1f} vs {r_fewer.effective_n:.1f}) than Portfolio {fewer}.")
    st.caption(f"Securities held by both: {cmp_.common_securities:,}")
    c1, c2 = st.columns(2)
    with c1:
        ch = pd.DataFrame([{"Ticker": t, "Change": d} for t, _xa, _xb, d in cmp_.changes])
        st.altair_chart(alt.Chart(ch).mark_bar().encode(
            x=alt.X("Change:Q", axis=alt.Axis(format=".1%"), title="B minus A (share of portfolio)"),
            y=alt.Y("Ticker:N", sort="-x", title=None),
            color=alt.condition("datum.Change > 0", alt.value(BLUE), alt.value("#c0392b")),
            tooltip=["Ticker", alt.Tooltip("Change:Q", format=".3%")]).properties(title="Largest exposure changes", height=400),
            use_container_width=True)
    with c2:
        sa, sb = a.sectors(), b.sectors()
        sec = pd.DataFrame([{"Sector": s, "Portfolio": p, "Exposure": d.get(s, 0.0)}
                            for s in sorted(sa.keys() | sb.keys()) for p, d in (("A", sa), ("B", sb))])
        st.altair_chart(alt.Chart(sec).mark_bar().encode(
            x=alt.X("Exposure:Q", axis=alt.Axis(format=".0%"), title=None), y=alt.Y("Sector:N", title=None),
            yOffset="Portfolio:N", color=alt.Color("Portfolio:N", scale=alt.Scale(range=[GREY, BLUE])),
            tooltip=["Sector", "Portfolio", alt.Tooltip("Exposure:Q", format=".2%")]).properties(title="Sector exposure", height=400),
            use_container_width=True)
    t1, t2 = st.columns(2)
    for col, an, name in ((t1, a, "A"), (t2, b, "B")):
        col.markdown(f"**Top 10 — Portfolio {name}**")
        col.dataframe(pd.DataFrame([{"Ticker": t, "Exposure": f"{100 * x:.2f}%"} for t, x in top_n(an.exposures, 10)]),
                      hide_index=True, use_container_width=True)


def page_benchmark():
    st.header("Algorithm Benchmark")
    st.caption("Stock lookup three ways: **scan** all N records (O(N)), **probe** each ETF's dict (O(E)), "
               "**inverted index** (O(1+k) after an O(N) build). Medians of repeated runs; file I/O excluded. "
               "Regenerate with `python scripts/run_benchmark.py`.")
    csv_path, js_path = ROOT / "results" / "benchmark_results.csv", ROOT / "results" / "benchmark_summary.json"
    if not csv_path.exists():
        st.warning("No results yet. Run `python scripts/run_benchmark.py`.")
        return
    df = pd.read_csv(csv_path)
    s = json.loads(js_path.read_text())
    rf, snap = s["real_full"], s["real_snapshot"]
    st.subheader(f"Real iShares data — E={snap['E']}, N={snap['N']:,}, U={snap['U']:,}")
    c = st.columns(5)
    c[0].metric("Build index", f"{rf['build_seconds'] * 1e3:.2f} ms")
    c[1].metric("Inverted / query", f"{rf['per_query_seconds']['inverted'] * 1e6:.2f} µs")
    c[2].metric("Probe / query", f"{rf['per_query_seconds']['probe'] * 1e6:.2f} µs")
    c[3].metric("Scan / query", f"{rf['per_query_seconds']['scan'] * 1e6:.1f} µs")
    be = rf["break_even_queries_vs_probe"]
    c[4].metric("Break-even vs probe (queries)", f"{be:,.0f}" if be else "never",
                help="Number of lookups after which build time + index lookups beats probing each ETF.")
    q = df[(df.data == "real") & (df.experiment == "query_vs_E")].copy()
    q["µs per query"] = q.seconds * 1e6
    wl = st.radio("Workload", ["mixed", "popular", "rare", "missing"], horizontal=True)
    st.altair_chart(alt.Chart(q[q.workload == wl]).mark_line(point=True).encode(
        x=alt.X("N:Q", title="N = holding records (ETFs added one at a time)"),
        y=alt.Y("µs per query:Q", scale=alt.Scale(type="log"), title="µs per query (log scale)"),
        color="method:N", tooltip=["E", "N", "method", alt.Tooltip("µs per query:Q", format=".3f")]
    ).properties(height=320), use_container_width=True)
    tot = df[(df.data == "real") & (df.experiment == "repeated_total")].copy()
    tot["Q"] = tot.workload.str.replace("Q=", "").astype(int)
    tot["ms total"] = tot.seconds * 1e3
    st.altair_chart(alt.Chart(tot).mark_line(point=True).encode(
        x=alt.X("Q:Q", scale=alt.Scale(type="log"), title="Q = number of lookups (log)"),
        y=alt.Y("ms total:Q", scale=alt.Scale(type="log"), title="total ms (log)"), color="method:N",
        tooltip=["Q", "method", alt.Tooltip("ms total:Q", format=".3f")]
    ).properties(height=300, title="Total time for Q lookups, index build included"), use_container_width=True)
    mem = s["memory_real_full"]
    st.caption(f"Extra memory: inverted index {mem['inverted_index_bytes'] / 1e6:.2f} MB vs forward index "
               f"{mem['forward_index_bytes'] / 1e6:.2f} MB (tracemalloc). Adding {s['update_real']['fund_added']} "
               f"({s['update_real']['holdings_added']:,} holdings) to an existing index: "
               f"{s['update_real']['add_etf_seconds_median'] * 1e3:.2f} ms vs full rebuild "
               f"{s['update_real']['full_rebuild_seconds_median'] * 1e3:.2f} ms.")
    st.subheader("Synthetic scale experiment (generated funds, not real data)")
    syn = df[(df.data == "synthetic") & (df.experiment == "query_vs_N")].copy()
    syn["µs per query"] = syn.seconds * 1e6
    st.altair_chart(alt.Chart(syn).mark_line(point=True).encode(
        x=alt.X("N:Q", scale=alt.Scale(type="log"), title="N (log)"),
        y=alt.Y("µs per query:Q", scale=alt.Scale(type="log"), title="µs per query (log)"), color="method:N",
        tooltip=["N", "E", "method", alt.Tooltip("µs per query:Q", format=".3f")]).properties(height=300),
        use_container_width=True)
    st.markdown("**Reading the results.** On the real snapshot every method answers one lookup in well under a "
                "millisecond, so a single interactive search would feel the same with any of them. The index matters "
                "for repeated lookups (for example, building the per-ETF contribution breakdown for every security "
                "in a portfolio) and as E and N grow, where scan and probe grow linearly and the index does not.")
    env = s["environment"]
    st.caption(f"Run {env['run_utc']} · Python {env['python']} · {env['platform']} · seed {env['seed']} · "
               f"{s['repeats']} repeats, {s['queries_per_workload']} queries per workload.")


def page_data(index: HoldingsIndex, etfs, funds, log):
    st.header("Data & Method")
    st.markdown("Source: official iShares **Detailed Holdings** files, one per fund (links below). "
                "Holdings data © BlackRock, Inc.; downloaded for educational, non-commercial use and not "
                "redistributed in this repository.")
    rows = []
    for f in funds:
        e = etfs.get(f["ticker"])
        if e is None:
            continue
        r = e.report
        rows.append({"ETF": f["ticker"], "Fund": f["name"], "Category": f.get("category", ""),
                     "As of": e.as_of.isoformat(), "Raw rows": r.raw_rows, "Equity holdings": len(e),
                     "Excluded": sum(r.excluded.values()), "Equity coverage %": round(100 * e.equity_weight_total, 2),
                     "Max |w − reported| (pp)": round(r.weight_check_max_abs_diff_pct or 0, 4),
                     "Excluded by reason": ", ".join(f"{k}={v}" for k, v in sorted(r.excluded.items())),
                     "Downloaded (UTC)": log.get(f["ticker"], {}).get("downloaded_utc", ""),
                     "Product page": f["product_url"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={"Product page": st.column_config.LinkColumn()})
    warnings = [f"[{t}] {w}" for t, e in etfs.items() for w in e.report.warnings]
    conflicts = index.name_conflicts()
    if warnings or conflicts:
        st.subheader("Cleaning warnings")
        for w in warnings:
            st.write("•", w)
        for t, names in conflicts.items():
            st.write(f"• ticker {t} has different names across funds: {sorted(names)}")
    st.subheader("Definitions")
    st.markdown("""
- **h(j,i)** — weight of security *i* in ETF *j* = market value / ETF's **total** market value (all rows, including cash). Not renormalised.
- **q(j,i)** — equity-normalised weight = h / Σ h over the ETF's kept equities. Used only for weighted overlap.
- **x(i)** — portfolio exposure = Σ_j allocation(j) × h(j,i). Σ x(i) = equity coverage; the rest is residual.
- **p(i)** — x(i) / Σ x; **HHI** = Σ p(i)²; **effective holdings** = 1/HHI.
- **Identifier** — ticker (the files carry no CUSIP/ISIN). Share classes (GOOGL vs GOOG) stay separate: exposure is security-level, not company-level.
- **Excluded** — cash, money market, collateral, futures and swaps (their notional exposure is not added), warrants, rows with no ticker or invalid market value.
""")


def page_fundamentals(analyzer: PortfolioAnalyzer | None):
    import os

    from etf_analyzer.fundamentals import FundamentalsClient

    st.header("Fundamentals (experimental)")
    st.caption("Latest fiscal-year revenue and net income of your largest holdings, from SEC EDGAR 10-K XBRL facts "
               "(as first published). Deterministic: no AI model, no API key. Not part of the core analysis.")
    if not os.environ.get("SEC_USER_AGENT", "").strip():
        st.info("**Disabled.** SEC requires automated clients to identify themselves. To enable, stop the app and "
                "start it with your own contact, e.g.\n\n"
                "`SEC_USER_AGENT=\"Your Name you@example.com\" streamlit run app.py`\n\n"
                "(Windows PowerShell: `$env:SEC_USER_AGENT=\"Your Name you@example.com\"; streamlit run app.py`).")
        return
    if analyzer is None:
        st.info("Set a valid portfolio in the sidebar.")
        return
    n = st.slider("Number of top holdings", 5, 25, 10)
    tickers = [t for t, _ in top_n(analyzer.exposures, n)]
    if not st.button(f"Fetch from SEC EDGAR ({len(tickers)} companies; cached after the first run)"):
        return
    client = FundamentalsClient(ROOT / "data" / "cache" / "sec")
    rows = []
    with st.spinner("Requesting SEC EDGAR (about 6 requests per second)…"):
        for t in tickers:
            try:
                f = client.fundamentals(t)
            except ConnectionError as err:
                st.error(f"SEC request failed: {err}")
                return
            r, ni = f.revenue, f.net_income
            rows.append({"Ticker": t, "Exposure": analyzer.exposures[t], "CIK": f.cik,
                         "Fiscal year end": r.end.isoformat() if r else (ni.end.isoformat() if ni else None),
                         "Revenue ($bn)": r.value / 1e9 if r else None, "Revenue YoY": f.revenue_growth,
                         "Net income ($bn)": ni.value / 1e9 if ni else None, "Net income YoY": f.net_income_growth,
                         "Net margin": f.net_margin, "Filed": (r or ni).filed.isoformat() if (r or ni) else None,
                         "Filing": f.filing_url(), "Note": f.note})
    df = pd.DataFrame(rows)
    st.dataframe(df, hide_index=True, use_container_width=True, column_config={
        "Exposure": st.column_config.NumberColumn(format="percent"),
        "Revenue YoY": st.column_config.NumberColumn(format="percent"),
        "Net income YoY": st.column_config.NumberColumn(format="percent"),
        "Net margin": st.column_config.NumberColumn(format="percent"),
        "Filing": st.column_config.LinkColumn()})
    st.caption("Blank = not reported or not meaningful (e.g. growth from a prior-year loss, or banks that report no "
               "revenue concept). 'Filed' is when the figure became public. Share classes of one company "
               "(e.g. GOOGL, GOOG) show the same company figures.")


# --------------------------------------------------------------- main -------
def main():
    index, etfs, funds, log = load(_data_signature())
    if index is None:
        st.title("ETF Portfolio Exposure Analyzer")
        st.error("No holdings data found in data/raw. Run `python scripts/fetch_holdings.py`, then reload.")
        st.stop()
    with st.sidebar:
        st.title("ETF Exposure Analyzer")
        requested = st.query_params.get("page", PAGES[0])
        page = st.radio("Page", PAGES, label_visibility="collapsed",
                        index=PAGES.index(requested) if requested in PAGES else 0)
        st.query_params["page"] = page
        dates = sorted({e.as_of.isoformat() for e in etfs.values()})
        st.caption(f"{index.num_etfs} iShares ETFs · {index.num_records:,} holdings · "
                   f"{index.num_securities:,} securities · as of {', '.join(dates)}")
        if not as_of_dates_consistent(etfs):
            st.warning("Funds have different holdings dates; results mix snapshots.")
        missing = [f["ticker"] for f in funds if f["ticker"] not in etfs]
        if missing:
            st.caption(f"Not downloaded: {', '.join(missing)}")
        st.divider()
        st.subheader("Portfolio A")
        portfolio = allocation_editor(index, "pa", {"IVV": 33.34, "ITOT": 33.33, "IVW": 33.33})
    if page == "Portfolio Exposure":
        if portfolio is None:
            st.info("Enter a valid portfolio in the sidebar.")
        else:
            page_exposure(index, PortfolioAnalyzer(index, portfolio))
    elif page == "ETF Overlap":
        page_overlap(index)
    elif page == "Stock Lookup":
        page_lookup(index, portfolio)
    elif page == "Concentration & Comparison":
        page_concentration(index, portfolio)
    elif page == "Algorithm Benchmark":
        page_benchmark()
    elif page == "Data & Method":
        page_data(index, etfs, funds, log)
    else:
        page_fundamentals(PortfolioAnalyzer(index, portfolio) if portfolio else None)
    st.caption("Educational project (SI 507). Not investment advice. Holdings concentration is not a full risk model.")


main()
