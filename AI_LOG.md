# AI_LOG — AI-Assisted Development

I used ChatGPT for project planning, technical discussions, and code review, and Claude Code for implementation, testing, debugging, and documentation. I directed the project scope, functional requirements, product design, and development decisions.

## Session 1 — Project Planning

**Date:** 2026-12-04  
**Tool:** ChatGPT

**Task:** Discuss the project direction and develop a plan based on the instructor's feedback and course requirements.

**Kept / Changed:** Retained the ETF exposure and concentration analysis concept, refined the data structures, financial metrics, and testing strategy, and treated fundamental analysis as an optional extension.

**Reason:** I wanted the project to address a meaningful financial problem while demonstrating relevant data structures and algorithms.

## Session 2 — Initial Development

**Date:** 2026-12-06  
**Tool:** Claude Code (Claude Opus 5.5)

**Task:** Obtain real ETF holdings data and develop the initial data pipeline, project structure, and tests.

**Kept / Changed:** Retained the official iShares data source and modular design. Refined the cleaning rules to address security identifier conflicts, missing data, and rounded holding weights.

**Reason:** Data quality directly affects the accuracy of subsequent financial calculations.

## Session 3 — Check-in Preparation

**Date:** 2026-12-08  
**Tool:** Claude Code (Claude Opus 5.5)

**Task:** Verify data loading and test results, prepare the GitHub repository, and finalize the check-in PDF.

**Kept / Changed:** Retained the existing data pipeline and tests. Used download scripts instead of storing raw holdings files directly in the repository.

**Reason:** This supports reproducibility while respecting data redistribution restrictions.

## Session 4 — Full Project Development

**Date:** 2026-12-08  
**Tools:** ChatGPT, Claude Code (Claude Opus 5.5)

**Task:** Refine the implementation specification and develop the core algorithms, financial analytics, Streamlit interface, and performance benchmarks.

**Kept / Changed:** Retained the dual-index design, three lookup algorithms, and core financial analytics. Clarified weight definitions, test cases, and acceptance criteria. Kept fundamental analysis as a separate experimental feature.

**Reason:** I wanted precise financial calculations, meaningful algorithm evaluation, and a core application that could run independently of external API credentials.

## Session 5 — Code Review and Product Evaluation

**Date:** 2026-12-09  
**Tool:** ChatGPT (GPT-6.2)

**Task:** Review the project against the course requirements, identify potential issues, and evaluate opportunities for improvement and simplification.

**Kept / Changed:** Retained financial features that provide distinct analytical value. Requested improvements to security identification, complexity analysis, redundant computations, and explanations within the interface.

**Reason:** I wanted to build a relatively complete financial product without unnecessary complexity. Features should be evaluated based on their practical usefulness and incremental value rather than their quantity.

## Session 6 — Final Refinement and Verification

**Date:** 2026-12-09 (log finalized 2026-12-10)  
**Tool:** Claude Code (Claude Opus 5.5)

**Task:** Refine the implementation based on the review findings and verify correctness and reproducibility.

**Kept / Changed:** Retained the core algorithms, financial analytics, and useful visualizations. Improved security identification, computational efficiency, test quality, interface explanations, and dependency management. Clarified the limitations of the experimental fundamentals module.

**Reason:** These changes improve correctness, readability, and maintainability without sacrificing useful functionality. The final verification report recorded 184 passing tests, and the offline test suite passed on GitHub Actions.

## Session 7 — Pre-Submission Polish

**Date:** 2026-12-11  
**Tool:** Claude Code (Claude Opus 5.5)

**Task:** Make a final usability and correctness review without adding features, and separate the technical evaluation from the analysis pages after rereading the course specification.

**Kept / Changed:** Retained all financial analytics, algorithms, benchmark evidence and tests. Fixed truncated labels and table columns, Markdown rendering of split security keys (`ADRO~…`), and consistent security-level terminology. Labelled the saved benchmark with its dataset and added a warning when it differs from the loaded snapshot. Moved the Algorithm Benchmark into a separate Technical evaluation sidebar section with the complexity table, preprocessing cost, memory and scalability results. Kept Fundamentals experimental; it now flags revenue and net income from different fiscal years and documents that cached SEC responses are never refreshed.

**Reason:** I wanted the interface to feel like a real product while keeping the algorithm justification and evaluation evidence the course requires. The full test suite passed (189 tests).

## Session 8 — Final Test Hardening and Verification

**Date:** 2026-12-11  
**Tool:** Claude Code (Claude Opus 5.5)

**Task:** Remove snapshot-specific assumptions from the real-data tests, explain the exceptional update costs below the complexity table, and verify a clean clone with freshly downloaded holdings.

**Kept / Changed:** Retained the product design, financial analytics and real-data validation. The benchmark-warning test now uses controlled matching and mismatching snapshots; the Stock Lookup and identity tests read tickers and splits from whatever snapshot is loaded, while ADRO-specific behaviour stays in fixtures. A clean clone with the newer 2026-12-10 holdings passed all 191 tests and showed the benchmark-dataset warning as intended.

**Reason:** A later download can legitimately differ from the saved data, so the tests should check the rules rather than one day's holdings.

---

The core financial calculations use deterministic Python algorithms and do not rely on an LLM API.
