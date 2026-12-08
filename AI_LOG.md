# AI_LOG — build log of LLM use

One entry per session in which an LLM was used. Items marked
**[pending review]** need the student's own confirmation before they are
treated as final; they will be updated after review.

---

## Session 1 — ChatGPT: project scope and development prompt

- **Date:** [pending review — student to fill in the date(s)]
- **Model:** ChatGPT [pending review — student to fill in the exact model]
- **What I asked:** Discuss the scope of the ETF Portfolio Exposure and
  Concentration Risk Analyzer after the instructor's pre-proposal feedback,
  check it against the SI 507 rubric, and draft a detailed development prompt
  for a coding assistant.
- **What I kept:** [pending review]
- **What I changed:** [pending review]
- **Why:** [pending review]
- Known decision from this stage (stated by the student in the prompt for
  Session 2): the instructor's optional suggestion of an API pipeline for
  judging earnings reports was **not** included, because it is not required
  and is outside the DS&A focus.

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
- **What I kept:** [pending review]
- **What I changed:** [pending review]
- **Why:** [pending review]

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
- **What I kept / changed in the model's code and text, and why:**
  [pending review]
