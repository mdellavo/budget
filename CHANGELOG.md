# Changelog

Changes by date, generated from the git history by `scripts/changelog.sh`.

## 2026-12-26

- Add generated changelog script and workflow (13b81c3)
- Add GitHub Pages landing page (e50409d)
- Refresh README and add AGENTS.md (e5a299a)
- Fix Docker image and env setup (3e4ff99)
- Require sqlalchemy[asyncio] so greenlet is installed (fa2708d)

## 2026-12-18

- Ignore Terraform state and variable files (217f104)

## 2026-12-02

- Commit pending work in progress (f79485f)

## 2026-06-10

- Fix TestSimplefinRoutes tests failing in CI due to missing Redis (95cf2b1)
- Add Last Month preset shortcut to Overview date filter bar (8d253cf)

## 2026-04-04

- Fix merchant duplicate UNIQUE constraint error during concurrent enrichment (2c77f22)

## 2026-04-03

- Add cancel and restart for in-progress SimpleFIN syncs (7303333)
- Fix test_queries to match new merchant (name, location) identity (e81903b)
- Add Google Places merchant enrichment and name+location uniqueness (a5c3ce4)

## 2026-03-30

- Fix all frontend ESLint warnings (90c2fee)
- Add ATM Fee Report, SimpleFIN re-enrich all, and scheduled sync deduplication (38ade1f)

## 2026-03-23

- Fix Over/Under calculation for negative expense amounts (c243640)
- Restructure Forecast 'This Month' section with individual recurring items (1dd637c)

## 2026-03-22

- Add expand/collapse to 'This month' forecast category rows (cf503bc)
- Fix forecast 'This month' to use flat cost for fixed items, group by Fixed/Variable (c768754)
- Group forecast cash flow items under Fixed / Variable sub-sections (bcb0e69)
- Fix Overview page race condition: MTD selected but all-time data loads (c3998c9)
- Add AI summary to Forecast page (b37ece3)
- Pass page context to ReportSummarizer for tailored AI summaries (408d98a)
- Add dismiss button to Low Confidence Review page (cdb94e0)
- Auto-fill category when subcategory is selected in edit modal (3826b92)
- Add collapse/expand toggle to AI summary card (ef7f9fb)
- Confirm sync when last sync was within 4 hours (a9ac191)
- Fix duplicate SimpleFIN syncs from scheduler restarts (c14ab1a)
- Add startup log message to all RQ job entry points (444aae6)
- Fix datetime display to respect user timezone (0b8ba2e)
- Add scheduled SimpleFIN auto-sync via rq-scheduler (9512d54)
- Add Forecast page and fix CARD pattern recognition (0152738)

## 2026-03-21

- Add unified Alerts page with pattern-based anomaly detection (6b91c36)
- Fix report links, overview defaults, and AI summary improvements (804fc5d)
- Fix mypy errors and add suspicious/low-confidence transaction UI (2d87421)

## 2026-03-16

- Fix pending flag for transactions in SimpleFIN transactions[] array (d0e2545)
- Add suspicious transaction dismiss and merchant safe actions (3f7c485)

## 2026-03-14

- Add SimpleFIN sync improvements: per-account toggle, re-enrich, and date extraction (8086170)

## 2026-03-12

- Add confidence score, suspicious score, SimpleFIN sync, and report pages (2c12ebe)

## 2026-03-08

- Track token usage on AI summary cache and display on debug page (908a75a)
- Add transaction histogram, advanced filters panel, and empty-state improvements (1726888)
- Skip AI summary API calls when underlying data is empty (922581f)
- Add import detail page with stats and monthly histogram (0fd6876)
- Add Alembic migrations, mixed categories, import delete, and misc features (f520221)

## 2026-03-07

- Add enrichment batch tracking and Debug page (768e116)

## 2026-03-04

- Fix test_upsert_reimport_resets to reflect upsert-by-fingerprint behaviour (180a264)
- Add paired transfer linking with Transfers audit page (7a94e3b)
- Add Tags page, Duplicates page, sidebar reorder, and help coverage (b4fb2a8)

## 2026-03-03

- Switch transaction import from INSERT IGNORE to upsert by fingerprint (e3b2759)
- Add AI summaries, yearly reports, sidebar grouping, and UX improvements (e185b18)
- Add markdown in AI summaries, AiSummaryCard component, and tests (5882901)

## 2026-03-02

- Add GitHub Actions CI for backend and frontend tests (466e881)
- Add YearlyPage, SpendingChart, fixed-point math, and comprehensive tests (c2de92e)

## 2026-02-28

- Fix budget pie chart overlapping progress bars (561b48c)
- Add Transfer category, budget pie chart, and transaction sum (0e2c034)

## 2026-02-27

- Add Overview date filtering, chart drill-through, ATM category, and update docs (dd7b173)

## 2026-02-26

- Add budgets, category classification, and Budget Wizard (814064f)
- Add help page and contextual help icons (e3f846b)

## 2026-02-25

- Add auth tests: login flows, Google OAuth, and endpoint protection (24b83f6)
- add frontend env (29a947a)
- Add Google OAuth sign-in and update README (936364b)
- Enforce NOT NULL on all user_id foreign keys (724f312)

## 2026-02-23

- touch (dac868a)
- TrendPage: 5-year default range + URL search param state (841aeb3)
- Add Trends page with month-over-month expense line chart by category (d47106c)
- Add autocomplete to TransactionsPage filter bar for merchant, category, subcategory, and account (58dafaf)
- Add cardholder filter autocomplete to TransactionsPage (8b63995)
- Add in-progress import spinner to Sidebar (f936602)
- Add Re-enrich Import feature (49a12c7)
- Add CardHolder feature with full test coverage (a8de353)

## 2026-02-22

- Add re-enrichment endpoint and tests (54af652)
- Add raw_description field to preserve original CSV transaction text (2db1a3d)
- Move 'Merge duplicates' from sidebar to MerchantsPage header (55dc6d9)
- Refactor backend architecture, add test suite, and tooling (4b680ad)
- Add frontend linting, formatting, and type-checking infrastructure (71fa8c3)
- initial import (7157fae)
