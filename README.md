# Budget

A personal finance app that imports bank/credit card CSVs, auto-categorizes transactions using Claude, and surfaces spending insights.

## Stack

- **Backend** — FastAPI, SQLAlchemy (async), SQLite, Anthropic SDK
- **Cache** — Redis 7
- **Frontend** — React, React Router, Tailwind CSS, Vite

## Features

### SimpleFIN Integration
- Connect your bank accounts via [SimpleFIN Bridge](https://beta-bridge.simplefin.org) — paste a one-time Setup Token and the app claims an Access URL automatically
- **Automatic scheduled sync** — syncs run automatically every 12 hours by default (configurable, minimum 6 hours); toggle auto-sync on/off or change the interval from the SimpleFIN page
- **Sync Now** fetches the latest transactions from all connected accounts; subsequent syncs are incremental (cursor-based) so only new transactions are imported
- Fetched transactions go through the same AI enrichment pipeline as CSV imports (merchant, category, recurring detection)
- **Deduplication** — each SimpleFIN transaction has a stable `id`; re-syncing the same date range never creates duplicates
- Sync history table shows date, status, transactions imported, and duplicates skipped
- Linked accounts table maps SimpleFIN account IDs to local accounts

### Importing
- CSV import with automatic column detection — Claude maps your CSV columns to date, description, and amount
- Choose the account name, institution, and account type at import time
- AI-powered merchant enrichment and transaction categorization runs in the background after upload
- Real-time progress bar shows enrichment status (rows processed / total)
- Abort an in-progress enrichment job at any time
- Re-enrich an existing import to re-classify transactions with fresh AI output
- **Delete import** — removes a CSV import and all its transactions; transfer links to deleted transactions are cleared automatically
- Import history with per-import status, row counts, and detected column mapping
- **Smart deduplication** — each transaction is fingerprinted by (account, date, amount, description); re-importing an overlapping CSV skips already-present rows and preserves their enrichment data

### Transactions
- Paginated transaction list with sort and filter (date, amount, merchant, category, account, cardholder, tag, recurring, uncategorized)
- **Confidence indicator** — a small amber `?` badge on low-confidence enrichments (score < 60/100) flags transactions where Claude was uncertain about the merchant or category
- **Suspicious activity detection** — Claude scores each transaction 0–100 for anomaly risk; a ⚠ badge appears on anything ≥ 50 with a one-sentence explanation; filterable in the Advanced panel
- **Pattern-based anomaly detection** — four rule-based alert types detected automatically after each enrichment: unusual amount (charge > 2× median for that merchant), new merchant (first-ever transaction), bill increase (recurring charge ≥ 10% higher than last), and possible duplicate (same account + merchant + amount within 3 days). An amber `!` badge appears on affected transactions.
- **Alerts page** — unified feed (Reports → Alerts) combining Claude's suspicious flags and all pattern-based anomalies; filter by alert type or date range; dismiss individual alerts or suppress an entire merchant
- **Forecast page** — end-of-month spend projections by category (70% current pace + 30% 3-month historical average, with budget over/under highlighted), plus a 3-month rolling cash flow forecast broken down into recurring fixed items and variable category averages
- **Low Confidence Review page** — dedicated report listing all transactions with confidence score < 60, sorted worst-first; select rows and click Re-enrich to get fresh classifications
- **ATM Fee Report** — identifies ATM transactions with embedded surcharges (non-round amounts) and totals the fee portion across month-to-date, year-to-date, and all-time periods
- Filter bar with autocomplete for merchant, category, subcategory, account, cardholder, and tag fields
- Natural-language search — type a plain-English query (e.g. "coffee shops last month") and Claude translates it to filter parameters
- Click any row to view and edit transaction details inline: merchant, category, subcategory, description, notes, cardholder
  - Merchant field with live autocomplete backed by the API
  - Category and subcategory fields with client-side autocomplete from existing categories
  - Clearing a field removes the association from the transaction
  - Find-or-create: new merchant and category names are created automatically on save
- Bulk re-enrich: select multiple rows and send them back to Claude for fresh categorization
- Merchant logos shown next to merchant names (via logo.dev), falling back to an initial-letter avatar
- **Exclude transactions** — mark any transaction as excluded from analytics; excluded rows remain visible in the list (with an "excluded" badge) and can be re-included at any time via the edit modal

### Duplicate Report
- **Duplicate Transactions page** — surfaces groups of transactions that share the same account, date, and amount; each group is shown as a card with all matching rows
- Exclude individual rows directly from the Duplicates page to clean up accidental re-imports without deleting data

### Mixed Categories
- **Mixed Categories page** — finds merchants whose transactions span more than one category (e.g. "Amazon" under both "Shopping" and "Groceries")
- Select transactions by merchant card and bulk-reassign them to a consistent category/subcategory in one action; resolved merchants disappear from the list automatically

### Overview
- Stat cards: total transactions, income, expenses, net change, and savings rate
- **Date filter bar** — scope every stat, chart, and table to a time window:
  - One-click presets: All time, Month to date, Year to date — defaults to Month to date on first visit
  - Custom range: From / To month dropdowns (populated from your transaction history)
  - Filter state is stored in the URL so the browser back button restores it
- **Sankey diagram** — visualizes money flow from income sources through expense categories to savings; click any node to jump to its transactions
- **Spending donut** — proportional breakdown of spending by category; click any slice to jump to its transactions
- **Income by category table** — lists each income category with its total; click to view transactions
- **Expenses by category table** — lists each expense category with its total; click to view transactions
- **Budget alerts** — shown when viewing Month to date; highlights any budgets that are approaching or over their limit, with a direct link to the relevant transactions
- **AI summary** — narrative, key insights, and recommendations generated by Claude for the selected time window; cached and regenerable on demand

### Budgets
- Set monthly spending limits scoped to a full category or a specific subcategory
- Progress bar and percentage on each budget card; severity badge (on track / approaching / over)
- Forecast: projects end-of-month spend at the current daily rate
- Need/Want badge on each card (set on the Categories page)
- Historical bar chart per budget showing the past 6 months of spending vs. the limit
- **Budget Wizard** — AI-assisted batch setup:
  - *Custom mode*: suggests budgets based on your own historical spending over a configurable look-back period
  - *50/30/20 mode*: allocates income using the 50/30/20 rule, driven by the Need/Want classification on each category
  - Review and edit every suggestion before batch-creating them
- **AI summary** — narrative, key insights, and recommendations generated by Claude for the selected month's budget performance; cached and regenerable on demand

### Categories & Classification
- Spending breakdown by category and subcategory with donut charts and sortable tables
- Filter by date range, category, and subcategory
- **Need/Want classification** — tag each category or subcategory as a Need (essential) or Want (discretionary); used by the Budget Wizard's 50/30/20 mode
- Click any category or subcategory to jump to its transactions
- **AI summary** — narrative, key insights, and recommendations generated by Claude for the selected date range; cached and regenerable on demand

### Monthly Reports
- Pick any month from the sidebar; the report updates instantly
- Stat cards: income, expenses, net, and savings rate; with month-over-month percentage changes
- **Sunburst chart** — hierarchical spending visualization with categories on the inner ring and subcategories on the outer; click a segment to zoom in
- Nested category/subcategory table with totals and MoM changes; each row links to the Transactions page pre-filtered to that category and month
- **AI summary** — narrative, key insights, and recommendations generated by Claude; cached per month and regenerable on demand

### Yearly Reports
- Pick any year from the sidebar; the report updates instantly
- Stat cards: income, expenses, net, and savings rate; with year-over-year percentage changes
- **Sunburst chart** — same hierarchical visualization as monthly, scoped to the full year; click a segment to drill through to transactions
- Nested category/subcategory table with totals and YoY changes; each row links to the Transactions page pre-filtered to that category and year
- **AI summary** — narrative, key insights, and recommendations generated by Claude; cached per year and regenerable on demand

### Recurring Charges
- Automatically detected by Claude during enrichment
- **Date filter** — narrow the list to a custom date range with From/To date pickers; filter state is stored in the URL
- Summary cards: monthly cost, quarterly cost, annual cost, and subscription count
- Category breakdown table showing aggregated recurring spend by category and subcategory
- Detail table: merchant (with logo), category, typical amount, frequency (weekly / monthly / quarterly / annual), monthly equivalent cost, occurrence count, last charge date, and estimated next charge date
- Overdue detection — estimated next charge dates that have passed are highlighted in red
- Click a merchant name to view all its transactions
- **AI summary** — narrative, key insights, and recommendations generated by Claude for the selected date range; cached and regenerable on demand

### Category Trends
- Month-over-month line chart of spending per category
- Configure the date range with From/To month pickers; filter state is saved in the URL
- One line per category with hover tooltips showing exact monthly amounts
- **AI summary** — narrative, key insights, and recommendations generated by Claude for the selected date range; cached and regenerable on demand

### Accounts
- Lists every bank account that has been imported with institution, type, transaction count, and total amount
- Filter by name, institution, or type; sort by any column
- Click an account name to open Transactions filtered to that account

### Merchants & Deduplication
- Merchant list with logo, name, location, transaction count, and total spend
- Merchants are unique by **name + location** — "CVS Cherry Hill" and "CVS Voorhees" are tracked separately; location is extracted automatically by Claude during enrichment
- Edit a merchant's name, location, and website from the detail modal
- **Merge duplicates** — Claude scans all merchants and groups likely duplicates (e.g. "Starbucks" and "STARBUCKS #0423"); review each group, set a canonical name, and merge in one click
- **Google Places enrichment** — automatically looks up each new merchant in the Google Places API to fill in canonical address, phone number, and place type; a 📍 badge marks enriched merchants. Requires `GOOGLE_PLACES_API_KEY` in `.env`. Use the **Enrich** button in the merchant detail modal to trigger a fresh lookup for any merchant.

### Tags
- Flexible labels attached to transactions — assigned automatically by Claude during enrichment or added manually via the edit modal
- Tags page lists every tag with its transaction count and total spend
- Filter by name; sort by tag name, transaction count, or total amount
- Click a tag name to jump to the Transactions page pre-filtered to that tag

### Card Holders
- Tracks individual cardholders on shared accounts by card number (last 4 digits)
- Assign a friendly name to each card number
- Filter by name or card number; click to view that cardholder's transactions

### API Usage Debug
- **Enrichment section** — per-import token counts and estimated cost; expand any import to see individual batch details (rows, tokens, status, duration)
- **AI Summaries section** — cached summaries grouped by period type (monthly, yearly, overview, trends, categories, budget, recurring) with total and average token counts and estimated cost per call; uses claude-haiku-4-5 pricing ($0.80/MTok input, $4.00/MTok output)

## Setup

### Environment variables

Copy `.env.example` to `.env` and fill in:

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Claude API key from [console.anthropic.com](https://console.anthropic.com) |
| `SECRET_KEY` | Yes | Secret for JWT signing — generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `GOOGLE_CLIENT_ID` | No | Enables Google OAuth sign-in (see below) |
| `GOOGLE_PLACES_API_KEY` | No | Enables Google Places merchant enrichment (address, phone, place type) |
| `REDIS_URL` | No | Redis connection URL — defaults to `redis://localhost:6379`; set automatically by docker-compose |

For the frontend, copy `frontend/.env.example` to `frontend/.env` (or set at build time):

| Variable | Required | Description |
|----------|----------|-------------|
| `VITE_GOOGLE_CLIENT_ID` | No | Same client ID as above — enables the Google button on the login page |
| `VITE_LOGODEV_TOKEN` | No | [logo.dev](https://logo.dev) token — enables merchant brand logos |

### Docker (recommended)

```bash
cp .env.example .env   # fill in API keys
docker compose up --build
```

The app runs at `http://localhost` (frontend) and `http://localhost:8000` (API). The database is stored in a named volume (`budget_data`) so it persists across restarts. Redis and the enrichment worker start automatically as part of the same compose stack.

### Local development

#### Backend

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in API keys
uvicorn budget.main:app --reload
```

The API automatically runs `alembic upgrade head` on startup, so the database schema is always up to date. For an existing database that predates Alembic, stamp it once before starting the app:

```bash
alembic stamp head
```

To generate a new migration after changing `budget/models.py`:

```bash
alembic revision --autogenerate -m "describe change"
```

#### Worker (required for CSV enrichment)

In a separate terminal (or use `./dev.sh` which starts it automatically in tmux):

```bash
source venv/bin/activate
rq worker enrichment
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173` (proxied to the API at port 8000).

Other frontend scripts:

```bash
npm run typecheck     # TypeScript type check
npm run lint          # ESLint
npm run format        # Prettier auto-format
```

### Creating users

The app requires authentication. Create users with the seed script:

```bash
python scripts/seed_user.py --email you@example.com --name "Your Name" --password yourpassword
```

### Google OAuth (optional)

1. Create an **OAuth 2.0 Web Application** credential at [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
2. Add `http://localhost:5173` (and your production domain) to **Authorised JavaScript origins**
3. Set `GOOGLE_CLIENT_ID` in `.env` and `VITE_GOOGLE_CLIENT_ID` in `frontend/.env`

A Google sign-in button will appear on the login page. First sign-in creates a new account; subsequent sign-ins reuse it. Existing email/password accounts are automatically linked on first Google sign-in.

### Deploy to AWS (ECS Fargate + CloudFront + RDS)

The `infra/` directory contains a Terraform module that provisions:
- **ECS Fargate** — backend API in private subnets
- **RDS PostgreSQL 16** — managed database (replaces SQLite)
- **CloudFront + S3** — frontend SPA served from S3; `/api/*` routed to the API via ALB
- **Secrets Manager** — stores API keys and the database URL

#### Prerequisites
- AWS CLI configured with sufficient IAM permissions
- Terraform ≥ 1.6
- Docker (with `buildx` for `linux/amd64` cross-builds on Apple Silicon)

#### First-time deploy

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your secrets and region

# 1. Create ECR first so you can push an image before ECS tries to pull it
terraform init
terraform apply -target=aws_ecr_repository.api

# 2. Build and push the API image
ECR_URL=$(terraform output -raw ecr_repository_url)
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin $ECR_URL
docker build --platform linux/amd64 -t ${ECR_URL}:latest .
docker push ${ECR_URL}:latest

# 3. Apply all remaining infrastructure (~15 min)
terraform apply

# 4. Build and deploy the frontend
cd ../frontend && npm ci && npm run build
S3=$(cd ../infra && terraform output -raw s3_frontend_bucket)
CF=$(cd ../infra && terraform output -raw cloudfront_distribution_id)
aws s3 sync dist/ s3://${S3}/ --delete \
  --cache-control "public,max-age=31536000,immutable" --exclude "index.html"
aws s3 cp dist/index.html s3://${S3}/index.html \
  --cache-control "no-cache,no-store,must-revalidate"
aws cloudfront create-invalidation --distribution-id ${CF} --paths "/*"

# 5. Seed the first user via ECS Exec
CLUSTER=$(cd ../infra && terraform output -raw ecs_cluster_name)
TASK=$(aws ecs list-tasks --cluster $CLUSTER --service-name api --query 'taskArns[0]' --output text)
aws ecs execute-command --cluster $CLUSTER --task $TASK --container api --interactive \
  --command "python scripts/seed_user.py --email you@example.com --name 'Your Name' --password yourpass"
```

The app will be available at the URL printed by `terraform output cloudfront_url`.

#### Subsequent deploys

```bash
# Backend
docker build --platform linux/amd64 -t ${ECR_URL}:latest . && docker push ${ECR_URL}:latest
aws ecs update-service --cluster $CLUSTER --service api --force-new-deployment

# Frontend
npm run build && aws s3 sync dist/ s3://${S3}/ --delete \
  --cache-control "public,max-age=31536000,immutable" --exclude "index.html"
aws s3 cp dist/index.html s3://${S3}/index.html --cache-control "no-cache,no-store,must-revalidate"
aws cloudfront create-invalidation --distribution-id ${CF} --paths "/*"
```

#### Custom domain

Set `domain_name` and `acm_certificate_arn` in `terraform.tfvars`. The ACM certificate must be in `us-east-1` (CloudFront requirement) and cover your domain. Add the CloudFront domain as a CNAME in your DNS provider.

## TODO

### AI-powered analysis

- [x] **Anomaly & alert detection** — flag unusual charges for a known merchant, first-time merchant appearances, duplicate transactions, and bill amount changes (e.g. subscription price increase)
- [x] **Forecasting** — project end-of-month spend by category at current pace; cash flow forecast based on known recurring income and expenses
- [ ] **Savings opportunity detection** — identify unused subscriptions (no related transactions in 60+ days), redundant same-category services, and category-level benchmarking
- [ ] **Goal tracking** — "at this savings rate you'll reach $10k in 4 months"; scenario modeling ("if you cut dining by 30% you save $180/month")
