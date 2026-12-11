"""Streamlit dashboard: ETF Portfolio Exposure and Concentration Risk Analyzer.

Run with:  streamlit run app.py

Pages
    Portfolio Exposure          look-through stock exposure of the sidebar portfolio
    ETF Overlap                 Jaccard / weighted overlap matrices and pair detail
    Stock Lookup                inverted-index search: which ETFs hold a stock
    Concentration & Comparison  compare two portfolios' concentration
    Algorithm Benchmark         how the three lookup methods differ, and saved timings
    Data & Method               sources, as-of dates, cleaning report, definitions
    Fundamentals (experimental) SEC EDGAR revenue / net income for top holdings;
                                off unless SEC_USER_AGENT is set

All calculations live in src/etf_analyzer; this file gathers input, caches
results per input, and renders tables, charts and explanations.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from etf_analyzer.benchmark import dataset_differences, snapshot_description  # noqa: E402
from etf_analyzer.concentration import PortfolioAnalyzer, compare  # noqa: E402
from etf_analyzer.index import HoldingsIndex, normalize_ticker  # noqa: E402
from etf_analyzer.insights import comparison_insight, overlap_insight, portfolio_insights  # noqa: E402
from etf_analyzer.loader import as_of_dates_consistent, load_snapshot  # noqa: E402
from etf_analyzer.overlap import common_holdings, overlap, overlap_matrix, unique_holdings  # noqa: E402
from etf_analyzer.portfolio import SUM_TOLERANCE_PCT, Portfolio, PortfolioError  # noqa: E402

st.set_page_config(page_title="ETF Exposure Analyzer", page_icon="📊", layout="wide")

BLUE, GREY, RED = "#1f4e79", "#9aa5b1", "#c0392b"
# Analysis pages are what an investor uses; the technical evaluation (course
# evidence for the data-structure choice) sits in its own sidebar section.
ANALYSIS_PAGES = ["Portfolio Exposure", "ETF Overlap", "Stock Lookup", "Concentration & Comparison",
                  "Data & Method", "Fundamentals (experimental)"]
TECH_PAGES = ["Algorithm Benchmark"]
PAGES = ANALYSIS_PAGES + TECH_PAGES

# Short definitions reused as tooltips, so every page explains a term the same way.
HELP = {
    "exposure": "Share of your whole portfolio that ends up in this stock after looking inside every ETF: "
                "Σ allocation × the stock's weight in that ETF.",
    "jaccard": "Shared stocks ÷ all stocks in either fund. Counts names only: a tiny holding counts as "
               "much as a giant one. 0 = nothing shared, 1 = same list of stocks.",
    "weighted": "Share of money in common: for each shared stock take the smaller of its two weights "
                "(each fund's stocks scaled to 100%) and add them up. 0 = no money in common, 1 = identical funds.",
    "hhi": "Herfindahl–Hirschman Index: sum of squared stock shares (of the stock part of the portfolio). "
           "Higher = more concentrated. Ranges from 1/(number of stocks) to 1.",
    "effective": "1 ÷ HHI: how many equally weighted stocks would be just as concentrated. "
                 "Lower than the stock count when a few stocks dominate.",
    "sector": "Share of the portfolio in each sector; 'Unknown' is kept when the fund gives no sector.",
    "coverage": "Share of the portfolio in the stocks analysed. The rest (the residual) is fund assets not "
                "included in the equity analysis: cash, futures, swaps and rows excluded by the cleaning rules.",
    "top10": "Sum of the 10 largest security exposures, as a share of the whole portfolio.",
    "security": "Distinct securities held through your ETFs. A security is one listed line (ticker + name): "
                "share classes such as GOOGL and GOOG count separately, and a ticker that the funds use for "
                "different instruments is split (e.g. ADRO shares vs ADRO CVR).",
}
NOT_RISK = ("These numbers describe **how your money is spread across stocks**. They are not statistical "
            "risk: they ignore volatility and how stocks move together (no covariance, VaR or expected "
            "shortfall), and two funds that overlap little can still move together.")


def md(text: str) -> str:
    """Escape characters that Streamlit Markdown would interpret inside
    security keys and names: '~' (strikethrough, as in split keys such as
    ADRO~CHINOOK THERAPEUTICS) and '$' (LaTeX)."""
    return str(text).replace("~", r"\~").replace("$", r"\$")


# ---------------------------------------------------------------- data ------
def _data_signature() -> tuple:
    raw = ROOT / "data" / "raw"
    return tuple(sorted((p.name, p.stat().st_mtime) for p in raw.glob("*_holdings.csv")))


@st.cache_resource(show_spinner="Loading holdings snapshot…")
def load(signature: tuple):
    etfs, funds, log = load_snapshot(ROOT)
    return (HoldingsIndex(etfs) if etfs else None), etfs, funds, log


@st.cache_resource(max_entries=32, show_spinner=False)
def analyze(signature: tuple, allocations: tuple[tuple[str, float], ...]):
    """Analyzer, report and exposure table for one portfolio, computed once per
    distinct input (Streamlit reruns the script on every widget change)."""
    index = load(signature)[0]
    analyzer = PortfolioAnalyzer(index, Portfolio(dict(allocations)))
    return analyzer, analyzer.report(), analyzer.exposure_table()


@st.cache_resource(max_entries=16, show_spinner=False)
def cached_matrix(signature: tuple, etfs: tuple[str, ...]):
    return overlap_matrix(load(signature)[0], list(etfs))


def pct(x: float, digits: int = 2) -> str:
    return f"{100 * x:.{digits}f}%"


def bar_chart(df: pd.DataFrame, x: str, y: str, title: str, fmt: str = ".1%", color: str = BLUE,
              height: int | None = None, tooltip_extra: list[str] | None = None):
    """Horizontal bar chart, largest first; used for every ranked list."""
    chart = (alt.Chart(df).mark_bar(color=color)
             .encode(x=alt.X(f"{x}:Q", title=None, axis=alt.Axis(format=fmt)),
                     y=alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelOverlap=False, labelLimit=220)),
                     tooltip=[y, *(tooltip_extra or []), alt.Tooltip(f"{x}:Q", format=".4%")])
             .properties(title=title, height=height or max(140, 24 * len(df))))
    st.altair_chart(chart, width="stretch")


def heatmap(df: pd.DataFrame, value: str, title: str, order: list[str]):
    base = alt.Chart(df).encode(x=alt.X("ETF B:N", sort=order, title=None),
                                y=alt.Y("ETF A:N", sort=order, title=None))
    rect = base.mark_rect().encode(
        color=alt.Color(f"{value}:Q", scale=alt.Scale(scheme="blues", domain=[0, 1]), title=value),
        tooltip=["ETF A", "ETF B", alt.Tooltip(f"{value}:Q", format=".3f")])
    text = base.mark_text(fontSize=10).encode(
        text=alt.Text(f"{value}:Q", format=".2f"),
        color=alt.condition(f"datum['{value}'] > 0.6", alt.value("white"), alt.value("#222")))
    st.altair_chart((rect + text).properties(title=title, height=32 * len(order) + 40), width="stretch")


def log_bars(df: pd.DataFrame, value: str, group: str, title: str, axis_title: str, base: float,
             fmt: str, colors: dict[str, str], color_field: str):
    """Grouped horizontal bars on a log axis: one row per ``group``, one bar
    per ``color_field`` value inside it (shown in the legend), starting at
    ``base`` (log scales have no zero), value printed at the end of each bar."""
    enc = dict(y=alt.Y(f"{group}:N", sort=None, title=None, axis=alt.Axis(labelLimit=0)),
               yOffset=alt.YOffset(f"{color_field}:N", sort=list(colors)))
    bars = alt.Chart(df).mark_bar().encode(
        x=alt.X(f"{value}:Q", scale=alt.Scale(type="log"), title=axis_title), x2=alt.datum(base),
        color=alt.Color(f"{color_field}:N", sort=list(colors), title=None,
                        scale=alt.Scale(domain=list(colors), range=list(colors.values())),
                        legend=alt.Legend(orient="top")),
        tooltip=[group, color_field, alt.Tooltip(f"{value}:Q", format=fmt)], **enc)
    text = alt.Chart(df).mark_text(align="left", dx=4).encode(
        x=alt.X(f"{value}:Q"), text=alt.Text(f"{value}:Q", format=fmt), **enc)
    st.altair_chart((bars + text).properties(title=title, height=30 * len(df) + 60), width="stretch")


def insights(lines: list[str]):
    """Deterministic findings computed from the results (no AI model)."""
    if lines:
        st.info("**What this shows**\n\n" + "\n".join(f"- {md(line)}" for line in lines))


def allocation_editor(index: HoldingsIndex, key: str, default: dict[str, float]) -> Portfolio | None:
    """ETF multiselect + percentage inputs; returns a validated Portfolio or None."""
    funds = list(index.forward)
    chosen = st.multiselect("ETFs", funds, default=[f for f in default if f in funds], key=f"{key}_etfs",
                            help="Pick the funds you hold, then enter how much of your money is in each.")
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
    st.caption(f"Total: **{total:.2f}%** (must be 100% ± {SUM_TOLERANCE_PCT}; a total such as 100.01% "
               "is accepted and scaled to exactly 100%)")
    try:
        return Portfolio.from_percent(alloc, index)
    except PortfolioError as err:
        st.error(str(err))
        return None


def portfolio_label(p: Portfolio) -> str:
    return " + ".join(f"{e} {100 * w:.4g}%" for e, w in p.allocations.items())


# ------------------------------------------------------------- pages --------
def page_exposure(sig: tuple, portfolio: Portfolio):
    st.header("Portfolio Exposure")
    with st.expander("New here? What this tool shows", expanded=True):
        st.markdown(
            "An **ETF** (exchange-traded fund) is one investment that holds many stocks at once. Buying "
            "several ETFs feels diversified, but popular ETFs often hold **the same large companies**. "
            "This page looks inside each of your ETFs and adds up how much of your money really ends up "
            "in each company. If the same stocks keep reappearing, your money is more **concentrated** "
            "than the number of funds suggests: that is *hidden concentration*.\n\n"
            "Set your ETFs and percentages in the sidebar; everything below updates.")
    analyzer, r, table = analyze(sig, tuple(portfolio.allocations.items()))
    c = st.columns(4)
    c[0].metric("Securities", f"{r.distinct_securities:,}", help=HELP["security"])
    c[1].metric("Largest security", pct(r.largest_security[1]), help=HELP["exposure"])
    c[1].caption(md(r.largest_security[0] or "—"))
    c[2].metric("Top 10 securities", pct(r.top[10]), help=HELP["top10"])
    c[3].metric("Effective holdings", f"{r.effective_n:.1f}", help=HELP["effective"])
    c = st.columns(4)
    c[0].metric("HHI", f"{r.hhi:.4f}", help=HELP["hhi"])
    c[1].metric("Largest sector", pct(r.largest_sector[1]), help=HELP["sector"])
    c[1].caption(md(r.largest_sector[0] or "—"))
    c[2].metric("Effective sectors", f"{r.sector_effective_n:.2f}",
                help="1 ÷ sector HHI: how many equally sized sectors would be just as concentrated.")
    c[3].metric("Equity coverage", pct(r.equity_coverage), help=HELP["coverage"])
    largest_via = analyzer.holders_count(r.largest_security[0]) if r.largest_security[0] else 0
    insights(portfolio_insights(r, largest_via))

    left, right = st.columns([3, 2])
    with left:
        top = pd.DataFrame([{"Security": row["ticker"], "Name": row["name"], "Exposure": row["exposure"]}
                            for row in table[:15]])
        bar_chart(top, "Exposure", "Security", "Top 15 securities (share of portfolio)", tooltip_extra=["Name"])
    with right:
        sectors = pd.DataFrame(sorted(analyzer.sectors().items(), key=lambda kv: -kv[1]), columns=["Sector", "Exposure"])
        sectors.loc[len(sectors)] = ["Not in equity analysis", r.residual]
        bar_chart(sectors, "Exposure", "Sector", "Sector exposure")

    st.subheader("Where each top security comes from")
    st.caption("Each bar is one security's exposure, split by the ETF it reaches you through. "
               "Several colours on one bar = the same security bought again through another fund.")
    contrib = pd.DataFrame([{"Security": row["ticker"], "ETF": e, "Contribution": v}
                            for row in table[:15] for e, v in row["contributions"].items()])
    order = [row["ticker"] for row in table[:15]]
    st.altair_chart(alt.Chart(contrib).mark_bar().encode(
        x=alt.X("Contribution:Q", stack="zero", axis=alt.Axis(format=".1%"), title="share of portfolio"),
        y=alt.Y("Security:N", sort=order, title=None), color=alt.Color("ETF:N", scale=alt.Scale(scheme="tableau10")),
        tooltip=["Security", "ETF", alt.Tooltip("Contribution:Q", format=".3%")]).properties(height=380),
        width="stretch")

    st.subheader("All underlying securities")
    df = pd.DataFrame([{"Security": row["ticker"], "Name": row["name"], "Sector": row["sector"],
                        "Exposure %": 100 * row["exposure"], "# of your ETFs": row["n_etfs"],
                        "Via": ", ".join(f"{e} {100 * v:.3f}%" for e, v in sorted(row["contributions"].items(), key=lambda kv: -kv[1]))}
                       for row in table])
    st.dataframe(df, hide_index=True, width="stretch", height=360,
                 column_config={"Exposure %": st.column_config.NumberColumn(format="%.4f", help=HELP["exposure"])})
    st.download_button("Download exposure table (CSV)", df.to_csv(index=False).encode(), "portfolio_exposure.csv",
                       help="Your computed exposures only; the raw iShares files are not included.")
    with st.expander("Method, formulas and limitations"):
        st.markdown(r"""
- **Exposure** to stock *i*: $x_i = \sum_j a_j \, h_{j,i}$, where $a_j$ is your allocation to ETF *j* and
  $h_{j,i}$ is the stock's weight in that ETF as a share of the ETF's **total** assets (cash included).
  So $\sum_i x_i$ = coverage; the rest (the residual) is fund assets not included in the equity analysis:
  cash, futures, swaps and rows the cleaning rules excluded (including a few equity rows without a usable ticker).
- **Concentration** uses each stock's share of the *stock part* of the portfolio, $p_i = x_i / \sum_k x_k$:
  HHI $= \sum_i p_i^2$, effective holdings $= 1/\text{HHI}$. Top-N and sectors use $x_i$.
- Stocks are matched across funds by ticker (the files have no CUSIP/ISIN). If funds use one ticker for
  different securities (e.g. `ADRO`: a company's shares in one fund, its CVR in another) they are kept
  apart as `ADRO~…` and never added together. Share classes (GOOGL / GOOG) stay separate.
- Snapshot of one date; futures and swaps are excluded, so their exposure is not counted.
""")
        st.caption(NOT_RISK)


def page_overlap(sig: tuple, index: HoldingsIndex):
    st.header("ETF Overlap")
    st.caption("How much do two funds hold in common? **Jaccard** counts shared *names*; **weighted overlap** "
               "counts shared *money*. A big gap between the two means the funds share their largest stocks.")
    funds = list(index.forward)
    st.subheader("Pair detail")
    c1, c2 = st.columns(2)
    a = c1.selectbox("ETF A", funds, index=funds.index("IVV") if "IVV" in funds else 0)
    b = c2.selectbox("ETF B", funds, index=funds.index("ITOT") if "ITOT" in funds else min(1, len(funds) - 1))
    r = overlap(index, a, b)
    c = st.columns(5)
    c[0].metric("In common", f"{r.common:,}", help="Securities held by both funds.")
    c[1].metric(f"Only in {a}", f"{r.only_a:,}")
    c[2].metric(f"Only in {b}", f"{r.only_b:,}")
    c[3].metric("Jaccard", f"{r.jaccard:.3f}", help=HELP["jaccard"])
    c[4].metric("Weighted", f"{r.weighted_overlap:.3f}", help=HELP["weighted"])
    insights([overlap_insight(r)])
    tabs = st.tabs(["Common securities (largest shared weight first)", f"Only in {a}", f"Only in {b}"])
    with tabs[0]:
        rows = common_holdings(index, a, b)
        ca, cb = (f"{a} %", f"{b} %") if a != b else ("A %", "B %")  # column names must differ
        st.dataframe(pd.DataFrame([{"Security": t, "Name": index.security_info(t)[0], ca: 100 * x,
                                    cb: 100 * y, "Shared %": 100 * m_}
                                   for t, x, y, m_ in rows]),
                     hide_index=True, width="stretch", height=320, column_config={
                         ca: st.column_config.NumberColumn(format="%.4f", help=f"Weight in {a} (stocks scaled to 100%)."),
                         cb: st.column_config.NumberColumn(format="%.4f", help=f"Weight in {b} (stocks scaled to 100%)."),
                         "Shared %": st.column_config.NumberColumn(format="%.4f", help="The smaller of the two weights.")})
        st.caption("Weights here are each fund's stock holdings scaled to 100%. The 'Shared' column adds up "
                   "to the weighted overlap.")
    for tab, (x, y) in zip(tabs[1:], [(a, b), (b, a)]):
        with tab:
            st.dataframe(pd.DataFrame([{"Security": t, "Name": index.security_info(t)[0], f"Weight in {x} %": 100 * q}
                                       for t, q in unique_holdings(index, x, y)]),
                         hide_index=True, width="stretch", height=320)

    st.subheader("All funds at a glance")
    chosen = st.multiselect("ETFs in the matrix", funds, default=funds, key="ov_matrix")
    if len(chosen) >= 2:
        m = cached_matrix(sig, tuple(chosen))
        df = pd.DataFrame([{"ETF A": x, "ETF B": y, "Jaccard": v.jaccard, "Weighted overlap": v.weighted_overlap}
                           for (x, y), v in m.items()])
        t1, t2 = st.tabs(["Weighted overlap (money in common)", "Jaccard similarity (names in common)"])
        with t1:
            heatmap(df, "Weighted overlap", "Weighted overlap: darker = more money in the same stocks", chosen)
        with t2:
            heatmap(df, "Jaccard", "Jaccard: darker = more of the same stock names", chosen)
    else:
        st.info("Choose at least two ETFs for the matrix.")
    with st.expander("Method, formulas and limitations"):
        st.markdown(r"""
- **Jaccard** $= |A \cap B| \,/\, |A \cup B|$ over the sets of stocks held (0 if both are empty).
- **Weighted overlap** $= \sum_{i \in A \cap B} \min(q_{A,i}, q_{B,i})$, where $q$ is the weight among the
  fund's stocks (scaled to sum to 1, so cash does not count). It is 1 for a fund compared with itself.
- Both describe **holdings**, not returns: overlap is not correlation, and funds with little overlap can
  still move together.
""")


def page_lookup(index: HoldingsIndex, portfolio: Portfolio | None):
    st.header("Stock Lookup")
    st.caption("Which of the loaded ETFs hold a security, and how much of your portfolio ends up in it?")
    raw = st.text_input("Ticker (e.g. AAPL, NVDA, BRK B)", value="AAPL")
    query = normalize_ticker(raw)
    if not query:
        st.info("Enter a ticker.")
        return
    keys = index.resolve(query)
    if not keys:
        st.warning(f"**{query}** is not held by any loaded ETF.")
        close = index.search(query[:2]) if len(query) >= 2 else []
        if close:
            st.caption("Tickers starting with the same letters: " + ", ".join(close))
        return
    if len(keys) > 1:
        st.warning(f"The funds use **{query}** for {len(keys)} different securities (the files have no "
                   "CUSIP/ISIN to tell them apart), so they are kept separate.")
        key = st.radio("Security", keys, format_func=lambda k: index.security_info(k)[0], horizontal=True,
                       key="lookup_variant")
    else:
        key = keys[0]
    holders = index.holders(key)
    name, sector = index.security_info(key)
    st.subheader(md(f"{key} · {name}"))
    st.caption(f"Sector: {sector} · held by {len(holders)} of {index.num_etfs} loaded ETFs")
    df = pd.DataFrame([{"ETF": e, "Weight in ETF": w} for e, w in sorted(holders.items(), key=lambda kv: -kv[1])])
    left, right = st.columns([3, 2])
    with left:
        top_w = float(df["Weight in ETF"].max())
        decimals = 2 if top_w >= 0.01 else min(6, 1 - math.floor(math.log10(top_w * 100))) if top_w > 0 else 2
        bar_chart(df, "Weight in ETF", "ETF", "Weight in each ETF", fmt=f".{decimals}%")
        st.caption("Weight = share of the ETF's total assets (cash included).")
    with right:
        if portfolio is None:
            st.info("Set a valid portfolio in the sidebar to see your exposure.")
        else:
            contrib = portfolio.contributions(index, key)
            total = sum(contrib.values())
            st.metric("Your portfolio exposure", pct(total, 3), help=HELP["exposure"])
            if contrib:
                st.caption(f"{len(contrib)} of your {len(portfolio.allocations)} ETFs hold this security; "
                           "the table below shows each one's contribution.")
            else:
                st.caption("None of your portfolio's ETFs hold this security.")
    if portfolio is not None and contrib:
        st.markdown("**Your exposure, by ETF**")
        cdf = pd.DataFrame([{"ETF": e, "Allocation %": 100 * portfolio.allocations[e],
                             "Weight in ETF %": 100 * holders[e], "Contribution %": 100 * v}
                            for e, v in sorted(contrib.items(), key=lambda kv: -kv[1])])
        st.dataframe(cdf, hide_index=True, width="stretch", column_config={
            "Allocation %": st.column_config.NumberColumn(format="%.2f", help="Your allocation to the ETF."),
            "Weight in ETF %": st.column_config.NumberColumn(format="%.4f",
                                                            help="Share of the ETF's total assets in this security."),
            "Contribution %": st.column_config.NumberColumn(format="%.4f", help="Allocation × weight in ETF.")})
        st.caption(md(f"Contribution = allocation × weight in ETF; the contributions add up to your exposure "
                      f"to {key} ({pct(total, 3)})."))
    with st.expander("All ETFs and weights (table)"):
        st.dataframe(df.style.format({"Weight in ETF": "{:.4%}"}), hide_index=True, width="stretch")


def page_concentration(sig: tuple, index: HoldingsIndex, portfolio: Portfolio | None):
    st.header("Concentration & Comparison")
    st.caption("Compare your sidebar portfolio (A) with another mix (B). Does adding funds spread your money "
               "over more companies, or pile it into the same ones?")
    if portfolio is None:
        st.info("Set a valid Portfolio A in the sidebar.")
        return
    with st.expander("Portfolio B", expanded=True):
        p_b = allocation_editor(index, "pb", {"IVV": 100.0})
    if p_b is None:
        return
    a, ra, _ = analyze(sig, tuple(portfolio.allocations.items()))
    b, rb, _ = analyze(sig, tuple(p_b.allocations.items()))
    cmp_ = compare(a, b)
    insights([comparison_insight(ra, rb)])

    st.markdown("**Key figures**")
    st.caption("Bars show A (grey) and B (blue). Lower top-N and higher effective holdings = more evenly spread.")
    figs = pd.DataFrame([{"Metric": m, "Portfolio": p, "Value": v}
                         for m, va, vb in (("Largest security", ra.top[1], rb.top[1]), ("Top 5", ra.top[5], rb.top[5]),
                                           ("Top 10", ra.top[10], rb.top[10]), ("Top 20", ra.top[20], rb.top[20]),
                                           ("Largest sector", ra.largest_sector[1], rb.largest_sector[1]))
                         for p, v in (("A", va), ("B", vb))])
    c1, c2 = st.columns([3, 2])
    with c1:
        st.altair_chart(alt.Chart(figs).mark_bar().encode(
            x=alt.X("Value:Q", axis=alt.Axis(format=".0%"), title="share of portfolio"),
            y=alt.Y("Metric:N", sort=None, title=None), yOffset="Portfolio:N",
            color=alt.Color("Portfolio:N", scale=alt.Scale(range=[GREY, BLUE])),
            tooltip=["Metric", "Portfolio", alt.Tooltip("Value:Q", format=".2%")]).properties(height=260),
            width="stretch")
    with c2:
        rows = [("Securities", ra.distinct_securities, rb.distinct_securities, "{:,.0f}", ""),
                ("ETF positions", ra.position_records, rb.position_records, "{:,.0f}",
                 "Securities counted once per fund that holds them."),
                ("Effective holdings", ra.effective_n, rb.effective_n, "{:.1f}", HELP["effective"]),
                ("HHI", ra.hhi, rb.hhi, "{:.4f}", HELP["hhi"]),
                ("Effective sectors", ra.sector_effective_n, rb.sector_effective_n, "{:.2f}", HELP["sector"]),
                ("Coverage", ra.equity_coverage, rb.equity_coverage, "{:.2%}", HELP["coverage"])]
        st.dataframe(pd.DataFrame([{"Metric": m, "A": f.format(x), "B": f.format(y)} for m, x, y, f, _ in rows]),
                     hide_index=True, width="stretch")
    st.caption(f"A = {portfolio_label(portfolio)} · B = {portfolio_label(p_b)} · "
               f"securities held by both: {cmp_.common_securities:,}")

    c1, c2 = st.columns(2)
    with c1:
        ch = pd.DataFrame([{"Security": t, "Change": d} for t, _xa, _xb, d in cmp_.changes])
        st.altair_chart(alt.Chart(ch).mark_bar().encode(
            x=alt.X("Change:Q", axis=alt.Axis(format=".1%"), title="B minus A (share of portfolio)"),
            y=alt.Y("Security:N", sort="-x", title=None),
            color=alt.condition("datum.Change > 0", alt.value(BLUE), alt.value(RED)),
            tooltip=["Security", alt.Tooltip("Change:Q", format=".3%")]).properties(
                title="Largest exposure changes (blue = more in B)", height=400),
            width="stretch")
    with c2:
        sa, sb = a.sectors(), b.sectors()
        sec = pd.DataFrame([{"Sector": s, "Portfolio": p, "Exposure": d.get(s, 0.0)}
                            for s in sorted(sa.keys() | sb.keys()) for p, d in (("A", sa), ("B", sb))])
        st.altair_chart(alt.Chart(sec).mark_bar().encode(
            x=alt.X("Exposure:Q", axis=alt.Axis(format=".0%"), title=None), y=alt.Y("Sector:N", title=None),
            yOffset="Portfolio:N", color=alt.Color("Portfolio:N", scale=alt.Scale(range=[GREY, BLUE])),
            tooltip=["Sector", "Portfolio", alt.Tooltip("Exposure:Q", format=".2%")]).properties(title="Sector exposure", height=400),
            width="stretch")
    t1, t2 = st.columns(2)
    for col, an, label in ((t1, a, "A"), (t2, b, "B")):
        col.markdown(f"**Top 10 — Portfolio {label}**")
        col.dataframe(pd.DataFrame([{"Security": t, "Exposure": f"{100 * x:.2f}%"} for t, x in an.ranked()[:10]]),
                      hide_index=True, width="stretch")
    with st.expander("What concentration does and does not measure"):
        st.markdown(r"""
- **Top-N**: share of the whole portfolio in the N largest stocks.
- **HHI** $= \sum_i p_i^2$ with $p_i$ = the stock's share of the stock part of the portfolio;
  **effective holdings** $= 1/\text{HHI}$. Example: 65% / 25% / 10% gives HHI 0.495 and 2.02 effective holdings.
- **Sector effective number**: the same idea over sectors.
""")
        st.caption(NOT_RISK)


def lookup_explainer(index: HoldingsIndex, s: dict):
    """Educational view: what each method examines to answer one lookup."""
    st.subheader("How the three methods find a security")
    st.caption("Two baselines and the chosen structure (inverted index). Counts are from the currently loaded "
               "holdings.")
    example = "AAPL" if "AAPL" in index.inverted else next(iter(index.inverted))
    k, E, N = len(index.inverted[example]), index.num_etfs, index.num_records
    c = st.columns(3)
    c[0].metric("Full scan", f"{N:,} items", help="Records read for one lookup.")
    c[0].caption(f"Read every (ETF, stock, weight) record and keep the ones for {example}. "
                 "Cost grows with the total number of holdings.")
    c[1].metric("Dictionary probing", f"{E} items", help="Dictionary lookups for one lookup.")
    c[1].caption(f"Ask each ETF's own stock→weight dictionary \"do you hold {example}?\" "
                 "Cost grows with the number of ETFs.")
    c[2].metric("Inverted index", f"1 + {k} items", help="One lookup, then the ETFs that hold the security.")
    c[2].caption(f"Built once in advance: stock → {{ETF → weight}}. One lookup, then read the {k} ETFs "
                 f"that hold {example}. Cost grows only with the answer.")
    st.caption("The trade-off: the index costs memory and a one-off build "
               f"({s['real_full']['build_seconds'] * 1e3:.1f} ms), and must be kept in step when funds are "
               "added or removed. It pays off when there are many lookups.")


COMPLEXITY = pd.DataFrame([
    ("Preprocessing (build)", "O(N) time, O(N) extra space", "none", "O(N) record list"),
    ("One lookup", "O(1 + k)", "O(E)", "O(N)"),
    ("Q lookups, build included", "O(N + Q·(1 + k))", "O(Q·E)", "O(N + Q·N)"),
    ("Lookup part of the exposure table", "O(Σ k) ≤ O(N)", "O(U_P·E)", "O(U_P·N)"),
    ("Add a fund with h holdings", "O(h)", "O(h)", "O(h)"),
    ("Remove a fund", "O(h)", "O(h)", "O(N)"),
], columns=["Operation", "Inverted index (chosen)", "Dictionary probing", "Full scan"])


def page_benchmark(index: HoldingsIndex):
    st.header("Algorithm Benchmark")
    st.caption("Technical evaluation: why the analysis pages use an inverted index to find which ETFs hold a "
               "security, with complexity, preprocessing cost, memory, measured timings and scalability. "
               "Not needed to use the analysis pages.")
    csv_path, js_path = ROOT / "results" / "benchmark_results.csv", ROOT / "results" / "benchmark_summary.json"
    if not csv_path.exists():
        st.warning("No results yet. Run `python scripts/run_benchmark.py`.")
        return
    df = pd.read_csv(csv_path)
    s = json.loads(js_path.read_text())
    lookup_explainer(index, s)
    st.subheader("Complexity")
    st.table(COMPLEXITY.set_index("Operation"))
    st.caption("N = holding records, E = ETFs, k = ETFs holding the security, U_P = securities in the portfolio, "
               "Q = lookups. Average-case hash operations. The complete exposure table also computes exposures "
               "and sorts them, O(N_P + U_P log U_P), the same for every method. Details: SPEC.md §3.")
    st.caption("**Exceptions to the update costs.** Adding or removing a fund is O(h) unless it changes which "
               "tickers name different securities (a split appears or disappears): then other funds' security "
               "keys change and the whole index is rebuilt, O(N). Removing a fund also filters the flat record "
               "list kept for the full-scan baseline, O(N); that list is not part of the inverted index.")
    rf, snap = s["real_full"], s["real_snapshot"]
    st.subheader("Saved benchmark results")
    st.caption(f"Benchmark dataset: {snap['E']} ETFs, {snap['N']:,} holding records, {snap['U']:,} securities, "
               f"holdings as of {', '.join(snap.get('as_of', ['?']))}; run {s['environment']['run_utc']}. "
               "The section above uses the currently loaded holdings.")
    diff = dataset_differences(snap, snapshot_description(index))
    if diff:
        st.warning("The saved benchmark ran on a different holdings snapshot from the one loaded now ("
                   + "; ".join(diff) + "). Its timings describe that dataset; rerun "
                   "`python scripts/run_benchmark.py` to measure the current one.")
    c = st.columns(4)
    c[0].metric("Index / lookup", f"{rf['per_query_seconds']['inverted'] * 1e6:.2f} µs")
    c[1].metric("Probing / lookup", f"{rf['per_query_seconds']['probe'] * 1e6:.2f} µs")
    c[2].metric("Scan / lookup", f"{rf['per_query_seconds']['scan'] * 1e6:.1f} µs")
    be = rf["break_even_queries_vs_probe"]
    c[3].metric("Break-even", f"{be:,.0f}" if be else "never",
                help="Lookups needed before the index pays for its build compared with probing: "
                     "build time ÷ time saved per lookup.")
    table = s.get("exposure_table_real", {})
    if table:
        st.markdown("**A controlled workload: the core of the exposure table** — exposures, sort, and one lookup "
                    "per stock in the portfolio, timed with each method on the real data.")
        names = {"inverted": "inverted index", "probe": "dictionary probing", "scan": "full scan"}
        tdf = pd.DataFrame([{"Portfolio": f"{label} ({r['securities']:,} securities)", "Method": names[m],
                             "ms": sec * 1e3}
                            for label, r in table.items() for m, sec in r["seconds"].items()])
        log_bars(tdf, "ms", "Portfolio", "Controlled exposure-table workload", "milliseconds (log scale)", 0.1,
                 ",.1f", {names["inverted"]: BLUE, names["probe"]: GREY, names["scan"]: RED}, "Method")
        prod = ", ".join(f"{label}: {r['app_exposure_table_seconds'] * 1e3:.1f} ms" for label, r in table.items()
                         if "app_exposure_table_seconds" in r)
        st.caption("Not included: names and sectors, input validation and page rendering. The complete production "
                   f"function (`PortfolioAnalyzer.exposure_table()`, index only) took {prod}. The app caches results "
                   "per portfolio; page rendering time in the browser is not benchmarked.")
    mem, up = s["memory_real_full"], s["update_real"]
    st.markdown("**Preprocessing and memory**")
    c = st.columns(4)
    c[0].metric("Index build", f"{rf['build_seconds'] * 1e3:.2f} ms", help="One-off cost to build the inverted index.")
    c[1].metric("Index memory", f"{mem['inverted_index_bytes'] / 1e6:.2f} MB", help="Retained memory (tracemalloc).")
    c[2].metric(f"Add {up['fund_added']}", f"{up['add_etf_seconds_median'] * 1e3:.2f} ms",
                help=f"Incremental update with add_etf ({up['holdings_added']:,} holdings).")
    c[3].metric("Full rebuild", f"{up['full_rebuild_seconds_median'] * 1e3:.2f} ms",
                help="Rebuilding the whole HoldingsIndex instead.")
    st.caption(f"Forward index {mem['forward_index_bytes'] / 1e6:.2f} MB (needed by every method).")
    st.markdown("**Scalability**")
    left, right = st.columns(2)
    with left:
        q = df[(df.data == "real") & (df.experiment == "query_vs_E")].copy()
        q["µs per query"] = q.seconds * 1e6
        wl = st.radio("Workload", ["mixed", "popular", "rare", "missing"], horizontal=True)
        st.altair_chart(alt.Chart(q[q.workload == wl]).mark_line(point=True).encode(
            x=alt.X("N:Q", title="N = holding records (real ETFs added one at a time)"),
            y=alt.Y("µs per query:Q", scale=alt.Scale(type="log"), title="µs per lookup (log scale)"),
            color=alt.Color("method:N", legend=alt.Legend(orient="top", title=None)),
            tooltip=["E", "N", "method", alt.Tooltip("µs per query:Q", format=".3f")]
        ).properties(title="Real data", height=300), width="stretch")
    with right:
        syn = df[(df.data == "synthetic") & (df.experiment == "query_vs_N")].copy()
        syn["µs per query"] = syn.seconds * 1e6
        st.caption("Generated funds — **not real data** — to see how the methods scale to 10⁶ records.")
        st.altair_chart(alt.Chart(syn).mark_line(point=True).encode(
            x=alt.X("N:Q", scale=alt.Scale(type="log"), title="N (log)"),
            y=alt.Y("µs per query:Q", scale=alt.Scale(type="log"), title="µs per lookup (log)"),
            color=alt.Color("method:N", legend=alt.Legend(orient="top", title=None)),
            tooltip=["N", "E", "method", alt.Tooltip("µs per query:Q", format=".3f")]
        ).properties(title="Synthetic scale test", height=300), width="stretch")
    st.markdown("**Reading the results honestly.** One interactive lookup takes well under a millisecond with "
                "probing or the index, so a single search feels the same. The index helps when a task needs "
                "thousands of lookups (the controlled exposure-table workload above) and as the number of funds grows; against probing on "
                "today's 18 funds the gain is a small constant factor. Full scan is the only method that is "
                "slow at this size.")
    env = s["environment"]
    st.caption(f"Run {env['run_utc']} · Python {env['python']} · {env['platform']} · seed {env['seed']} · "
               f"{s['repeats']} repeats, {s['queries_per_workload']} queries per workload · "
               "regenerate with `python scripts/run_benchmark.py`.")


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
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Product page": st.column_config.LinkColumn()})
    warnings = [f"[{t}] {w}" for t, e in etfs.items() for w in e.report.warnings]
    splits, variants = index.split_report(), index.name_variants()
    if warnings or splits or variants:
        st.subheader("Identifier checks")
        for w in warnings:
            st.markdown(md(f"• {w} (within one fund: the smaller security is excluded and counted)"))
        for t, keys in splits.items():
            st.markdown(md(f"• ticker {t} names different securities across funds; kept apart as: {', '.join(keys)}"))
        for k, names in variants.items():
            st.markdown(md(f"• {k}: spelled differently across funds ({', '.join(sorted(names))}); same security"))
    with st.expander("Definitions and conventions", expanded=True):
        st.markdown("""
- **h(j,i)** — weight of security *i* in ETF *j* = market value / ETF's **total** market value (all rows, including cash). Not renormalised.
- **q(j,i)** — equity-normalised weight = h / Σ h over the ETF's kept equities. Used only for weighted overlap.
- **x(i)** — portfolio exposure = Σ_j allocation(j) × h(j,i). Σ x(i) = equity coverage; the rest is the **residual**: fund assets not included in the equity analysis (cash, money market, collateral, futures and swaps at market value, and rows excluded by the cleaning rules — which include a few equity rows with no usable ticker). It is not necessarily all non-equity.
- **p(i)** — x(i) / Σ x; **HHI** = Σ p(i)²; **effective holdings** = 1/HHI.
- **Allocations** — must total 100% ± 0.01; an accepted total such as 100.01% is scaled to exactly 100%.
- **Identifier** — ticker (the files carry no CUSIP/ISIN). Same ticker + same name after removing spelling differences (case, punctuation, Inc/Corp…) = one security; otherwise kept apart as `TICKER~NAME`. Share classes (GOOGL vs GOOG) stay separate: exposure is security-level, not company-level.
- **Excluded** — cash, money market, collateral, futures and swaps (their notional exposure is not added), warrants, rows with no ticker or invalid market value.
""")
        st.caption(NOT_RISK)


def page_fundamentals(analyzer: PortfolioAnalyzer | None):
    import os

    from etf_analyzer.fundamentals import FundamentalsClient

    st.header("Fundamentals (experimental)")
    st.caption("Latest fiscal-year revenue and net income of your largest holdings, from SEC EDGAR 10-K XBRL facts "
               "(as first published). Deterministic: no AI model, no API key. Not part of the core analysis, and "
               "not yet checked against live SEC responses.")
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
    tickers = [t for t, _ in analyzer.ranked()[:n] if "~" not in t]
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
                         "Revenue FY end": r.end.isoformat() if r else None,
                         "Revenue ($bn)": r.value / 1e9 if r else None, "Revenue YoY": f.revenue_growth,
                         "Net income FY end": ni.end.isoformat() if ni else None,
                         "Net income ($bn)": ni.value / 1e9 if ni else None, "Net income YoY": f.net_income_growth,
                         "Net margin": f.net_margin, "Filed": (r or ni).filed.isoformat() if (r or ni) else None,
                         "Filing": f.filing_url(),
                         "Note": "; ".join(x for x in (f.note, "revenue and net income are for different fiscal "
                                                       "years" if f.periods_match is False else "") if x)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
        "Exposure": st.column_config.NumberColumn(format="percent"),
        "Revenue YoY": st.column_config.NumberColumn(format="percent"),
        "Net income YoY": st.column_config.NumberColumn(format="percent"),
        "Net margin": st.column_config.NumberColumn(format="percent"),
        "Filing": st.column_config.LinkColumn()})
    st.caption("Blank = not reported or not meaningful (e.g. growth from a prior-year loss, or banks that report no "
               "revenue concept). 'Filed' is when the figure became public. Share classes of one company "
               "(e.g. GOOGL, GOOG) show the same company figures. Net margin is shown only when revenue and net "
               "income cover the same fiscal year. Cached SEC responses (`data/cache/sec`) are never refreshed: "
               "delete that folder to pick up newer filings.")


# --------------------------------------------------------------- main -------
def _pick(chosen: str, other: str):
    """Selecting a page in one sidebar group clears the other group."""
    if st.session_state[chosen] is not None:
        st.session_state.page = st.session_state[chosen]
        st.session_state[other] = None


def navigation() -> str:
    """Sidebar navigation: analysis pages, then a separate (collapsed unless
    in use) Technical evaluation group. The page is kept in the URL."""
    if "page" not in st.session_state:
        requested = st.query_params.get("page", PAGES[0])
        st.session_state.page = requested if requested in PAGES else PAGES[0]
        st.session_state.nav_main = st.session_state.page if st.session_state.page in ANALYSIS_PAGES else None
        st.session_state.nav_tech = st.session_state.page if st.session_state.page in TECH_PAGES else None
    st.radio("Analysis", ANALYSIS_PAGES, key="nav_main", on_change=_pick, args=("nav_main", "nav_tech"))
    with st.expander("Technical evaluation", expanded=st.session_state.page in TECH_PAGES):
        st.caption("For the course: how the lookup structure was chosen, its complexity and measured performance.")
        st.radio("Technical evaluation", TECH_PAGES, key="nav_tech", label_visibility="collapsed",
                 on_change=_pick, args=("nav_tech", "nav_main"))
    st.query_params["page"] = st.session_state.page
    return st.session_state.page


def main():
    sig = _data_signature()
    index, etfs, funds, log = load(sig)
    if index is None:
        st.title("ETF Portfolio Exposure Analyzer")
        st.error("No holdings data found in data/raw. Run `python scripts/fetch_holdings.py`, then reload.")
        st.stop()
    with st.sidebar:
        st.title("ETF Exposure Analyzer")
        page = navigation()
        dates = sorted({e.as_of.isoformat() for e in etfs.values()})
        st.caption(f"{index.num_etfs} iShares ETFs · {index.num_records:,} holdings · "
                   f"{index.num_securities:,} securities · as of {', '.join(dates)}")
        if not as_of_dates_consistent(etfs):
            st.warning("Funds have different holdings dates; results mix snapshots.")
        missing = [f["ticker"] for f in funds if f["ticker"] not in etfs]
        if missing:
            st.caption(f"Not downloaded: {', '.join(missing)}")
        st.divider()
        st.subheader("Your portfolio (A)")
        portfolio = allocation_editor(index, "pa", {"IVV": 33.34, "ITOT": 33.33, "IVW": 33.33})
    if page == "Portfolio Exposure":
        if portfolio is None:
            st.header("Portfolio Exposure")
            st.info("Enter a valid portfolio in the sidebar.")
        else:
            page_exposure(sig, portfolio)
    elif page == "ETF Overlap":
        page_overlap(sig, index)
    elif page == "Stock Lookup":
        page_lookup(index, portfolio)
    elif page == "Concentration & Comparison":
        page_concentration(sig, index, portfolio)
    elif page == "Algorithm Benchmark":
        page_benchmark(index)
    elif page == "Data & Method":
        page_data(index, etfs, funds, log)
    else:
        page_fundamentals(analyze(sig, tuple(portfolio.allocations.items()))[0] if portfolio else None)
    st.caption("Educational project (SI 507). Not investment advice. Holdings concentration is not a full risk model.")


main()
