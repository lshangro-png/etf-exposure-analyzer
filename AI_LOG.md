# AI_LOG — build log of LLM use

One entry per session in which an LLM was used. "What I kept / changed /
why" entries are the student's own account. Items marked
**[needs student confirmation]** are not yet confirmed and must not be read
as fact.

Who did what, in short: the student set the research direction, the scope
decisions and the acceptance criteria; ChatGPT was a planning and review
collaborator (Sessions 1 and 5); Claude Code wrote the code, tests and
documents and ran every command and measurement (Sessions 2–4 and 6).
No code was edited by hand outside these sessions as far as the git history
shows (every commit was made through Claude Code); whether the student made
any manual edits inside them is **[needs student confirmation]**.

---

## Session 1 — ChatGPT: project planning

- **Date:** before 2026-12-06 **[needs student confirmation: exact date(s)]**
- **Model:** ChatGPT **[needs student confirmation: exact model]**
- **What I asked:** Discuss the scope of the ETF Portfolio Exposure and
  Concentration Risk Analyzer after the instructor's pre-proposal feedback,
  check it against the SI 507 rubric, and draft a detailed development prompt
  for a coding assistant.
- **Roles:** The research direction — look-through ETF exposure and hidden
  concentration — was mine. ChatGPT acted as a planning collaborator: in
  discussion with it I settled the data structures, the financial metrics,
  the test plan and the project scope, and it helped write these up as the
  proposal and the development prompt.
- **What I kept:** The research direction on ETF look-through exposure and
  concentration.
- **What changed through the discussion:** The data structures, financial
  metrics, testing approach and scope became concrete; earnings-report
  analysis was made an optional extension rather than part of the core.
- **Why:** I wanted a project with real financial use that also meets the
  course's data-structures-and-algorithms requirements, with a controlled
  scope.
- Related decision (stated in my prompt for Session 2): the instructor's
  optional idea of an API pipeline for judging earnings reports was **not**
  put in the core, because it is not required and is outside the DS&A focus.
  It later became the optional, experimental SEC EDGAR fundamentals page,
  which uses no AI model (Session 4).

---

## Session 2 — Claude Code: check-in stage (repository, data, loader)

- **Date:** 2026-12-06
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code (desktop app)
- **What I asked:** Read the four course documents, check my plan against the
  rubric, then build the check-in: project folder and git repo, initial
  SPEC.md and AI_LOG.md, verified download of real IVV/ITOT/IVW holdings,
  minimal loading and cleaning code, real terminal output, and a half-page
  check-in PDF.
- **What the model produced:**
  - `src/etf_analyzer/models.py` (Holding, ETF, CleaningReport),
    `src/etf_analyzer/loader.py`, `scripts/fetch_holdings.py`,
    `scripts/load_summary.py`, `tests/test_loader.py` with synthetic fixtures,
    `SPEC.md` v0.1, `README.md`, and the check-in PDF draft.
  - Findings from the real files that changed the design:
    1. The old iShares `.ajax?fileType=csv` link now returns HTML; the page's
       `latest-holdings.csv` rounds weights to whole percent. The model
       switched to the "Detailed Holdings and Analytics" download.
    2. Even that file rounds weights to 0.01 pp (1,235 ITOT equity rows show
       0.00), so weights are recomputed from market value over total fund
       market value and the reported column is used only as a cross-check
       (max difference 0.0050 pp).
    3. Column layouts differ (ITOT has no `Type` column, uses `Weight (%)`),
       so columns are read by header name.
    4. Ticker hazards: `JPM` also names a cash-collateral line in IVW; `SOC`
       names two companies in ITOT; nine ITOT rows have ticker `-`. These led
       to the reason codes in SPEC.md B.4.
  - It read BlackRock's general website terms, which limit redistribution of
    site content to personal, non-commercial use; raw CSVs are therefore kept
    out of git by default pending the student's decision.
- **What I kept:** The official iShares data source, the modular cleaning
  pipeline and the initial tests.
- **What I changed:** Using the problems found in the real files — missing
  values, ticker collisions and rounded weights — I had the cleaning rules
  tightened and the weights recomputed from market value.
- **Why:** Data quality directly determines the later exposure and
  concentration results.

---

## Session 3 — Claude Code: finishing the check-in (repository and final PDF)

- **Date:** 2026-12-08
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code (desktop app)
- **What I asked:** Re-check the course documents and the project state, rerun
  the loader, audit `.gitignore` for private data and raw iShares CSVs, create
  and push the GitHub repository only after my confirmation, and produce the
  final check-in PDF with the real repository link and my confirmed statement.
- **What the model did:**
  - Reran `scripts/load_summary.py` on the 2026-12-04 snapshot: output was
    identical to `docs/checkin/terminal_output.txt`; `pytest` gave 19 passed.
  - Checked the tracked files for emails, absolute paths and keys (none
    found) and confirmed `data/raw/*.csv` and `.venv/` are ignored.
  - Flagged that the two earlier commits carried my Mac's hostname as the
    author email.
  - Created https://github.com/lshangro-png/etf-exposure-analyzer, pushed
    `main`, and confirmed the page loads without signing in (HTTP 200) and
    contains no raw CSVs.
  - Cloned the repository into an empty folder and followed the README:
    install, `fetch_holdings.py` (that day's files were as of 2026-12-07, so
    counts differ slightly from the 2026-12-04 snapshot, as the README warns),
    `load_summary.py`, and `pytest` (19 passed) all ran.
  - Replaced the two placeholders in the check-in PDF and removed the draft.
- **Decisions I made in this session:** public repository; raw iShares CSVs
  stay out of git; commit author rewritten to my GitHub no-reply address; I
  confirmed I read the Final Deliverables document, so the PDF uses the
  statement "I have read the Final Deliverables document, and I understand
  what the final submission must contain."; I approved creating and pushing
  the repository.
- **What I kept:** The finished loading pipeline, its tests and the real
  run results.
- **What I changed:** The GitHub repository and the check-in PDF were
  completed, and I decided not to store the raw iShares data in the
  repository.
- **Why:** So the instructor can open and reproduce the project, without
  breaching the data's redistribution limits.

---

## Session 4 — Claude Code: final project build

- **Date:** 2026-12-08
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code (desktop app)
- **What I asked:** Build the whole final project on top of the check-in
  code: forward/inverted indexes and baselines, portfolio exposure, overlap
  and concentration metrics, more real iShares funds, a reproducible benchmark
  (real and clearly labelled synthetic), a Streamlit dashboard, discriminating
  tests and a falsification test, final SPEC/README, an investigation of an
  SEC EDGAR / LLM extension, fresh-environment verification, a rubric
  self-assessment and a video script. Mid-session I sent a detailed
  proposal (two weight bases h and q, weighted overlap on q, top-1/5/10/20,
  sector HHI, portfolio comparison, the 65/25/10 test example, an
  exposure-based falsification line, suggested module layout).
- **What the model produced:**
  - Data: verified 15 more iShares product pages and download IDs (IVE, OEF,
    IJH, IJR, IWB, IWF, IWD, IWR, IWM, IWV, USMV, QUAL, MTUM, DGRO, IYW);
    three candidate IDs it tried returned other funds or errors and were
    dropped. New snapshot: 18 funds as of 2026-12-07, 13,171 holdings. New
    issues found: equity swaps in IJH/IJR (excluded as `non_common_equity`),
    `ADRO` naming a company and its CVR.
  - Code: `index.py`, `portfolio.py`, `overlap.py`, `concentration.py`,
    `benchmark.py`, `fundamentals.py`, `app.py`, `scripts/run_benchmark.py`;
    loader additions (Unknown sector, non-finite values, empty files,
    exchange, `load_snapshot`).
  - Tests: 153 passing, including `test_falsification.py`, `test_mutants.py`
    (negative controls) and Streamlit `AppTest` smoke tests.
  - Model-side corrections during the session (found by running code):
    a float-tolerance bug in allocation validation (100.01 % rejected), a
    test fixture that set the wrong sector, `add_etf` rebuilding the whole
    record list (made incremental), and a wrong raw-row total in the SPEC
    draft (18,457, corrected to the measured 13,373).
  - Extension decision: SEC EDGAR deterministic fundamentals implemented and
    unit-tested offline; live access needs a contact `SEC_USER_AGENT`
    (www.sec.gov returned 403 to a generic agent), so the page is disabled by
    default and labelled experimental. No LLM component was added: it would
    need a paid key and a repeated-run agreement evaluation that could not be
    done credibly.
- **What I kept:** The forward and inverted indexes, the three lookup
  methods, the portfolio exposure analysis, the concentration metrics and the
  Streamlit interface.
- **What I changed:** Through the more detailed proposal sent mid-session I
  fixed the calculation conventions of the financial metrics, the way the
  algorithms are compared, the test cases and the final acceptance criteria,
  and kept earnings analysis as a separate optional feature.
- **Why:** To make the financial calculations correct, the algorithm tests
  meaningful, and the project runnable without any extra API.
- Later in the session I approved pushing the two final commits to the public
  repository (pushed 2026-12-08, commit `0c64615`).

---

## Session 5 — ChatGPT: final code review

- **Date:** 2026-12-09
- **Model:** ChatGPT **[needs student confirmation: exact model]**
- **Task:** Review the public GitHub repository against the course rubric:
  code quality, likely problems, and room to simplify.
- **What I kept:** The existing core features, the modular architecture and
  the algorithm comparison.
- **Suggested changes:** Check ticker collisions, correct the complexity
  statements, reduce repeated computation, complete AI_LOG, and check whether
  the fundamentals module really works.
- **Why:** The project was essentially complete, so correctness, readability
  and reproducibility mattered more than new features.

---

## Session 6 — Claude Code: final changes and verification

- **Date:** 2026-12-09
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code (desktop app)
- **What I asked:** Act on the Session 5 review (final code review,
  refactoring and submission audit), then a usability and explainability
  review of the Streamlit app for readers without a finance background, then
  a product-value review: evaluate every feature, keep useful ones, flag
  rather than make product-level removals. No new major features, no pushing
  without my approval.
- **What the model found and changed** (details in SPEC v1.1):
  - *Bug — security identity:* `ADRO` is the Chinook Therapeutics shares in
    IWM/IWV but the Chinook CVR in ITOT; the index added them together as one
    security and counted them as overlap. New rule: ticker + canonical name
    (spelling differences removed); different canonical names across funds
    are split into `TICKER~NAME` keys everywhere (indexes, exposure, overlap,
    lookup, counts). Inside one fund, harmless spelling variants are now
    merged instead of excluded. Distinct securities: 3,031 → 3,032.
  - *Allocation tolerance:* totals within 100 % ± 0.01 were used unscaled, so
    up to 0.01 % of the portfolio could leak into or out of the "residual".
    Accepted totals are now divided by themselves; the residual is now only
    the part of the funds not included in the equity analysis (cash,
    derivatives and excluded rows — not necessarily non-equity).
  - *Invariants:* `Portfolio.allocations` and the index's public dictionaries
    were mutable despite documented invariants; they are now read-only views,
    and `Portfolio` validates itself on construction. Removing the last fund
    and replacing a fund are tested.
  - *Complexity and evidence:* SPEC §3.4 rewritten (exposure table cost
    includes the shared exposure pass and sort; weighted overlap with and
    without normalisation; incremental updates vs the flat B1 records). A
    controlled exposure-table workload (exposures, sort, one lookup per
    security) is now measured with each method instead of being derived from
    per-lookup medians: 2.15 ms (index) vs 6.33 ms (probe) vs 968 ms (scan)
    for the default portfolio; the complete production function is timed
    separately and Streamlit page time is not benchmarked — the index's lead over probing
    is 2–3×, smaller than the earlier derived estimate (~7×). The update
    benchmark now compares `add_etf` with a full `HoldingsIndex` rebuild
    (2.80 ms vs 11.86 ms) instead of with the inverted index alone.
  - *Refactoring:* each fund normalised once per overlap matrix; one set
    intersection per pair; one sort shared by all top-N figures; HHI reused
    for effective holdings; exposure ranking and sectors cached per analyzer;
    Streamlit results cached per input instead of recomputed on every rerun.
  - *Tests:* `test_mutants.py` now swaps each wrong version into the
    production code and runs the real known-answer tests (previously it
    checked copies of the assertions); new `test_identity.py`,
    `test_insights.py`, boundary tests for the tolerance, read-only and
    empty-index tests, and app tests for split tickers, empty selections and
    the overlap matrix. Offline GitHub Actions workflow added.
  - *App:* plain-English introduction, tooltips for every metric, method and
    limitations in expanders, deterministic findings generated from computed
    numbers (`insights.py`, no AI model), a "how the three methods find a
    stock" section and the measured exposure-table chart on the benchmark
    page; a Stock Lookup chooser for split tickers.
  - *Fundamentals:* still not verified against live SEC responses (that would
    need my contact details as `SEC_USER_AGENT`); kept experimental, off by
    default, and labelled as not yet live-verified.
- **Final refinements (same day, at my request, no new features):** the
  residual is described as fund assets not included in the equity analysis
  (not necessarily non-equity); benchmark text separates the controlled
  exposure-table workload, the complete production function and the
  (unbenchmarked) Streamlit runtime; `requirements.txt` bounds set to the
  tested versions and an exact `requirements-lock.txt` added; Fundamentals
  kept experimental (no live SEC validation was done).
- **Verification:** see `docs/final_verification.md` (fresh clone, download,
  tests, benchmark, app, GitHub Actions run).
- **What I kept / changed / why:** **[needs student confirmation — to be
  written by the student after reviewing these changes]**

