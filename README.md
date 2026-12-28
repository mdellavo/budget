# Budget

A self-hosted personal finance app. It imports bank and credit card transactions (CSV upload or [SimpleFIN Bridge](https://beta-bridge.simplefin.org) sync), uses Claude to clean up and categorize them, and turns them into reports, budgets, alerts and forecasts.

## Stack

- **Backend**: Python 3.13, FastAPI, SQLAlchemy (async) on SQLite or PostgreSQL, Alembic migrations, Anthropic SDK
- **Jobs**: Redis 7 + RQ worker (enrichment, syncs) + rq-scheduler (scheduled SimpleFIN syncs)
- **Frontend**: React 18, TypeScript, React Router, Tailwind CSS 4, Vite, Plotly.js

## Features

- **Import**: CSV upload with Claude-detected column mapping, fingerprint-based deduplication on re-import, background enrichment with progress, abort and re-enrich, per-import detail and delete.
- **SimpleFIN sync**: claim a Setup Token, sync on demand or on a schedule (default every 12 hours, minimum 6), incremental and deduplicated by SimpleFIN transaction id, cancel or restart a running sync.
- **AI enrichment**: Claude assigns merchant, location, category/subcategory, tags, recurring flag, confidence score and suspicious score to each transaction. Optional Google Places lookup adds address, phone and place type to merchants.
- **Transactions**: filtering, sorting and autocomplete, natural-language search ("coffee shops last month"), inline editing, bulk re-enrich, exclude from analytics, merchant logos via logo.dev.
- **Reports**: Overview (Sankey, spending donut, date presets), Monthly and Yearly (sunburst, period-over-period change), Categories, Category Trends, Recurring Charges, ATM Fee Report.
- **Budgets**: monthly limits per category or subcategory, progress and history, Need/Want classification, a Budget Wizard (history-based or 50/30/20).
- **Alerts and review**: one Alerts feed for Claude's suspicious flags and rule-based anomalies (unusual amount, new merchant, bill increase, possible duplicate); Low Confidence, Duplicates, Mixed Categories, Transfers and Merchant Merge pages.
- **Forecast**: end-of-month spend projections by category and a 3-month cash flow forecast from recurring items and category averages.
- **AI summaries**: cached Claude narratives, insights and recommendations on most report pages; token usage and cost on the Debug page.
- **Auth**: email/password (JWT) and optional Google sign-in.

Inside the app, the Help page (`/help`) documents each feature in detail.

## Setup

### Environment

```bash
cp .env.example .env                    # backend
cp frontend/.env.example frontend/.env  # frontend (optional)
```

| Variable | Required | Purpose |
|----------|----------|---------|
| `ANTHROPIC_API_KEY` | Yes | Claude API key |
| `SECRET_KEY` | Yes | JWT signing secret: `python -c "import secrets; print(secrets.token_hex(32))"`. Without it, the app falls back to an insecure development default |
| `GOOGLE_CLIENT_ID` | No | Enables Google sign-in |
| `GOOGLE_PLACES_API_KEY` | No | Enables Google Places merchant enrichment |
| `REDIS_URL` | No | Defaults to `redis://localhost:6379` |
| `DATABASE_URL` | No | Defaults to `sqlite+aiosqlite:///./budget.db`; PostgreSQL uses `postgresql+asyncpg://user:pass@host/db` |
| `VITE_GOOGLE_CLIENT_ID` | No | Frontend: same client ID, shows the Google button |
| `VITE_LOGODEV_TOKEN` | No | Frontend: [logo.dev](https://logo.dev) token for merchant logos |

### Docker

```bash
docker compose up --build
```

This starts the API (`http://localhost:8000`), the frontend (`http://localhost`), Redis, the RQ worker, rq-scheduler and rq-dashboard (`http://localhost:9181`). Data lives in the `budget_data` volume.

### Local development

Requirements: Python 3.13, Node 26 (see `.nvmrc`), and Redis (Docker is the easiest way to get it).

```bash
python -m venv venv
./venv/bin/pip install -r requirements.txt -r requirements-dev.txt
cd frontend && npm install && cd ..
./dev.sh
```

`dev.sh` loads `.env` and `frontend/.env`, starts Redis and rq-dashboard in Docker, and opens a tmux session with the API (`:8000`), RQ worker, rq-scheduler and Vite dev server (`http://localhost:5173`, proxying `/api` to the API). Without tmux, run each one yourself with `.env` exported:

```bash
./venv/bin/uvicorn budget.main:app --reload
./venv/bin/rq worker enrichment
./venv/bin/rqscheduler --url redis://localhost:6379
cd frontend && npm run dev
```

The API runs `alembic upgrade head` on startup. If a database predates Alembic, run `./venv/bin/alembic stamp head` once. To add a migration after changing `budget/models.py`, run `./venv/bin/alembic revision --autogenerate -m "describe change"`.

### Create a user

```bash
./venv/bin/python scripts/seed_user.py --email you@example.com --name "Your Name" --password yourpassword
```

For Google sign-in, create an OAuth 2.0 Web Application client in Google Cloud Console, add `http://localhost:5173` (and your production origin) to the authorised JavaScript origins, and set `GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID`. A first Google sign-in links to an existing account with the same email, or creates a new one.

## Tests and checks

```bash
./venv/bin/pytest                 # backend tests
cd frontend && npm test -- --run  # frontend tests (Vitest)
npm run typecheck && npm run lint && npm run format:check
pre-commit run --all-files        # black, isort, mypy, flake8 and the frontend checks
```

`./run-tests.sh` runs all of the above. GitHub Actions (`.github/workflows/ci.yml`) runs the full backend suite on SQLite and on PostgreSQL 16 (after running the migrations), plus the frontend checks and build, on every push and pull request. Dependabot opens weekly update PRs for GitHub Actions, npm and pip.

To run the backend tests against PostgreSQL, set `TEST_DATABASE_URL`. Its tables are dropped and recreated for each test:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://budget:budget@localhost:5432/budget_test ./venv/bin/pytest
```

## Deploying to AWS

`infra/` holds Terraform for ECS Fargate (API), RDS PostgreSQL 16, CloudFront + S3 (frontend, with `/api/*` routed to an ALB) and Secrets Manager. Copy `infra/terraform.tfvars.example` to `infra/terraform.tfvars` (git-ignored; it holds secrets). Then:

1. `terraform init`, then `terraform apply -target=aws_ecr_repository.api`
2. Build and push the API image (`docker build --platform linux/amd64 .`) to the ECR repository (`terraform output -raw ecr_repository_url`)
3. `terraform apply`
4. Build the frontend (`npm ci && npm run build`), sync `frontend/dist/` to the bucket (`terraform output -raw s3_frontend_bucket`), and invalidate the CloudFront distribution (`terraform output -raw cloudfront_distribution_id`)
5. Seed the first user with `aws ecs execute-command ... --command "python scripts/seed_user.py ..."`

For a custom domain, set `domain_name` and `acm_certificate_arn` (the certificate must be in `us-east-1`).

## Changelog

[CHANGELOG.md](CHANGELOG.md) lists notable changes by date and is maintained by hand.

## Roadmap

- [ ] Savings opportunity detection: unused subscriptions, redundant services, category benchmarking
- [ ] Goal tracking and scenario modeling

## License

Licensed under the GNU General Public License v3.0 or later. See [LICENSE](LICENSE).
