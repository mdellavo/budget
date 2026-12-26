# AGENTS.md

Guidance for coding agents working in this repo. User-facing docs are in `README.md`.

## Project

Budget is a self-hosted personal finance app. Transactions come in by CSV upload or SimpleFIN sync. Claude enriches them (merchant, category, recurring, confidence and suspicious scores). React pages show reports, budgets, alerts and forecasts.

- **Backend**: Python 3.13, FastAPI (async), SQLAlchemy 2 (async) on SQLite (aiosqlite) or PostgreSQL (asyncpg), Alembic, Anthropic SDK
- **Jobs**: Redis + RQ (`enrichment` queue) + rq-scheduler
- **Frontend**: React 18, TypeScript, React Router 6, Tailwind CSS 4, Vite, Plotly.js (loaded from a CDN in `frontend/index.html`)
- **Infra**: Terraform for AWS in `infra/`

## Layout

| Path | Purpose |
|------|---------|
| `budget/main.py` | FastAPI app, all routes, startup (runs `alembic upgrade head`, registers SimpleFIN schedules) |
| `budget/models.py` | SQLAlchemy ORM models |
| `budget/database.py` | Engine, session factory, `get_db` dependency (`DATABASE_URL`) |
| `budget/dialect.py` | Portable SQL helpers: `format_date()` and `upsert_insert()` |
| `budget/query.py` | Data access layer: one `*Queries` class per domain, created per request with an `AsyncSession` |
| `budget/ai.py` | Claude integrations: `ColumnDetector`, `TransactionEnricher`, `QueryParser`, `MerchantDuplicateFinder`, `ReportSummarizer` |
| `budget/jobs.py` | RQ job entry points: CSV enrichment, re-enrichment, SimpleFIN sync, Google Places lookups |
| `budget/places.py` | Google Places client |
| `budget/auth.py` | JWT and password auth (`SECRET_KEY`) |
| `alembic/versions/` | Migrations, numbered `NNNN_description.py` |
| `tests/` | pytest suite; fixtures in `tests/conftest.py` |
| `frontend/src/pages/` | One page per route (routes in `App.tsx`), with a `*.test.tsx` next to most pages |
| `frontend/src/api/client.ts` | Typed API client (base path `/api`, which Vite proxies to `:8000`) |
| `frontend/src/mocks/` | MSW handlers for frontend tests |
| `scripts/seed_user.py` | Create a login user |

## Commands

Use the virtualenv binaries (`./venv/bin/...`). Frontend commands run from `frontend/`.

```bash
python -m venv venv && ./venv/bin/pip install -r requirements.txt -r requirements-dev.txt
cd frontend && npm ci

./venv/bin/pytest                     # all backend tests (in-memory SQLite; Redis and Claude are mocked)
./venv/bin/pytest tests/test_api.py   # one file
TEST_DATABASE_URL=postgresql+asyncpg://... ./venv/bin/pytest   # against PostgreSQL (drops and recreates tables)
npm test -- --run                     # frontend tests (Vitest + happy-dom + MSW)
npm run typecheck                     # tsc --noEmit
npm run lint                          # ESLint
npm run format:check                  # Prettier (npm run format to fix)
pre-commit run --all-files            # black, isort, mypy, flake8 and the frontend checks
./run-tests.sh                        # pytest, frontend tests and pre-commit

./dev.sh                              # tmux: API :8000, worker, scheduler, Vite :5173 (needs tmux and Docker)
docker compose up --build             # full stack
./venv/bin/alembic revision --autogenerate -m "describe change"   # after editing models.py
```

Use Node 26 (`.nvmrc`; `nvm use`), the version CI uses.

## Conventions

- Python: black (line length 88), isort `profile = "black"`, flake8 ignores E203/E501, mypy on `budget/`. Code is async throughout.
- Amounts are `Decimal`. Expenses are **negative** and income is **positive**. The frontend converts amounts to integer cents with `parseAmount` (`frontend/src/lib/format.ts`).
- `Transaction` links to `Subcategory`. Reach the category through `subcategory.category`.
- Pagination is keyset-based on `after_id`. Paginated query methods return `(items, has_more, next_cursor)`.
- `query.py` uses `from __future__ import annotations`. In a class that has a method named `list`, annotate with `Sequence[T]`, not `list[T]`. This is also why `MerchantQueries.paginate()` is not called `list()`.
- SQL must run on both SQLite and PostgreSQL. Use `format_date()` instead of `func.strftime`, use `upsert_insert(db, table)` for `ON CONFLICT`, and compare `Transaction.date` with `date` objects, not strings.
- Never `asyncio.gather()` queries that share one `AsyncSession`. Await them one at a time (`_in_order()` in `main.py`).
- After an enrichment or a transaction edit, call `AiSummaryCacheQueries.invalidate_all()`.
- Schema changes need a new Alembic migration. Never edit a migration that has already been applied.
- Frontend: TypeScript strict, Prettier (`frontend/.prettierrc`), ESLint (`frontend/eslint.config.js`), Tailwind utility classes.

## Making a change

1. Add or update tests: `tests/` for the backend, `frontend/src/**/*.test.tsx` for the frontend.
2. For a user-facing change, also update the Help page (`frontend/src/pages/HelpPage.tsx`) and the README Features list.
3. Before finishing, run `./venv/bin/pytest`, `npm test -- --run`, `npm run typecheck`, `npm run lint` and `npm run format:check`.
4. CI (`.github/workflows/ci.yml`) runs the full backend suite on SQLite and on PostgreSQL (including `alembic upgrade head`), plus the frontend checks and build, on every push and pull request. Schema changes must migrate cleanly on both databases.
5. `CHANGELOG.md` is maintained by hand. For a notable change, add a short past-tense bullet under today's date (`## YYYY-MM-DD`, newest first), creating the heading if it doesn't exist yet.

## Safety

- The repo is public. Never commit secrets (`.env`, `frontend/.env`, `infra/terraform.tfvars`, Terraform state) or real financial data (bank CSVs, `*.db` files, SimpleFIN access URLs). `.gitignore` already covers these. Keep it that way.
- Test fixtures must use made-up accounts, merchants and amounts.
- Don't call the real Anthropic, SimpleFIN or Google APIs from tests. Mock them, as the existing tests do.
- Never run `terraform apply` or deploy commands unless the user asks.
