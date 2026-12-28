# Changelog

Notable changes by date. Add an entry under the date when you make a notable change.

## 2026-12-28

- Upgraded the frontend to React 19 and ESLint 10, along with minor and patch updates to testing, lint and formatting tools
- Marked the existing data-loading effects that the stricter React Hooks lint rule now flags

## 2026-12-26

- Fixed the backend CI failure by requiring `sqlalchemy[asyncio]` so greenlet is installed
- Fixed the Docker image to include Alembic migrations and scripts, and passed `SECRET_KEY` and the Google keys through docker-compose
- Added a root `.env.example`, `AGENTS.md`, this changelog and a GitHub Pages landing page, and rewrote the README
- Licensed the project under the GNU General Public License v3.0 or later
- Added PostgreSQL support: portable date formatting and upserts, the asyncpg and psycopg drivers, and a PostgreSQL-compatible migration 0014
- Fixed the ATM report and the monthly and yearly summaries failing on PostgreSQL, and stopped running concurrent queries on one database session
- Upgraded vite, vitest, happy-dom, react-router-dom and typescript-eslint to clear all npm audit advisories, and moved the frontend to Node 26
- CI now runs the full backend test suite on SQLite and PostgreSQL and builds the frontend, and Dependabot checks dependencies weekly
- The API Docker image now uses Python 3.13, matching CI

## 2026-12-18

- Stopped tracking Terraform state and variable files, which can contain secrets

## 2026-12-02

- Added deleting merchants, cardholders, categories and subcategories, and renaming and deleting tags
- Recorded error and warning messages on SimpleFIN syncs
- Made `dev.sh` open the frontend in Chrome once the dev server is up

## 2026-06-10

- Added a Last Month preset to the Overview date filter
- Fixed SimpleFIN route tests that failed in CI without Redis

## 2026-04-04

- Fixed a merchant UNIQUE constraint error when concurrent enrichment batches create the same merchant

## 2026-04-03

- Added cancel and restart for in-progress SimpleFIN syncs
- Made merchants unique by name and location, with Claude extracting the location from bank descriptions
- Added Google Places merchant enrichment (address, phone, place type) with a manual Enrich button, active when `GOOGLE_PLACES_API_KEY` is set

## 2026-03-30

- Added the ATM Fee Report page, which finds surcharges embedded in ATM withdrawals
- Added a "Re-enrich all" action for SimpleFIN-synced transactions
- Fixed duplicate scheduled SimpleFIN syncs by keeping exactly one schedule per connection and skipping syncs that ran too recently
- Fixed all frontend ESLint warnings

## 2026-03-23

- Restructured the Forecast "This Month" section to list individual recurring charges under each fixed category
- Fixed the forecast Over/Under calculation for negative expense amounts

## 2026-03-22

- Added the Forecast page with end-of-month projections by category and a 3-month cash flow forecast, plus an AI summary
- Added scheduled SimpleFIN auto-sync via rq-scheduler, with an on/off toggle and an adjustable interval
- Fixed duplicate SimpleFIN syncs caused by scheduler restarts, and added a confirmation when syncing again within 4 hours
- Added a dismiss button to the Low Confidence Review page, a collapsible AI summary card and category auto-fill when picking a subcategory
- Fixed timestamps to display in the user's timezone and fixed the Overview page loading all-time data when Month to date was selected
- Made AI summaries tailor their content to each report page

## 2026-03-21

- Added a unified Alerts page that combines Claude's suspicious flags with rule-based alerts for unusual amounts, new merchants, bill increases and possible duplicates
- AI summaries now link to filtered transaction views
- Fixed uncategorized transaction links, the sign of Overview expenses and the net change calculation, and made Overview default to month-to-date
- Fixed all mypy errors

## 2026-03-16

- Added "Not suspicious" and "Never flag this merchant" actions to suppress suspicious-transaction false positives
- Fixed the pending flag for SimpleFIN transactions that are still marked pending

## 2026-03-14

- Added per-account SimpleFIN sync toggles and re-enrichment of a sync
- Corrected posting delays by using the transaction date found in SimpleFIN descriptions

## 2026-03-12

- Added SimpleFIN Bridge integration for connecting and syncing bank accounts
- Added Claude confidence and suspicious scores to transactions, with Low Confidence Review and Suspicious Transactions pages

## 2026-03-08

- Switched schema management to Alembic, with migrations applied automatically on startup
- Added the Mixed Categories page and deleting an import
- Added an import detail page with stats and a monthly histogram
- Added a transaction histogram and a "More filters" panel to the Transactions page
- Tracked AI summary token usage on the Debug page and skipped AI summary calls when there is no data

## 2026-03-07

- Added per-batch token tracking for enrichment and a Debug page showing estimated API cost

## 2026-03-04

- Added paired transfer linking and a Transfers audit page
- Added Tags and Duplicates pages, and reordered the sidebar

## 2026-03-03

- Added AI summaries to the Budgets, Categories, Recurring and Trends pages, plus a Yearly report page
- Re-importing a CSV now updates enriched fields instead of skipping existing rows
- Rendered markdown in AI summaries through a shared summary card component
- Grouped the sidebar into labelled sections and added transaction tags and extra transaction fields

## 2026-03-02

- Added GitHub Actions CI for backend and frontend tests
- Added the Yearly page and a reusable sunburst chart, and switched amount arithmetic to fixed-point

## 2026-02-28

- Added a Transfer category that is excluded from income and expense analytics
- Added a needs/wants/savings chart to the Budget page and a filtered total on the Transactions page
- Fixed the budget pie chart overlapping the progress bars

## 2026-02-27

- Added Overview date filtering, clickable chart drill-through and income/expense breakdown tables
- Added an ATM Withdrawal category and cost summaries on the Recurring page

## 2026-02-26

- Added budgets, Need/Want category classification and the Budget Wizard
- Added a Help page and contextual help icons on every page

## 2026-02-25

- Added Google OAuth sign-in
- Made `user_id` required on all user-owned records
- Added auth tests for login, Google OAuth and endpoint protection

## 2026-02-23

- Added the Card Holders page, with card numbers extracted during enrichment
- Added the Trends page with a month-over-month expense chart by category
- Added re-enrichment of a whole import and an in-progress import spinner in the sidebar
- Added autocomplete to the Transactions filter bar

## 2026-02-22

- Initial import of the app
- Split the backend into query and AI layers and added the pytest suite
- Added frontend linting, formatting, type-checking and Vitest tests
- Added transaction re-enrichment and preserved the original raw description
