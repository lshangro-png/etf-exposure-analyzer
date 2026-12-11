# Final verification log

Latest run: 2026-12-09, candidate commit `538ab31` (final review), with the
dependency and wording refinements checked again afterwards (below). Machine:
macOS 15.6.1, Apple arm64, Python 3.13.9 (Anaconda interpreter used to create
the venv; the macOS system `python3` is 3.9.6, below the README's 3.11
minimum, and was not used). `pip install -r requirements.txt` installed
Streamlit 1.68.0, pandas 3.1.2, altair 6.4.0 and pytest 9.2.0.

## Fresh environment (clone of the committed candidate into an empty folder)

| Step (README command) | Result |
|---|---|
| `git clone …` | `data/raw/` contains only `fetch_log.json` and the archive log — no raw CSVs |
| `python3 -m venv .venv` / `pip install -r requirements.txt` | installed without errors |
| `python -m pytest` **before** downloading | 166 passed, 18 skipped (real-data and app tests skip without data — the same run GitHub Actions does) |
| `python scripts/fetch_holdings.py` | 18 files downloaded, all as of 2026-12-07; SHA-256 of all 18 identical to the committed `fetch_log.json` |
| `python scripts/load_summary.py` | 13,171 equity holdings across 18 ETFs; 3,031 distinct tickers, 3,032 distinct securities (ADRO split into shares and CVR) |
| `python -m pytest` | **184 passed**, 0 failed, 0 skipped (22.7 s) |
| `python scripts/run_benchmark.py --quick` | ran; inverted 0.22 µs, probe 1.55 µs, scan 384 µs per lookup; build 1.55 ms; exposure table (default portfolio) 2.22 / 5.68 / 924 ms — consistent with the committed full run |
| `streamlit run app.py` (port 8502) | server healthy (`/_stcore/health` → 200); Stock Lookup with input `adro` warned that the ticker names 2 securities and offered both; other modes exercised by `tests/test_app.py` in the same clone |

## Continuous integration (GitHub Actions)

- Workflow `tests` (`.github/workflows/tests.yml`, Ubuntu, Python 3.12, no
  credentials, no data download) ran on the push of commit `a3ba802` on
  2026-12-09: run 48238082997, **success**, 29 s — `166 passed, 18 skipped`
  (the skipped tests need the iShares files). It installed the same package
  versions as the local runs (Streamlit 1.68.0, pandas 3.1.2, altair 6.4.0,
  numpy 2.5.5, pytest 9.2.0).

## Dependency reproducibility

- `requirements.txt` lists every directly imported third-party package with
  bounds starting at the tested versions; `requirements-lock.txt` pins the
  exact versions of all 37 installed packages.
- In the clean clone (with data), separate fresh virtual environments built
  from each file both gave **184 passed** (Python 3.13.9).
- Minimum Python: 3.11 for `requirements.txt` (Streamlit 1.68 and pandas 3
  require it); 3.12 for the lock file (numpy 2.5.5 requires it). Python 3.11
  itself was not tested.

## Final polish (2026-12-11)

After the pre-submission polish (navigation split, labels, terminology,
benchmark dataset notice, Fundamentals period flag):
`python -m pytest` → **189 passed**, 0 failed, 0 skipped (with data);
`pyflakes` clean. Pages were checked in a browser at 1280 and 1024 px widths
(labels, Lookup and Overlap tables, grouped benchmark chart, split key
`ADRO~…` rendered without strikethrough, switching between the Analysis and
Technical evaluation sections), and `docs/screenshots/` were recaptured.
The clean-clone and GitHub Actions results above refer to the earlier
commits; CI runs again on the next push.

## Clean clone with a newer download (2026-12-11)

Clone of candidate commit `4518f63` into an empty folder, fresh venv
(Python 3.13.9), `pip install -r requirements.txt`:

| Step | Result |
|---|---|
| `python -m pytest` before downloading | 169 passed, 22 skipped |
| `python scripts/fetch_holdings.py` | 18 files, all **as of 2026-12-10** (a newer snapshot than the committed 2026-12-07 log) |
| `python scripts/load_summary.py` | 13,166 equity holdings across 18 ETFs; 3,031 tickers, 3,032 securities; ADRO still split (shares vs CVR); new warning: IWD recomputed weights differ from reported ones by up to 0.0052 pp (tolerance 0.0051 pp; reported as a warning, not an error) |
| `python -m pytest` | **191 passed**, 0 failed, 0 skipped |
| `streamlit run app.py`, Algorithm Benchmark | the saved results (2026-12-07) were flagged: "holding records: benchmark 13171, loaded 13166; holdings dates: benchmark ['2026-12-07'], loaded ['2026-12-10']" |
| `python scripts/run_benchmark.py --quick`, then reload | warning gone; dataset line shows 13,166 records as of 2026-12-10; inverted 0.23 µs, probe 1.94 µs, scan 498 µs per lookup; exposure table (default) 2.44 / 5.91 / 1,141 ms |

The committed `results/` and SPEC numbers still describe the 2026-12-07
snapshot; the quick run above changed only the clone.

## Development environment checks

- Full benchmark (`python scripts/run_benchmark.py`, 7 repeats) regenerated
  `results/`; its numbers are the ones quoted in SPEC §3.5 and README.
- All 7 pages (6 analysis pages + Algorithm Benchmark under Technical evaluation) render without exceptions (`tests/test_app.py`, Streamlit
  `AppTest`): default portfolio, invalid allocation message, empty ETF
  selection, present / absent / blank / split tickers, overlap matrix with
  fewer than two funds, Fundamentals disabled without `SEC_USER_AGENT`.
  Pages were also inspected in a browser at 1440×900, and the screenshots in
  `docs/screenshots/` were recaptured from the running app.
- `pyflakes` reports no unused imports or variables in `src/`, `app.py`,
  `scripts/` or `tests/`.
- Tracked files scanned for e-mail addresses, absolute local paths and API
  keys: none found. Raw iShares CSVs, `.env`, `.venv/` and `data/cache/` are
  git-ignored.

## Known gaps

- The SEC EDGAR page was not exercised live (needs the user's own contact
  `SEC_USER_AGENT`); its logic is covered by offline tests only.
- GitHub Actions runs only the offline tests (no data download in CI); the
  real-data tests and app tests were run locally and in the clean clone.
- Not tested on Windows; Windows activation commands are documented but
  unverified.
- Timings vary between runs by roughly ±10–50 % for millisecond-scale
  measurements (e.g. `exposure_table()` for the 18-fund portfolio: 19.4 ms in
  the full run, 9.9 ms in the quick run in the clone).
- A fresh download on a later date will produce a different snapshot; counts
  in SPEC.md refer to 2026-12-07.
