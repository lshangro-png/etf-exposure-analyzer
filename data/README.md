# Data

| Path | Committed? | What it is |
|---|---|---|
| `sources.json` | yes | The 18 funds: ticker, name, category, iShares portfolio id, product page, download URL template |
| `raw/<TICKER>_holdings.csv` | **no** | Official iShares "Detailed Holdings" files, saved unchanged by `scripts/fetch_holdings.py` |
| `raw/fetch_log.json` | yes | For each file: URL, download time (UTC), bytes, SHA-256, holdings as-of date |
| `raw/archive_2026-12-04/` | no | Local copy of the three files used for the Dec 8 check-in |
| `cache/sec/` | no | Optional SEC EDGAR responses (experimental fundamentals page) |

**Why raw files are not in git.** BlackRock's website terms allow downloads for
personal, non-commercial use and restrict redistribution. The fetch script
re-downloads the current files from the official source:

```bash
python scripts/fetch_holdings.py          # all 18 funds
python scripts/fetch_holdings.py IVV ITOT # only some
```

iShares publishes holdings daily, so a new download normally has a later as-of
date than the snapshot described in `SPEC.md` (2026-12-07). Counts will differ
slightly; the cleaning rules and tests do not depend on a particular date. To
check that your files are the same as the snapshot, compare their SHA-256 with
`raw/fetch_log.json`.
