"""ETF Portfolio Exposure and Concentration Risk Analyzer (SI 507 capstone).

Modules:
    models         Holding, ETF and CleaningReport value objects.
    loader         Parse and clean official iShares holdings CSV files.
    index          HoldingsIndex (forward + inverted) and baseline lookups.
    portfolio      Portfolio allocations and look-through exposure.
    overlap        Common holdings, Jaccard and weighted overlap.
    concentration  Top-N, HHI, effective N, sectors, PortfolioAnalyzer, compare.
    benchmark      Timing helpers used by scripts/run_benchmark.py.
    fundamentals   Experimental SEC EDGAR client (off unless SEC_USER_AGENT is set).
"""
