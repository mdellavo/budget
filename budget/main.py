import asyncio
import base64
import csv
import io
import logging
import os
import pathlib
from calendar import isleap, monthrange
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import median as _median
from typing import Any, Literal

import redis as _redis  # type: ignore[import-untyped]
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from pydantic import BaseModel
from rq import Queue as _Queue
from rq_scheduler import Scheduler as _Scheduler  # type: ignore[import-untyped]
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command as _alembic_command  # type: ignore[attr-defined]
from alembic.config import Config as _AlembicConfig

from . import models  # noqa: F401 — ensures models are registered with Base
from .ai import (
    detector,
    enricher,
    merchant_duplicate_finder,
    query_parser,
    report_summarizer,
)
from .auth import create_access_token, get_current_user, verify_password
from .database import AsyncSessionLocal, get_db
from .dialect import upsert_insert
from .jobs import (
    _clean_sfin_string,
    enrich_merchant_places_job,
    run_enrichment_job,
    run_reenrichment_for_all_simplefin_job,
    run_reenrichment_for_sync_job,
    run_reenrichment_job,
    run_scheduled_simplefin_sync_job,
    run_simplefin_sync_job,
)
from .models import (
    Category,
    Merchant,
    SimplefinConnection,
    Subcategory,
    Tag,
    Transaction,
    User,
    transaction_tags,
)
from .query import (
    AccountQueries,
    AiSummaryCacheQueries,
    AlertQueries,
    AnalyticsQueries,
    AtmReportQueries,
    BudgetQueries,
    CardHolderQueries,
    CategoryQueries,
    CsvImportQueries,
    ForecastQueries,
    MerchantQueries,
    SimplefinQueries,
    TransactionQueries,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
logger = logging.getLogger(__name__)

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")

_redis_conn = _redis.Redis.from_url(
    os.environ.get("REDIS_URL", "redis://localhost:6379")
)
_enrichment_queue = _Queue("enrichment", connection=_redis_conn)
_scheduler = _Scheduler(queue=_enrichment_queue, connection=_redis_conn)


def _schedule_simplefin_sync(
    connection_id: int, user_id: int | None, interval_hours: int
) -> str:
    from datetime import timezone

    job = _scheduler.schedule(
        scheduled_time=datetime.now(timezone.utc) + timedelta(hours=interval_hours),
        func=run_scheduled_simplefin_sync_job,
        args=[connection_id, user_id],
        interval=interval_hours * 3600,
        repeat=None,  # infinite
        timeout=1800,
    )
    return job.id


def _cancel_all_simplefin_schedules(tracked_job_id: str | None = None) -> None:
    """Cancel every scheduled run_scheduled_simplefin_sync_job entry.

    Explicitly cancels `tracked_job_id` (the one stored in the DB), then sweeps
    the Redis sorted set for any auto-rescheduled ghosts that accumulated across
    restarts or connection updates.  Each sweep entry is also removed from the
    sorted set directly so the cancellation is authoritative even when the
    scheduler object is mocked in tests.
    """
    # Cancel the DB-tracked job first
    if tracked_job_id:
        try:
            _scheduler.cancel(tracked_job_id)
        except Exception:
            logger.warning(
                "Could not cancel scheduled job %s (may already be gone)",
                tracked_job_id,
            )

    # Sweep Redis for any additional ghost auto-rescheduled entries
    try:
        all_ids = _redis_conn.zrange("rq:scheduler:scheduled_jobs", 0, -1)  # type: ignore[union-attr]
        for raw_id in all_ids:  # type: ignore[union-attr]
            jid = raw_id.decode()
            if jid == tracked_job_id:
                continue  # already handled above
            data = _redis_conn.hgetall(f"rq:job:{jid}")  # type: ignore[union-attr]
            desc = (data.get(b"description") or b"").decode()  # type: ignore[union-attr]
            if "run_scheduled_simplefin_sync_job" in desc:
                try:
                    _scheduler.cancel(jid)
                except Exception:
                    pass
                # Always zrem so the entry is gone even when scheduler is mocked
                _redis_conn.zrem("rq:scheduler:scheduled_jobs", jid)  # type: ignore[union-attr]
    except Exception:
        logger.warning("Could not sweep scheduled SimpleFIN jobs", exc_info=True)


def _get_next_run_at(job_id: str | None) -> str | None:
    if not job_id:
        return None
    try:
        from datetime import timezone

        score = _redis_conn.zscore("rq:scheduler:scheduled_jobs", job_id)  # type: ignore[union-attr]
        if score is None:
            return None
        return datetime.fromtimestamp(float(score), tz=timezone.utc).isoformat()  # type: ignore[arg-type]
    except Exception:
        logger.warning("Could not fetch next_run_at for job %s", job_id)
        return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    alembic_cfg = _AlembicConfig(str(_PROJECT_ROOT / "alembic.ini"))
    _alembic_command.upgrade(alembic_cfg, "head")

    # Ensure exactly one scheduled job per active SimpleFIN connection.
    # Sweep all ghosts first, then re-register one fresh job per connection.
    # This is idempotent: safe to run on every startup or restart.
    _cancel_all_simplefin_schedules()
    async with AsyncSessionLocal() as _db:
        _conns = (
            (
                await _db.execute(
                    select(SimplefinConnection).where(
                        SimplefinConnection.auto_sync_enabled == True  # noqa: E712
                    )
                )
            )
            .scalars()
            .all()
        )
        for _conn in _conns:
            _job_id = _schedule_simplefin_sync(
                _conn.id, _conn.user_id, _conn.sync_interval_hours
            )
            _conn.scheduled_job_id = _job_id
        await _db.commit()

    yield


def _build_category_breakdown(rows: list, prev_rows: list | None = None) -> list[dict]:
    """Build a category→subcategory tree from flat (category, subcategory, total) rows."""
    cat_totals: dict[str, Decimal] = defaultdict(Decimal)
    sub_totals: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    for r in rows:
        cat_totals[r.category] += r.total
        sub_totals[r.category][r.subcategory] += r.total

    prev_cat: dict[str, Decimal] = defaultdict(Decimal)
    prev_sub: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for r in prev_rows or []:
        prev_cat[r.category] += r.total
        prev_sub[r.category][r.subcategory] += r.total

    result = []
    for cat in sorted(cat_totals, key=lambda c: cat_totals[c]):
        subs = sorted(
            [
                {
                    "subcategory": sub,
                    "total": str(total),
                    "pct_change": _expenses_pct_change(total, prev_sub[cat][sub]),
                }
                for sub, total in sub_totals[cat].items()
            ],
            key=lambda x: Decimal(str(x["total"])),
        )
        result.append(
            {
                "category": cat,
                "total": str(cat_totals[cat]),
                "pct_change": _expenses_pct_change(cat_totals[cat], prev_cat[cat]),
                "subcategories": subs,
            }
        )
    return result


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class GoogleAuthRequest(BaseModel):
    credential: str


class BudgetCreate(BaseModel):
    category_id: int | None = None
    subcategory_id: int | None = None
    amount_limit: Decimal


class BudgetUpdate(BaseModel):
    amount_limit: Decimal


class BudgetBatchItem(BaseModel):
    category_id: int | None = None
    subcategory_id: int | None = None
    amount_limit: Decimal


class BudgetBatch(BaseModel):
    items: list[BudgetBatchItem]


def _prev_month(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    if mon == 1:
        return f"{year - 1}-12"
    return f"{year}-{(mon - 1):02d}"


async def _in_order(*aws: Any) -> list[Any]:
    """Await one after another. An AsyncSession can't run queries concurrently,
    so asyncio.gather() over queries on the same session is unsafe."""
    return [await aw for aw in aws]


def _month_date_range(month: str) -> tuple[str, str]:
    """'2026-02' → ('2026-02-01', '2026-02-28')"""
    year, m = map(int, month.split("-"))
    last = monthrange(year, m)[1]
    return f"{month}-01", f"{month}-{last:02d}"


def _pct_change(new: Decimal, old: Decimal) -> float | None:
    """Return (new-old)/|old|*100, or None when old is zero."""
    if old == 0:
        return None
    return round(float((new - old) / abs(old) * 100), 1)


def _expenses_pct_change(new_exp: Decimal, old_exp: Decimal) -> float | None:
    """Compare absolute spending. Positive = spent more (worse)."""
    if old_exp == 0:
        return None
    return round(float((abs(new_exp) - abs(old_exp)) / abs(old_exp) * 100), 1)


def _format_month_label(month: str) -> str:
    """'2026-02' → 'February 2026'"""
    return datetime.strptime(month, "%Y-%m").strftime("%B %Y")


def _build_period_report(
    period_key: str,
    period_value: str,
    stats: dict,
    prev_stats: dict,
    rows: list,
    prev_rows: list,
) -> dict:
    income = stats["income"]
    expenses = stats["expenses"]
    net = income + expenses
    prev_income = prev_stats["income"]
    prev_expenses = prev_stats["expenses"]
    prev_net = prev_income + prev_expenses
    savings_rate = float(net / income * 100) if income > 0 else None
    return {
        period_key: period_value,
        "summary": {
            "transaction_count": stats["transaction_count"],
            "income": str(income),
            "expenses": str(expenses),
            "net": str(net),
            "savings_rate": savings_rate,
            "income_pct_change": _pct_change(income, prev_income),
            "expenses_pct_change": _expenses_pct_change(expenses, prev_expenses),
            "net_pct_change": _pct_change(net, prev_net),
        },
        "category_breakdown": _build_category_breakdown(rows, prev_rows),
    }


def _build_monthly_report(
    month: str, stats: dict, prev_stats: dict, rows: list, prev_rows: list
) -> dict:
    return _build_period_report("month", month, stats, prev_stats, rows, prev_rows)


def _build_yearly_report(
    year: str, stats: dict, prev_stats: dict, rows: list, prev_rows: list
) -> dict:
    return _build_period_report("year", year, stats, prev_stats, rows, prev_rows)


def _compute_forecast(spent: Decimal, month: str) -> Decimal | None:
    today = date.today()
    current = today.strftime("%Y-%m")
    if month > current:
        return None  # future month
    if month < current:
        return spent  # past month: forecast = actual
    year, mon = int(month[:4]), int(month[5:7])
    days_in = monthrange(year, mon)[1]
    return spent * Decimal(days_in) / Decimal(max(today.day, 1))


def _budget_row_to_dict(row, spent: Decimal, forecast: Decimal | None) -> dict:
    limit = Decimal(row.amount_limit)
    pct = int(spent / limit * 100) if limit > 0 else 0
    forecast_pct: int | None = None
    if forecast is not None:
        forecast_pct = int(forecast / limit * 100) if limit > 0 else 0

    if pct >= 100 or (forecast_pct is not None and forecast_pct >= 100):
        severity = "over"
    elif pct >= 90 or (forecast_pct is not None and forecast_pct >= 90):
        severity = "approaching"
    else:
        severity = None

    if row.category_id is not None:
        name = row.category_name or f"Category {row.category_id}"
        scope = "category"
    else:
        name = row.subcategory_name or f"Subcategory {row.subcategory_id}"
        scope = "subcategory"

    return {
        "id": row.id,
        "name": name,
        "scope": scope,
        "category_id": row.category_id,
        "subcategory_id": row.subcategory_id,
        "amount_limit": str(limit),
        "spent": str(spent),
        "forecast": str(forecast) if forecast is not None else None,
        "pct": pct,
        "forecast_pct": forecast_pct,
        "severity": severity,
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/auth/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "name": user.name},
    }


@app.post("/auth/google")
async def google_login(
    body: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Google login not configured")
    try:
        id_info = await asyncio.to_thread(
            google_id_token.verify_oauth2_token,
            body.credential,
            google_requests.Request(),
            GOOGLE_CLIENT_ID,
        )
    except Exception:
        logger.exception("Google token validation failed")
        raise HTTPException(status_code=401, detail="Invalid Google token")

    google_id = id_info["sub"]
    email: str = id_info.get("email", "")
    name: str = id_info.get("name") or email.split("@")[0]

    # Look up by google_id first, then fall back to email
    result = await db.execute(select(User).where(User.google_id == google_id))
    user = result.scalar_one_or_none()
    if user is None:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

    if user is None:
        user = User(
            email=email,
            name=name,
            password_hash="!google-oauth",
            google_id=google_id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    elif user.google_id is None:
        # Link Google ID to an existing password-based account
        user.google_id = google_id
        await db.commit()

    token = create_access_token(user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "name": user.name},
    }


FREQUENCY_RANGES = [
    ("weekly", 5, 10),
    ("biweekly", 11, 18),
    ("monthly", 22, 45),
    ("quarterly", 60, 120),
    ("annual", 300, 400),
]
MONTHLY_FACTORS: dict[str, Decimal] = {
    "weekly": Decimal(52) / Decimal(12),
    "biweekly": Decimal(26) / Decimal(12),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / Decimal(3),
    "annual": Decimal(1) / Decimal(12),
}


def _classify_gap(median_days: float) -> str | None:
    for name, lo, hi in FREQUENCY_RANGES:
        if lo <= median_days <= hi:
            return name
    return None


@app.get("/recurring")
async def get_recurring(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await AnalyticsQueries(
        db, user_id=current_user.id
    ).get_recurring_transactions(date_from=date_from, date_to=date_to)

    groups: dict[object, list] = defaultdict(list)
    for r in rows:
        key = (
            r.merchant_id
            if r.merchant_id is not None
            else f"desc:{r.description.strip().lower()}"
        )
        groups[key].append(r)

    results = []
    for txns in groups.values():
        if len(txns) < 2:
            continue
        dates = sorted(t.date for t in txns)
        gaps = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
        median_gap = _median(gaps)
        frequency = _classify_gap(median_gap)
        if frequency is None:
            continue

        amounts = [abs(t.amount) for t in txns]
        median_amount = _median(amounts)
        monthly_cost = median_amount * MONTHLY_FACTORS[frequency]
        next_estimated = dates[-1] + timedelta(days=round(median_gap))

        rep = txns[0]
        results.append(
            {
                "merchant": rep.merchant_name or rep.description,
                "merchant_id": rep.merchant_id,
                "website": rep.merchant_website,
                "category": rep.category_name,
                "subcategory": rep.subcategory_name,
                "amount": str(median_amount.quantize(Decimal("0.01"))),
                "frequency": frequency,
                "occurrences": len(txns),
                "last_charge": dates[-1].isoformat(),
                "next_estimated": next_estimated.isoformat(),
                "monthly_cost": str(monthly_cost.quantize(Decimal("0.01"))),
            }
        )

    results.sort(key=lambda x: Decimal(x["monthly_cost"]), reverse=True)
    return {"items": results}


@app.get("/forecast")
async def get_forecast(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fq = ForecastQueries(db, user_id=current_user.id)
    current_month = await fq.get_current_month_projection()
    cash_flow = await fq.get_cash_flow_forecast()
    return {"current_month": current_month, "cash_flow": cash_flow}


@app.get("/forecast/summary")
async def get_forecast_summary(
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()
    period_key = today.strftime("%Y-%m")

    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("forecast", period_key)
        if cached is not None:
            return cached

    fq = ForecastQueries(db, user_id=current_user.id)
    current_month, cash_flow = await _in_order(
        fq.get_current_month_projection(),
        fq.get_cash_flow_forecast(),
    )

    report = {
        "current_month": current_month,
        "cash_flow": cash_flow,
    }

    date_from, date_to = _month_date_range(period_key)

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            f"Forecast — {_format_month_label(period_key)}",
            report,
            date_from,
            date_to,
            "This summary is for the Spending Forecast. The user is looking at"
            " projected end-of-month spending by category versus budget, and a"
            " 3-month cash flow outlook. Flag any categories likely to exceed"
            " budget and months with a projected negative net position.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    await cache.set("forecast", period_key, result, in_tok, out_tok)
    await db.commit()
    return result


@app.get("/recurring/summary")
async def get_recurring_summary(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    period_key = f"{date_from or 'all'}:{date_to or 'all'}"
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("recurring", period_key)
        if cached is not None:
            return cached

    rows = await AnalyticsQueries(
        db, user_id=current_user.id
    ).get_recurring_transactions(date_from=date_from, date_to=date_to)

    groups: dict[object, list] = defaultdict(list)
    for r in rows:
        key = (
            r.merchant_id
            if r.merchant_id is not None
            else f"desc:{r.description.strip().lower()}"
        )
        groups[key].append(r)

    items = []
    for txns in groups.values():
        if len(txns) < 2:
            continue
        dates = sorted(t.date for t in txns)
        gaps = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
        median_gap = _median(gaps)
        frequency = _classify_gap(median_gap)
        if frequency is None:
            continue
        amounts = [abs(t.amount) for t in txns]
        median_amount = _median(amounts)
        monthly_cost = median_amount * MONTHLY_FACTORS[frequency]
        rep = txns[0]
        if rep.category_name != "Income":
            items.append(
                {
                    "merchant": rep.merchant_name or rep.description,
                    "category": rep.category_name,
                    "amount": str(median_amount.quantize(Decimal("0.01"))),
                    "frequency": frequency,
                    "monthly_cost": float(monthly_cost.quantize(Decimal("0.01"))),
                }
            )

    items.sort(key=lambda x: x["monthly_cost"], reverse=True)
    total_monthly = sum(x["monthly_cost"] for x in items)

    cat_totals: dict[str, float] = {}
    for item in items:
        cat = item["category"] or "Uncategorized"
        cat_totals[cat] = cat_totals.get(cat, 0.0) + item["monthly_cost"]

    report = {
        "total_monthly_cost": round(total_monthly, 2),
        "total_annual_cost": round(total_monthly * 12, 2),
        "subscription_count": len(items),
        "top_subscriptions": [
            {
                "merchant": x["merchant"],
                "monthly_cost": x["monthly_cost"],
                "frequency": x["frequency"],
            }
            for x in items[:10]
        ],
        "by_category": [
            {"category": cat, "monthly_cost": round(amt, 2)}
            for cat, amt in sorted(cat_totals.items(), key=lambda t: t[1], reverse=True)
        ],
    }

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            "Recurring Charges",
            report,
            str(date_from) if date_from else None,
            str(date_to) if date_to else None,
            "This summary is for the Recurring Charges report. The user is reviewing"
            " subscriptions and regular payments to spot unnecessary charges, price"
            " increases, or services they no longer use.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    await cache.set("recurring", period_key, result, in_tok, out_tok)
    await db.commit()
    return result


@app.get("/monthly")
async def list_months(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    months = await AnalyticsQueries(db, user_id=current_user.id).list_months()
    return {"months": months}


@app.get("/monthly/{month}")
async def get_monthly_report(
    month: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AnalyticsQueries(db, user_id=current_user.id)
    stats, prev_stats, rows, prev_rows = await _in_order(
        aq.get_month_stats(month),
        aq.get_month_stats(_prev_month(month)),
        aq.get_category_breakdown(month),
        aq.get_category_breakdown(_prev_month(month)),
    )
    return _build_monthly_report(month, stats, prev_stats, rows, prev_rows)


@app.get("/monthly/{month}/summary")
async def get_monthly_summary(
    month: str,
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("monthly", month)
        if cached is not None:
            return cached

    aq = AnalyticsQueries(db, user_id=current_user.id)
    date_from, date_to = _month_date_range(month)

    stats, prev_stats, rows, prev_rows = await _in_order(
        aq.get_month_stats(month),
        aq.get_month_stats(_prev_month(month)),
        aq.get_category_breakdown(month),
        aq.get_category_breakdown(_prev_month(month)),
    )
    expense_merchants, income_sources, budgets = await _in_order(
        aq.get_expenses_by_merchant(date_from, date_to),
        aq.get_income_by_merchant(date_from, date_to),
        BudgetQueries(db, user_id=current_user.id).list_with_spending(month),
    )

    report = _build_monthly_report(month, stats, prev_stats, rows, prev_rows)

    report["top_expense_merchants"] = [
        {"merchant": r.name, "amount": str(r.total)} for r in expense_merchants[:8]
    ]
    report["income_sources"] = [
        {"source": r.name, "amount": str(r.total)} for r in income_sources[:5]
    ]
    if budgets:
        report["budget_performance"] = [
            {
                "name": b.subcategory_name or b.category_name,
                "limit": str(b.amount_limit),
                "spent": str(b.spent),
                "pct_used": (
                    round(float(abs(b.spent) / b.amount_limit * 100), 1)
                    if b.amount_limit
                    else None
                ),
            }
            for b in budgets
        ]

    today = date.today()
    year_i, mon_i = map(int, month.split("-"))
    days_in_month = monthrange(year_i, mon_i)[1]
    month_end = date(year_i, mon_i, days_in_month)
    is_complete = today > month_end
    days_elapsed = min((today - date(year_i, mon_i, 1)).days + 1, days_in_month)
    report["period_meta"] = {
        "is_complete": is_complete,
        "days_elapsed": days_elapsed,
        "days_in_month": days_in_month,
    }

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            _format_month_label(month),
            report,
            date_from,
            date_to,
            "This summary is for the Monthly Spending Report. The user is reviewing"
            " where their money went this month, how categories compare to their"
            " budget, and what changed versus last month.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    if is_complete:
        await cache.set("monthly", month, result, in_tok, out_tok)
        await db.commit()
    return result


@app.get("/yearly")
async def list_years(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    years = await AnalyticsQueries(db, user_id=current_user.id).list_years()
    return {"years": years}


@app.get("/yearly/{year}")
async def get_yearly_report(
    year: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AnalyticsQueries(db, user_id=current_user.id)
    stats, prev_stats, rows, prev_rows = await _in_order(
        aq.get_year_stats(year),
        aq.get_year_stats(str(int(year) - 1)),
        aq.get_year_category_breakdown(year),
        aq.get_year_category_breakdown(str(int(year) - 1)),
    )
    return _build_yearly_report(year, stats, prev_stats, rows, prev_rows)


@app.get("/yearly/{year}/summary")
async def get_yearly_summary(
    year: str,
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("yearly", year)
        if cached is not None:
            return cached

    aq = AnalyticsQueries(db, user_id=current_user.id)
    date_from, date_to = f"{year}-01-01", f"{year}-12-31"
    month_keys = [f"{year}-{m:02d}" for m in range(1, 13)]

    stats, prev_stats, rows, prev_rows = await _in_order(
        aq.get_year_stats(year),
        aq.get_year_stats(str(int(year) - 1)),
        aq.get_year_category_breakdown(year),
        aq.get_year_category_breakdown(str(int(year) - 1)),
    )
    expense_merchants, income_sources = await _in_order(
        aq.get_expenses_by_merchant(date_from, date_to),
        aq.get_income_by_merchant(date_from, date_to),
    )
    monthly_stats = list(await _in_order(*[aq.get_month_stats(m) for m in month_keys]))

    report = _build_yearly_report(year, stats, prev_stats, rows, prev_rows)

    report["top_expense_merchants"] = [
        {"merchant": r.name, "amount": str(r.total)} for r in expense_merchants[:8]
    ]
    report["income_sources"] = [
        {"source": r.name, "amount": str(r.total)} for r in income_sources[:5]
    ]
    report["monthly_trend"] = [
        {
            "month": month_keys[i],
            "income": str(ms["income"]),
            "expenses": str(ms["expenses"]),
            "net": str(ms["income"] + ms["expenses"]),
        }
        for i, ms in enumerate(monthly_stats)
        if ms["transaction_count"] > 0
    ]

    today = date.today()
    year_i = int(year)
    is_complete = today > date(year_i, 12, 31)
    days_in_year = 366 if isleap(year_i) else 365
    days_elapsed = min((today - date(year_i, 1, 1)).days + 1, days_in_year)
    report["period_meta"] = {
        "is_complete": is_complete,
        "days_elapsed": days_elapsed,
        "days_in_year": days_in_year,
    }

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            year,
            report,
            f"{year}-01-01",
            f"{year}-12-31",
            "This summary is for the Yearly Financial Summary. The user is looking at"
            " annual spending patterns, year-over-year trends across categories, and"
            " overall financial progress for the year.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    if is_complete:
        await cache.set("yearly", year, result, in_tok, out_tok)
        await db.commit()
    return result


def _overview_period_key(date_from: str | None, date_to: str | None) -> str:
    if date_from and date_to:
        return f"{date_from}:{date_to}"
    if date_from:
        return f"from:{date_from}"
    if date_to:
        return f"to:{date_to}"
    return "all"


@app.get("/overview/summary")
async def get_overview_summary(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    period_key = _overview_period_key(date_from, date_to)
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)

    if not force:
        cached = await cache.get("overview", period_key)
        if cached is not None:
            return cached

    aq = AnalyticsQueries(db, user_id=current_user.id)
    summary = await aq.get_overview_summary(date_from, date_to)
    income_rows, expense_rows, income_cat_rows = await _in_order(
        aq.get_income_by_merchant(date_from, date_to),
        aq.get_expenses_by_category(date_from, date_to),
        aq.get_income_by_category(date_from, date_to),
    )

    income = summary["income"]
    expenses = summary["expenses"]
    net = summary["net"]
    savings_rate = float(net / income * 100) if income > 0 else None

    report = {
        "transaction_count": summary["transaction_count"],
        "income": str(income),
        "expenses": str(abs(expenses)),
        "net": str(net),
        "savings_rate": round(savings_rate, 1) if savings_rate is not None else None,
        "top_expense_categories": [
            {"category": r.name, "amount": str(r.total)} for r in expense_rows[:10]
        ],
        "top_income_sources": [
            {"source": r.name, "amount": str(r.total)} for r in income_rows[:8]
        ],
        "income_by_category": [
            {"category": r.name, "amount": str(r.total)} for r in income_cat_rows[:8]
        ],
    }

    if date_from and date_to:
        period_label = f"{date_from} to {date_to}"
    elif date_from:
        period_label = f"from {date_from} onward"
    elif date_to:
        period_label = f"through {date_to}"
    else:
        period_label = "All Time"

    today = date.today()
    try:
        end_date = date.fromisoformat(date_to) if date_to else None
    except ValueError:
        end_date = None
    overview_is_complete = end_date is None or end_date < today
    if not overview_is_complete:
        report["period_meta"] = {"is_complete": False, "date_to": date_to}

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            period_label,
            report,
            date_from,
            date_to,
            "This summary is for the Overview dashboard. The user wants a high-level"
            " picture of their overall financial health — total income, spending, and"
            " net position — across the selected date range.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    if overview_is_complete:
        await cache.set("overview", period_key, result, in_tok, out_tok)
        await db.commit()
    return result


@app.get("/overview")
async def get_overview(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AnalyticsQueries(db, user_id=current_user.id)
    summary = await aq.get_overview_summary(date_from, date_to)
    transaction_count = summary["transaction_count"]
    net = summary["net"]
    income = summary["income"]
    expenses = summary["expenses"]
    savings_rate = float(net / income * 100) if income > 0 else None

    # --- sankey: income by merchant ---
    income_rows = await aq.get_income_by_merchant(date_from, date_to)

    # top 8 income sources; collapse rest into "Other Income"
    TOP_INCOME = 8
    income_sources = [
        {"name": r.name, "amount": str(r.total)} for r in income_rows[:TOP_INCOME]
    ]
    if len(income_rows) > TOP_INCOME:
        other_income = sum(r.total for r in income_rows[TOP_INCOME:])
        income_sources.append({"name": "Other Income", "amount": str(other_income)})

    # --- sankey: expenses by category ---
    expense_rows = await aq.get_expenses_by_category(date_from, date_to)

    # top 14 expense categories; collapse rest into "Other Expenses"
    TOP_EXPENSES = 14
    expense_categories = [
        {"name": r.name, "amount": str(r.total)} for r in expense_rows[:TOP_EXPENSES]
    ]
    if len(expense_rows) > TOP_EXPENSES:
        other_exp = sum(r.total for r in expense_rows[TOP_EXPENSES:])
        expense_categories.append({"name": "Other Expenses", "amount": str(other_exp)})

    # --- donut: all expense categories (no cap) ---
    expense_breakdown = [
        {"name": r.name, "amount": str(r.total)}
        for r in expense_rows
        if float(r.total) < 0
    ]

    # --- income by category ---
    income_cat_rows = await aq.get_income_by_category(date_from, date_to)
    income_breakdown = [
        {"name": r.name, "amount": str(r.total)}
        for r in income_cat_rows
        if float(r.total) > 0
    ]

    # --- budget warnings ---
    bq = BudgetQueries(db, user_id=current_user.id)
    today = date.today()
    current_month = today.strftime("%Y-%m")
    budget_rows = await bq.list_with_spending(current_month)
    budget_warnings = []
    for brow in budget_rows:
        bspent = Decimal(brow.spent or 0)
        bforecast = _compute_forecast(bspent, current_month)
        bitem = _budget_row_to_dict(brow, bspent, bforecast)
        if bitem["severity"] is not None:
            budget_warnings.append(bitem)

    return {
        "transaction_count": transaction_count,
        "income": str(income),
        "expenses": str(abs(expenses)),
        "net": str(net),
        "savings_rate": savings_rate,
        "income_breakdown": income_breakdown,
        "expense_breakdown": expense_breakdown,
        "sankey": {
            "income_sources": income_sources,
            "expense_categories": expense_categories,
        },
        "budget_warnings": budget_warnings,
    }


@app.get("/atm-report")
async def get_atm_report(
    period: Literal["all", "ytd", "mtd"] = Query("mtd"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()
    if period == "mtd":
        date_from: date | None = today.replace(day=1)
        date_to: date | None = today
    elif period == "ytd":
        date_from = today.replace(month=1, day=1)
        date_to = today
    else:
        date_from = None
        date_to = None

    aq = AtmReportQueries(db, user_id=current_user.id)
    return await aq.get_report(date_from, date_to)


@app.get("/category-trends")
async def get_category_trends(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = AnalyticsQueries(db, user_id=current_user.id)
    rows = await q.get_category_trends(date_from, date_to)
    return {
        "items": [
            {"month": r.month, "category": r.category, "total": str(r.total)}
            for r in rows
        ]
    }


@app.get("/category-trends/summary")
async def get_trends_summary(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    period_key = _overview_period_key(date_from, date_to)
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("trends", period_key)
        if cached is not None:
            return cached

    rows = await AnalyticsQueries(db, user_id=current_user.id).get_category_trends(
        date_from, date_to
    )

    # Aggregate totals per category
    cat_totals: dict[str, float] = {}
    monthly_data: dict[str, dict[str, float]] = {}
    for r in rows:
        cat = r.category
        amt = abs(float(r.total))
        cat_totals[cat] = cat_totals.get(cat, 0.0) + amt
        if cat not in monthly_data:
            monthly_data[cat] = {}
        monthly_data[cat][r.month] = amt

    sorted_cats = sorted(cat_totals.items(), key=lambda t: t[1], reverse=True)
    months = sorted(set(r.month for r in rows))

    if date_from and date_to:
        period_label = f"{date_from} to {date_to}"
    elif date_from:
        period_label = f"from {date_from} onward"
    elif date_to:
        period_label = f"through {date_to}"
    else:
        period_label = "All Time"

    report = {
        "period": period_label,
        "months_covered": len(months),
        "top_categories": [
            {"category": cat, "total_spent": round(amt, 2)}
            for cat, amt in sorted_cats[:15]
        ],
        "monthly_breakdown": [
            {
                "month": m,
                "totals": {
                    cat: round(monthly_data[cat].get(m, 0.0), 2)
                    for cat, _ in sorted_cats[:10]
                },
            }
            for m in months[-12:]
        ],
    }

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            f"Spending Trends — {period_label}",
            report,
            date_from,
            date_to,
            "This summary is for the Spending Trends report. The user is analyzing"
            " how spending across categories has shifted over time — identifying"
            " growth, reductions, or seasonal patterns.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    await cache.set("trends", period_key, result, in_tok, out_tok)
    await db.commit()
    return result


@app.get("/merchants")
async def list_merchants(
    name: str | None = Query(
        None, description="Case-insensitive substring match on merchant name"
    ),
    location: str | None = Query(
        None, description="Case-insensitive substring match on merchant location"
    ),
    after: int | None = Query(None, description="Cursor: last seen merchant ID"),
    limit: int = Query(50, ge=1, le=500),
    sort_by: Literal["name", "transaction_count", "total_amount"] = Query("name"),
    sort_dir: Literal["asc", "desc"] = Query("asc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, has_more, next_cursor = await MerchantQueries(
        db, user_id=current_user.id
    ).paginate(
        name=name,
        location=location,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        after_id=after,
    )
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "location": r.location,
                "website": r.website,
                "transaction_count": r.transaction_count,
                "total_amount": str(r.total_amount),
            }
            for r in items
        ],
        "has_more": has_more,
        "next_cursor": next_cursor,
    }


def _merchant_row(merchant: Merchant, transaction_count: int, total_amount) -> dict:
    return {
        "id": merchant.id,
        "name": merchant.name,
        "location": merchant.location,
        "website": merchant.website,
        "not_suspicious": merchant.not_suspicious,
        "transaction_count": transaction_count,
        "total_amount": str(total_amount),
        "place_id": merchant.place_id,
        "formatted_address": merchant.formatted_address,
        "phone": merchant.phone,
        "google_types": merchant.google_types,
        "place_fetched_at": (
            merchant.place_fetched_at.isoformat() if merchant.place_fetched_at else None
        ),
    }


@app.get("/merchants/mixed-categories")
async def get_mixed_category_merchants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mq = MerchantQueries(db, user_id=current_user.id)
    groups = await mq.find_mixed_category_merchants()
    return {"groups": groups}


@app.get("/merchants/{merchant_id}")
async def get_merchant(
    merchant_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mq = MerchantQueries(db, user_id=current_user.id)
    merchant = await mq.get_by_id(merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant not found")
    transaction_count, total_amount = await mq.get_stats(merchant_id)
    return _merchant_row(merchant, transaction_count, total_amount)


class MerchantUpdate(BaseModel):
    name: str
    location: str | None
    website: str | None = None
    not_suspicious: bool | None = None


@app.post("/merchants/{merchant_id}/enrich-places")
async def enrich_merchant_places(
    merchant_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mq = MerchantQueries(db, user_id=current_user.id)
    merchant = await mq.get_by_id(merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant not found")
    merchant.place_fetched_at = None
    await db.commit()
    _enrichment_queue.enqueue(
        enrich_merchant_places_job, merchant_id, current_user.id, job_timeout=60
    )
    return {"status": "queued"}


@app.patch("/merchants/{merchant_id}")
async def update_merchant(
    merchant_id: int,
    body: MerchantUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mq = MerchantQueries(db, user_id=current_user.id)
    merchant = await mq.get_by_id(merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="Merchant not found")
    mq.update(merchant, body.name, body.location, body.website)
    if body.not_suspicious is not None:
        merchant.not_suspicious = body.not_suspicious
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()
    await db.refresh(merchant)
    transaction_count, total_amount = await mq.get_stats(merchant_id)
    return _merchant_row(merchant, transaction_count, total_amount)


@app.delete("/merchants/{merchant_id}", status_code=204)
async def delete_merchant(
    merchant_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mq = MerchantQueries(db, user_id=current_user.id)
    deleted = await mq.delete(merchant_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Merchant not found")
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()


@app.get("/categories")
async def list_categories(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    category: str | None = Query(None, description="Case-insensitive substring match"),
    subcategory: str | None = Query(
        None, description="Case-insensitive substring match"
    ),
    sort_by: Literal[
        "category", "subcategory", "transaction_count", "total_amount"
    ] = Query("category"),
    sort_dir: Literal["asc", "desc"] = Query("asc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await CategoryQueries(db, user_id=current_user.id).list_with_stats(
        date_from=date_from,
        date_to=date_to,
        category=category,
        subcategory=subcategory,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return {
        "items": [
            {
                "category": r.category,
                "subcategory": r.subcategory,
                "transaction_count": r.transaction_count,
                "total_amount": str(r.total_amount),
                "category_id": r.category_id,
                "classification": r.classification,
                "subcategory_id": r.subcategory_id,
                "subcategory_classification": r.subcategory_classification,
            }
            for r in rows
        ]
    }


@app.get("/categories/summary")
async def get_categories_summary(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    period_key = _overview_period_key(date_from, date_to)
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("categories", period_key)
        if cached is not None:
            return cached

    rows = await CategoryQueries(db, user_id=current_user.id).list_with_stats(
        date_from=date_from,
        date_to=date_to,
        category=None,
        subcategory=None,
        sort_by="total_amount",
        sort_dir="asc",
    )

    cat_map: dict[str, dict] = {}
    for row in rows:
        cat = row.category
        if cat not in cat_map:
            cat_map[cat] = {
                "category": cat,
                "classification": row.classification,
                "total_amount": Decimal(0),
                "transaction_count": 0,
                "subcategories": [],
            }
        cat_map[cat]["total_amount"] += Decimal(str(row.total_amount))
        cat_map[cat]["transaction_count"] += row.transaction_count
        cat_map[cat]["subcategories"].append(
            {
                "name": row.subcategory,
                "total_amount": str(row.total_amount),
                "transaction_count": row.transaction_count,
            }
        )

    sorted_cats = sorted(
        cat_map.values(), key=lambda c: abs(c["total_amount"]), reverse=True
    )
    for c in sorted_cats:
        c["total_amount"] = str(c["total_amount"])

    if date_from and date_to:
        period_label = f"{date_from} to {date_to}"
    elif date_from:
        period_label = f"from {date_from} onward"
    elif date_to:
        period_label = f"through {date_to}"
    else:
        period_label = "All Time"

    report = {
        "period": period_label,
        "categories": sorted_cats[:20],
    }

    try:
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            f"Category Breakdown — {period_label}",
            report,
            date_from,
            date_to,
            "This summary is for the Category Breakdown report. The user is analyzing"
            " spending by category and subcategory to understand which areas drive"
            " their expenses.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    await cache.set("categories", period_key, result, in_tok, out_tok)
    await db.commit()
    return result


@app.get("/accounts")
async def list_accounts(
    name: str | None = Query(
        None, description="Case-insensitive substring match on account name"
    ),
    institution: str | None = Query(
        None, description="Case-insensitive substring match on institution"
    ),
    account_type: str | None = Query(
        None, description="Case-insensitive substring match on account type"
    ),
    after: int | None = Query(None, description="Cursor: last seen account ID"),
    limit: int = Query(50, ge=1, le=500),
    sort_by: Literal[
        "name",
        "institution",
        "account_type",
        "created_at",
        "transaction_count",
        "total_amount",
    ] = Query("name"),
    sort_dir: Literal["asc", "desc"] = Query("asc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, has_more, next_cursor = await AccountQueries(
        db, user_id=current_user.id
    ).list(
        name=name,
        institution=institution,
        account_type=account_type,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        after_id=after,
    )
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "institution": r.institution,
                "account_type": r.account_type,
                "created_at": r.created_at.isoformat(),
                "transaction_count": r.transaction_count,
                "total_amount": str(r.total_amount),
                "simplefin_raw_json": r.simplefin_raw_json,
            }
            for r in items
        ],
        "has_more": has_more,
        "next_cursor": next_cursor,
    }


class UpdateAccountRequest(BaseModel):
    name: str | None = None
    institution: str | None = None
    account_type: str | None = None
    simplefin_sync_enabled: bool | None = None


@app.patch("/accounts/{account_id}")
async def update_account(
    account_id: int,
    body: UpdateAccountRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AccountQueries(db, user_id=current_user.id)
    acct = await aq.update(
        account_id,
        name=body.name,
        institution=body.institution,
        account_type=body.account_type,
        simplefin_sync_enabled=body.simplefin_sync_enabled,
    )
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.commit()
    return {
        "id": acct.id,
        "name": acct.name,
        "institution": acct.institution,
        "account_type": acct.account_type,
        "simplefin_sync_enabled": acct.simplefin_sync_enabled,
        "created_at": acct.created_at.isoformat(),
    }


@app.delete("/accounts/{account_id}", status_code=204)
async def delete_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AccountQueries(db, user_id=current_user.id)
    deleted = await aq.delete(account_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Account not found")
    cache_q = AiSummaryCacheQueries(db, user_id=current_user.id)
    await cache_q.invalidate_all()
    await db.commit()


@app.get("/imports")
async def list_imports(
    filename: str | None = Query(
        None, description="Case-insensitive substring match on filename"
    ),
    account: str | None = Query(
        None, description="Case-insensitive substring match on account name"
    ),
    after: int | None = Query(None, description="Cursor: last seen import ID"),
    limit: int = Query(50, ge=1, le=500),
    sort_by: Literal[
        "filename", "account", "imported_at", "row_count", "transaction_count"
    ] = Query("imported_at"),
    sort_dir: Literal["asc", "desc"] = Query("desc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, has_more, next_cursor = await CsvImportQueries(
        db, user_id=current_user.id
    ).list(
        filename=filename,
        account=account,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        after_id=after,
    )
    return {
        "items": [
            {
                "id": r.id,
                "filename": r.filename,
                "account": r.account,
                "imported_at": r.imported_at.isoformat() + "Z",
                "row_count": r.row_count,
                "enriched_rows": r.enriched_rows,
                "skipped_duplicates": r.skipped_duplicates,
                "status": r.status,
                "transaction_count": r.transaction_count,
            }
            for r in items
        ],
        "has_more": has_more,
        "next_cursor": next_cursor,
    }


@app.get("/imports/{import_id}/details")
async def get_import_details(
    import_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    iq = CsvImportQueries(db, user_id=current_user.id)
    details = await iq.get_details(import_id)
    if details is None:
        raise HTTPException(status_code=404, detail="Import not found")
    return details


@app.get("/imports/{import_id}/progress")
async def get_import_progress(
    import_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    csv_import = await CsvImportQueries(db, user_id=current_user.id).get_by_id(
        import_id
    )
    if csv_import is None or csv_import.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Import not found")
    return {
        "csv_import_id": csv_import.id,
        "row_count": csv_import.row_count,
        "enriched_rows": csv_import.enriched_rows,
        "skipped_duplicates": csv_import.skipped_duplicates,
        "complete": csv_import.status == "complete",
        "aborted": csv_import.status == "aborted",
    }


@app.post("/imports/{import_id}/abort")
async def abort_import(
    import_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = CsvImportQueries(db, user_id=current_user.id)
    imp = await q.get_by_id(import_id)
    if not imp or imp.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Import not found")
    if imp.status != "in-progress":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot abort import with status '{imp.status}'",
        )
    await q.mark_aborted(import_id)
    return {"status": "aborted", "csv_import_id": import_id}


@app.post("/imports/{import_id}/re-enrich")
async def re_enrich_import(
    import_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    csq = CsvImportQueries(db, user_id=current_user.id)
    csv_import = await csq.get_by_id(import_id)
    if csv_import is None or csv_import.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Import not found")
    if csv_import.status == "in-progress":
        raise HTTPException(status_code=409, detail="Import is already being enriched")
    await csq.reset_for_reenrichment(import_id)
    await db.commit()
    _enrichment_queue.enqueue(
        run_reenrichment_job, import_id, current_user.id, job_timeout=1800
    )
    return {"status": "processing", "csv_import_id": import_id}


@app.delete("/imports/{import_id}", status_code=204)
async def delete_import(
    import_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    iq = CsvImportQueries(db, user_id=current_user.id)
    deleted = await iq.delete(import_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Import not found")
    cache_q = AiSummaryCacheQueries(db, user_id=current_user.id)
    await cache_q.invalidate_all()
    await db.commit()


@app.post("/import-csv")
async def import_csv(
    file: UploadFile = File(...),
    account_name: str = Form(...),
    account_type: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a CSV")

    contents = await file.read()
    decoded = contents.decode("utf-8")
    reader = csv.DictReader(io.StringIO(decoded))
    rows = list(reader)

    if reader.fieldnames is None:
        raise HTTPException(status_code=422, detail="CSV has no headers")
    fieldnames = list(reader.fieldnames)
    column_mapping = detector.detect(fieldnames, rows)

    date_idx = column_mapping["date"]
    amount_idx = column_mapping["amount"]
    if date_idx is None or amount_idx is None:
        raise HTTPException(
            status_code=422, detail="Could not detect date or amount columns"
        )

    # Upsert Account by name
    aq = AccountQueries(db, user_id=current_user.id)
    account = await aq.find_or_create(account_name)

    if account_type is not None:
        account.account_type = account_type

    # Re-import check: find existing CsvImport by filename
    filename: str = file.filename  # type: ignore[assignment]
    csq = CsvImportQueries(db, user_id=current_user.id)
    existing = await csq.find_by_filename(filename)
    csv_import = await csq.upsert(
        account.id, filename, len(rows), column_mapping, existing
    )

    # Resolve column indices to header names
    date_col = fieldnames[date_idx]
    amount_col = fieldnames[amount_idx]
    desc_idx = column_mapping["description"]
    desc_col = fieldnames[desc_idx] if desc_idx is not None else None

    # Build enrichment input
    enrich_input = [
        {
            "index": i,
            "description": row[desc_col].strip() if desc_col else "",
            "amount": row[amount_col],
            "date": row[date_col],
        }
        for i, row in enumerate(rows)
    ]

    await db.commit()

    _enrichment_queue.enqueue(
        run_enrichment_job,
        enrich_input,
        rows,
        date_col,
        amount_col,
        desc_col,
        account.id,
        csv_import.id,
        account_type,
        current_user.id,
        job_timeout=1800,
    )

    return {
        "csv_import_id": csv_import.id,
        "filename": file.filename,
        "rows_imported": len(rows),
        "columns": fieldnames,
        "column_mapping": column_mapping,
        "status": "processing",
    }


@app.get("/transactions/histogram")
async def get_transaction_histogram(
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    merchant: str | None = Query(None),
    description: str | None = Query(None),
    amount_min: Decimal | None = Query(None),
    amount_max: Decimal | None = Query(None),
    category: str | None = Query(None),
    subcategory: str | None = Query(None),
    account: list[str] | None = Query(
        None, description="Exact account name(s) to filter by"
    ),
    import_id: int | None = Query(None),
    simplefin_sync_id: int | None = Query(None),
    is_recurring: bool | None = Query(None),
    is_refund: bool | None = Query(None),
    is_international: bool | None = Query(None),
    payment_channel: str | None = Query(None),
    uncategorized: bool | None = Query(None),
    cardholder: str | None = Query(None),
    tag: str | None = Query(None),
    low_confidence: bool | None = Query(None),
    suspicious: bool | None = Query(
        None, description="true = only transactions with suspicious_score >= 50"
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    conditions = txq.build_conditions(
        date_from=date_from,
        date_to=date_to,
        merchant=merchant,
        description=description,
        amount_min=amount_min,
        amount_max=amount_max,
        category=category,
        subcategory=subcategory,
        account=account,
        import_id=import_id,
        simplefin_sync_id=simplefin_sync_id,
        is_recurring=is_recurring,
        is_refund=is_refund,
        is_international=is_international,
        payment_channel=payment_channel,
        uncategorized=uncategorized,
        cardholder=cardholder,
        tag=tag,
        low_confidence=low_confidence,
        suspicious=suspicious,
    )
    return await txq.histogram(conditions, date_from=date_from, date_to=date_to)


@app.get("/transactions")
async def list_transactions(
    date_from: date | None = Query(
        None, description="Earliest date (YYYY-MM-DD), inclusive"
    ),
    date_to: date | None = Query(
        None, description="Latest date (YYYY-MM-DD), inclusive"
    ),
    merchant: str | None = Query(
        None, description="Case-insensitive substring match on merchant name"
    ),
    description: str | None = Query(
        None, description="Case-insensitive substring match on transaction description"
    ),
    amount_min: Decimal | None = Query(None, description="Minimum amount, inclusive"),
    amount_max: Decimal | None = Query(None, description="Maximum amount, inclusive"),
    category: str | None = Query(
        None, description="Case-insensitive match on category name"
    ),
    subcategory: str | None = Query(
        None, description="Case-insensitive match on subcategory name"
    ),
    account: list[str] | None = Query(
        None, description="Exact account name(s) to filter by"
    ),
    import_id: int | None = Query(
        None, description="Filter to transactions from a specific CSV import"
    ),
    simplefin_sync_id: int | None = Query(
        None, description="Filter to transactions from a specific SimpleFIN sync"
    ),
    is_recurring: bool | None = Query(
        None, description="Filter by recurring flag (true/false)"
    ),
    is_refund: bool | None = Query(
        None, description="Filter by refund flag (true/false)"
    ),
    is_international: bool | None = Query(
        None, description="Filter by international flag (true/false)"
    ),
    payment_channel: str | None = Query(
        None,
        description="Filter by payment channel (purchase/refund/fee/interest/p2p/atm/transfer/payroll)",
    ),
    uncategorized: bool | None = Query(
        None, description="true = only transactions with no category/subcategory"
    ),
    cardholder: str | None = Query(
        None,
        description="Case-insensitive substring match on card number or cardholder name",
    ),
    tag: str | None = Query(
        None, description="Filter by tag name (exact, case-insensitive)"
    ),
    low_confidence: bool | None = Query(
        None, description="true = only transactions with confidence_score < 60"
    ),
    suspicious: bool | None = Query(
        None, description="true = only transactions with suspicious_score >= 50"
    ),
    pending: bool | None = Query(None, description="true = only pending transactions"),
    after: int | None = Query(
        None,
        description="Cursor: last seen transaction ID (from previous response's next_cursor)",
    ),
    limit: int = Query(50, ge=1, le=500, description="Rows per page"),
    sort_by: Literal[
        "date", "amount", "description", "merchant", "category", "account"
    ] = Query("date"),
    sort_dir: Literal["asc", "desc"] = Query("desc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    conditions = txq.build_conditions(
        date_from=date_from,
        date_to=date_to,
        description=description,
        amount_min=amount_min,
        amount_max=amount_max,
        merchant=merchant,
        category=category,
        subcategory=subcategory,
        account=account,
        import_id=import_id,
        simplefin_sync_id=simplefin_sync_id,
        is_recurring=is_recurring,
        is_refund=is_refund,
        is_international=is_international,
        payment_channel=payment_channel,
        uncategorized=uncategorized,
        cardholder=cardholder,
        tag=tag,
        low_confidence=low_confidence,
        suspicious=suspicious,
        pending=pending,
    )
    total_count, total_amount = await _in_order(
        txq.count(conditions),
        txq.sum(conditions),
    )
    items, has_more, next_cursor = await txq.list(
        conditions,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        after_id=after,
    )
    return {
        "items": [_serialize_tx(tx) for tx in items],
        "has_more": has_more,
        "next_cursor": next_cursor,
        "total_count": total_count,
        "total_amount": str(total_amount),
    }


# ---------------------------------------------------------------------------
# PATCH /transactions/{id}
# ---------------------------------------------------------------------------


class TransactionUpdate(BaseModel):
    description: str
    merchant_name: str | None  # None = clear merchant
    category: str | None  # None = clear category/subcategory
    subcategory: str | None  # None = clear subcategory
    notes: str | None  # None = clear notes
    card_number: str | None = None  # None = clear cardholder
    tags: list[str] | None = None  # None = no change; [] = clear all tags
    is_excluded: bool | None = None
    is_recurring: bool | None = None
    is_refund: bool | None = None
    is_international: bool | None = None
    suspicious_override: bool | None = None
    low_confidence_override: bool | None = None
    linked_transaction_id: int | None = None  # sentinel: missing = not updated
    clear_linked_transaction: bool = False  # True = explicitly unlink


@app.patch("/transactions/{transaction_id}")
async def update_transaction(
    transaction_id: int,
    body: TransactionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    tx = await txq.get_by_id(transaction_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    tx.description = body.description
    tx.notes = body.notes
    if body.is_excluded is not None:
        tx.is_excluded = body.is_excluded
    if body.is_recurring is not None:
        tx.is_recurring = body.is_recurring
    if body.is_refund is not None:
        tx.is_refund = body.is_refund
    if body.is_international is not None:
        tx.is_international = body.is_international
    if body.suspicious_override is not None:
        tx.suspicious_override = body.suspicious_override
    if body.low_confidence_override is not None:
        tx.low_confidence_override = body.low_confidence_override

    # Merchant
    if body.merchant_name and body.merchant_name.strip():
        merchant = await txq.find_or_create_merchant(body.merchant_name.strip())
        tx.merchant_id = merchant.id
    else:
        tx.merchant_id = None

    # Category + Subcategory
    if (
        body.category
        and body.category.strip()
        and body.subcategory
        and body.subcategory.strip()
    ):
        category = await txq.find_or_create_category(body.category.strip())
        subcategory = await txq.find_or_create_subcategory(
            category.id, body.subcategory.strip()
        )
        tx.subcategory_id = subcategory.id
    else:
        tx.subcategory_id = None

    # CardHolder
    if body.card_number and body.card_number.strip():
        chq = CardHolderQueries(db, user_id=current_user.id)
        ch_id = await chq.find_or_create_for_enrichment(body.card_number.strip(), {})
        tx.cardholder_id = ch_id
    else:
        tx.cardholder_id = None

    # Tags (None = no change, list = replace)
    if body.tags is not None:
        await txq.set_transaction_tags(tx, body.tags)

    # Transfer link: bidirectional set/clear
    if body.linked_transaction_id is not None:
        # Clear old counterpart if switching links
        if (
            tx.linked_transaction_id
            and tx.linked_transaction_id != body.linked_transaction_id
        ):
            old_other = await txq.get_by_id(tx.linked_transaction_id)
            if old_other is not None:
                old_other.linked_transaction_id = None
        tx.linked_transaction_id = body.linked_transaction_id
        other = await txq.get_by_id(body.linked_transaction_id)
        if other is not None:
            other.linked_transaction_id = tx.id
    elif body.clear_linked_transaction:
        if tx.linked_transaction_id:
            old_other = await txq.get_by_id(tx.linked_transaction_id)
            if old_other is not None:
                old_other.linked_transaction_id = None
        tx.linked_transaction_id = None

    month_key = tx.date.strftime("%Y-%m")
    year_key = str(tx.date.year)
    await db.commit()
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    await cache.invalidate_period("monthly", month_key)
    await cache.invalidate_period("yearly", year_key)
    await db.commit()

    db.expire(tx)
    tx = await txq.get_by_id(transaction_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return _serialize_tx(tx)


# ---------------------------------------------------------------------------
# GET /transactions/duplicates
# ---------------------------------------------------------------------------


def _serialize_alert(alert_item: dict) -> dict:
    tx = alert_item["transaction"]
    return {
        "id": alert_item["id"],
        "alert_type": alert_item["alert_type"],
        "detail": alert_item["detail"],
        "dismissed": alert_item["dismissed"],
        "transaction": _serialize_tx(tx),
    }


def _serialize_tx(tx: Transaction, alerts: list | None = None) -> dict:
    return {
        "id": tx.id,
        "date": tx.date.isoformat(),
        "description": tx.description,
        "amount": str(tx.amount),
        "account_id": tx.account_id,
        "account": tx.account.name,
        "merchant_id": tx.merchant_id,
        "merchant": tx.merchant.name if tx.merchant else None,
        "merchant_location": tx.merchant.location if tx.merchant else None,
        "merchant_website": tx.merchant.website if tx.merchant else None,
        "category": tx.subcategory.category.name if tx.subcategory else None,
        "subcategory": tx.subcategory.name if tx.subcategory else None,
        "notes": tx.notes,
        "is_recurring": tx.is_recurring,
        "is_excluded": tx.is_excluded,
        "is_refund": tx.is_refund,
        "is_international": tx.is_international,
        "payment_channel": tx.payment_channel,
        "raw_description": tx.raw_description,
        "cardholder_name": tx.cardholder.name if tx.cardholder else None,
        "card_number": tx.cardholder.card_number if tx.cardholder else None,
        "tags": [t.name for t in tx.tags],
        "linked_transaction_id": tx.linked_transaction_id,
        "confidence_score": tx.confidence_score,
        "suspicious_score": tx.suspicious_score,
        "suspicious_reason": tx.suspicious_reason,
        "suspicious_override": tx.suspicious_override,
        "low_confidence_override": tx.low_confidence_override,
        "is_pending": tx.is_pending,
        "simplefin_raw_json": tx.simplefin_raw_json,
        "alerts": [
            {"id": a.id, "alert_type": a.alert_type, "detail": a.detail}
            for a in (alerts or [])
        ],
    }


@app.get("/transactions/duplicates")
async def list_duplicate_transactions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    groups = await txq.find_duplicates()
    return {"groups": [[_serialize_tx(tx) for tx in group] for group in groups]}


# ---------------------------------------------------------------------------
# POST /transfers/rematch
# ---------------------------------------------------------------------------


@app.post("/transfers/rematch")
async def rematch_transfers(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    pairs_linked = await txq.match_transfers()
    await db.commit()
    return {"pairs_linked": pairs_linked}


# ---------------------------------------------------------------------------
# GET /alerts  POST /alerts/{id}/dismiss  POST /transactions/{id}/detect-alerts
# ---------------------------------------------------------------------------


@app.get("/alerts")
async def list_alerts(
    alert_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    after_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from datetime import date as _date

    df: _date | None = None
    dt: _date | None = None
    if date_from:
        try:
            df = _date.fromisoformat(date_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt = _date.fromisoformat(date_to)
        except ValueError:
            pass

    aq = AlertQueries(db, user_id=current_user.id)
    items, has_more, next_cursor = await aq.list_unified(
        alert_type=alert_type,
        date_from=df,
        date_to=dt,
        limit=limit,
        after_id=after_id,
    )
    return {
        "items": [_serialize_alert(item) for item in items],
        "has_more": has_more,
        "next_cursor": next_cursor,
    }


@app.post("/alerts/{alert_id}/dismiss")
async def dismiss_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AlertQueries(db, user_id=current_user.id)
    alert = await aq.dismiss(alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    await db.commit()
    return {"ok": True}


@app.post("/transactions/{transaction_id}/detect-alerts")
async def detect_transaction_alerts(
    transaction_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    tx = await txq.get_by_id(transaction_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")
    aq = AlertQueries(db, user_id=current_user.id)
    await aq.detect_for_transactions([transaction_id])
    await db.commit()
    alerts = await aq.list_for_transaction(transaction_id)
    return {
        "alerts": [
            {"id": a.id, "alert_type": a.alert_type, "detail": a.detail} for a in alerts
        ]
    }


class ReEnrichRequest(BaseModel):
    transaction_ids: list[int]


@app.post("/transactions/re-enrich")
async def re_enrich_transactions(
    body: ReEnrichRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not body.transaction_ids:
        return {"items": []}

    txq = TransactionQueries(db, user_id=current_user.id)
    transactions = await txq.get_by_ids(body.transaction_ids)
    eligible = [tx for tx in transactions if tx.raw_description]

    if not eligible:
        return {"items": []}

    enrich_input = [
        {
            "index": i,
            "description": tx.raw_description,
            "amount": str(tx.amount),
            "date": str(tx.date),
        }
        for i, tx in enumerate(eligible)
    ]

    try:
        results, _in_tok, _out_tok = await asyncio.to_thread(
            enricher._enrich_batch, enrich_input, 0
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI enrichment failed: {e}")

    mq = MerchantQueries(db, user_id=current_user.id)
    cq = CategoryQueries(db, user_id=current_user.id)
    chq = CardHolderQueries(db, user_id=current_user.id)
    merchant_cache: dict[str, tuple[int, bool]] = {}
    category_cache: dict[str, int] = {}
    subcategory_cache: dict[tuple, int] = {}
    cardholder_cache: dict[str, int] = {}

    for r in results:
        tx = eligible[r["index"]]

        mname = r.get("merchant_name")
        mlocation = r.get("merchant_location")
        mwebsite = r.get("merchant_website")
        if mname:
            mid, _ = await mq.find_or_create_for_enrichment(
                mname, mlocation, merchant_cache, mwebsite
            )
            tx.merchant_id = mid
        else:
            tx.merchant_id = None

        cname = r.get("category")
        scname = r.get("subcategory")
        if cname and scname:
            cid = await cq.find_or_create_for_enrichment(cname, category_cache)
            tx.subcategory_id = await cq.find_or_create_subcategory_for_enrichment(
                cid, scname, subcategory_cache, r.get("need_want")
            )
        else:
            tx.subcategory_id = None

        cn = r.get("card_number")
        if cn:
            tx.cardholder_id = await chq.find_or_create_for_enrichment(
                cn, cardholder_cache
            )
        else:
            tx.cardholder_id = None

        if r.get("description"):
            tx.description = r["description"]
        tx.is_recurring = r.get("is_recurring", False)
        tx.is_refund = r.get("is_refund", False)
        tx.is_international = r.get("is_international", False)
        tx.payment_channel = r.get("payment_channel")
        tx.confidence_score = r.get("confidence_score")
        tx.suspicious_score = r.get("suspicious_score")
        tx.suspicious_reason = r.get("suspicious_reason")

        tag_names = [
            t.strip().lower() for t in (r.get("suggested_tags") or []) if t.strip()
        ]
        if tag_names:
            await db.flush()
            for tag_name in tag_names:
                tag = await db.scalar(
                    select(Tag).where(
                        Tag.user_id == current_user.id, Tag.name == tag_name
                    )
                )
                if not tag:
                    tag = Tag(user_id=current_user.id, name=tag_name)
                    db.add(tag)
                    await db.flush()
                await db.execute(
                    upsert_insert(db, transaction_tags)
                    .values(transaction_id=tx.id, tag_id=tag.id)
                    .on_conflict_do_nothing()
                )

    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()

    updated_ids = [tx.id for tx in eligible]

    # Re-run alert detection for re-enriched transactions
    aq = AlertQueries(db, user_id=current_user.id)
    await aq.detect_for_transactions(updated_ids)
    await db.commit()

    updated = await txq.get_by_ids(updated_ids)
    aq2 = AlertQueries(db, user_id=current_user.id)
    serialized = []
    for tx in updated:
        tx_alerts = await aq2.list_for_transaction(tx.id)
        serialized.append(_serialize_tx(tx, list(tx_alerts)))

    return {"items": serialized}


@app.get("/tags")
async def list_tags(
    name: str | None = Query(None),
    sort_by: str = Query("name", pattern="^(name|transaction_count|total_amount)$"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await TransactionQueries(db, user_id=current_user.id).list_tags_with_stats(
        name=name, sort_by=sort_by, sort_dir=sort_dir
    )
    return {
        "items": [
            {
                "name": r.name,
                "transaction_count": r.transaction_count,
                "total_amount": str(r.total_amount),
            }
            for r in rows
        ]
    }


class TagRename(BaseModel):
    new_name: str


@app.patch("/tags/{name}", status_code=200)
async def rename_tag(
    name: str,
    body: TagRename,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    renamed = await txq.rename_tag(name, body.new_name.strip().lower())
    if not renamed:
        raise HTTPException(
            status_code=404, detail="Tag not found or new name already exists"
        )
    await db.commit()
    return {"name": body.new_name.strip().lower()}


@app.delete("/tags/{name}", status_code=204)
async def delete_tag(
    name: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    txq = TransactionQueries(db, user_id=current_user.id)
    deleted = await txq.delete_tag(name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Tag not found")
    await db.commit()


class ParseQueryRequest(BaseModel):
    query: str


@app.post("/ai/find-duplicate-merchants")
async def find_duplicate_merchants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await MerchantQueries(
        db, user_id=current_user.id
    ).list_for_duplicate_detection()

    if not rows:
        return {"groups": []}

    # Build a lookup for enrichment later
    merchant_map = {
        r.id: {
            "id": r.id,
            "name": r.name,
            "location": r.location,
            "transaction_count": r.transaction_count,
        }
        for r in rows
    }

    # Format for Claude
    lines = []
    for r in rows:
        loc = r.location if r.location else "none"
        lines.append(
            f"ID {r.id} | {r.name} | location: {loc} | {r.transaction_count} transactions"
        )
    merchants_text = "\n".join(lines)

    try:
        result = await asyncio.to_thread(merchant_duplicate_finder.find, merchants_text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI analysis failed: {e}")

    # Enrich groups with member details
    enriched_groups = []
    for group in result.get("groups", []):
        member_ids = group.get("member_ids", [])
        if len(member_ids) < 2:
            continue
        members = [merchant_map[mid] for mid in member_ids if mid in merchant_map]
        if len(members) < 2:
            continue
        enriched_groups.append(
            {
                "canonical_name": group["canonical_name"],
                "canonical_location": group.get("canonical_location"),
                "members": members,
            }
        )

    return {"groups": enriched_groups}


class MerchantMerge(BaseModel):
    canonical_name: str
    canonical_location: str | None
    merchant_ids: list[int]


@app.post("/merchants/merge")
async def merge_merchants(
    body: MerchantMerge,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if len(body.merchant_ids) < 2:
        raise HTTPException(status_code=400, detail="At least 2 merchant IDs required")

    mq = MerchantQueries(db, user_id=current_user.id)
    rows = await mq.get_by_ids(body.merchant_ids)

    found_ids = {m.id for m in rows}
    missing = set(body.merchant_ids) - found_ids
    if missing:
        raise HTTPException(
            status_code=404, detail=f"Merchants not found: {sorted(missing)}"
        )

    # Pick winner: prefer merchant whose name matches canonical_name (case-insensitive)
    winner = next(
        (m for m in rows if m.name.lower() == body.canonical_name.lower()),
        rows[0],
    )
    loser_ids = [m.id for m in rows if m.id != winner.id]

    await mq.merge(winner, loser_ids, body.canonical_name, body.canonical_location)
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()
    await db.refresh(winner)

    transaction_count, _ = await mq.get_stats(winner.id)

    return {
        "id": winner.id,
        "name": winner.name,
        "location": winner.location,
        "transaction_count": transaction_count,
    }


@app.get("/cardholders")
async def list_cardholders(
    name: str | None = Query(None),
    card_number: str | None = Query(None),
    after: int | None = Query(None, description="Cursor: last seen cardholder ID"),
    limit: int = Query(50, ge=1, le=500),
    sort_by: Literal[
        "name", "card_number", "transaction_count", "total_amount"
    ] = Query("card_number"),
    sort_dir: Literal["asc", "desc"] = Query("asc"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    items, has_more, next_cursor = await CardHolderQueries(
        db, user_id=current_user.id
    ).paginate(
        name=name,
        card_number=card_number,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        after_id=after,
    )
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "card_number": r.card_number,
                "transaction_count": r.transaction_count,
                "total_amount": str(r.total_amount),
            }
            for r in items
        ],
        "has_more": has_more,
        "next_cursor": next_cursor,
    }


class CardHolderCreate(BaseModel):
    name: str | None = None
    card_number: str | None = None


@app.post("/cardholders")
async def create_cardholder(
    body: CardHolderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chq = CardHolderQueries(db, user_id=current_user.id)
    try:
        ch = await chq.create(body.name, body.card_number)
        await db.commit()
        row = await chq.get_with_stats(ch.id)
        assert row is not None
        return {
            "id": row.id,
            "name": row.name,
            "card_number": row.card_number,
            "transaction_count": row.transaction_count,
            "total_amount": str(row.total_amount),
        }
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))


class CardHolderUpdate(BaseModel):
    name: str | None
    card_number: str | None


@app.patch("/cardholders/{cardholder_id}")
async def update_cardholder(
    cardholder_id: int,
    body: CardHolderUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chq = CardHolderQueries(db, user_id=current_user.id)
    ch = await chq.get_by_id(cardholder_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Card holder not found")
    if ch.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Card holder not found")
    chq.update(ch, body.name, body.card_number)
    await db.commit()
    row = await chq.get_with_stats(cardholder_id)
    assert row is not None
    return {
        "id": row.id,
        "name": row.name,
        "card_number": row.card_number,
        "transaction_count": row.transaction_count,
        "total_amount": str(row.total_amount),
    }


@app.delete("/cardholders/{cardholder_id}", status_code=204)
async def delete_cardholder(
    cardholder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    chq = CardHolderQueries(db, user_id=current_user.id)
    deleted = await chq.delete(cardholder_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Card holder not found")
    await db.commit()


@app.post("/ai/parse-query")
async def parse_query_endpoint(
    body: ParseQueryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Fetch all known categories and subcategories so Claude uses exact strings
    rows = await CategoryQueries(db, user_id=current_user.id).list_all()

    # Build a human-readable list: "Food & Drink: Restaurants, Groceries, ..."
    cat_map: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        cat_map[r.cat].append(r.sub)
    categories_text = (
        "\n".join(
            f"- {cat}: {', '.join(subs)}" for cat, subs in sorted(cat_map.items())
        )
        or "(no categories in database yet)"
    )

    try:
        result = await asyncio.to_thread(
            query_parser.parse, body.query, categories_text
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI parsing failed: {e}")

    # Extract explanation separately; remaining keys are filters
    explanation = result.pop("explanation", "")
    filters = {k: v for k, v in result.items() if v is not None}
    # Normalise amounts to strings so they round-trip through URL params
    for key in ("amount_min", "amount_max"):
        if key in filters:
            filters[key] = str(filters[key])

    return {"filters": filters, "explanation": explanation}


@app.get("/categories/all")
async def list_all_categories(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        await db.execute(
            select(
                Category.id.label("category_id"),
                Category.name.label("category_name"),
                Category.classification.label("classification"),
                Subcategory.id.label("subcategory_id"),
                Subcategory.name.label("subcategory_name"),
                Subcategory.classification.label("subcategory_classification"),
            )
            .join(Subcategory, Subcategory.category_id == Category.id)
            .where(Category.user_id == current_user.id)
            .order_by(Category.name, Subcategory.name)
        )
    ).all()
    return {
        "items": [
            {
                "category_id": r.category_id,
                "category_name": r.category_name,
                "classification": r.classification,
                "subcategory_id": r.subcategory_id,
                "subcategory_name": r.subcategory_name,
                "subcategory_classification": r.subcategory_classification,
            }
            for r in rows
        ]
    }


class CategoryUpdate(BaseModel):
    classification: Literal["need", "want"] | None


@app.patch("/categories/{category_id}")
async def update_category(
    category_id: int,
    body: CategoryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cq = CategoryQueries(db, user_id=current_user.id)
    updated = await cq.update_classification(category_id, body.classification)
    if not updated:
        raise HTTPException(status_code=404, detail="Category not found")
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()
    return {"id": category_id, "classification": body.classification}


class SubcategoryUpdate(BaseModel):
    classification: Literal["need", "want"] | None


@app.patch("/subcategories/{subcategory_id}")
async def update_subcategory(
    subcategory_id: int,
    body: SubcategoryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cq = CategoryQueries(db, user_id=current_user.id)
    updated = await cq.update_subcategory_classification(
        subcategory_id, body.classification
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()
    return {"id": subcategory_id, "classification": body.classification}


@app.delete("/categories/{category_id}", status_code=204)
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cq = CategoryQueries(db, user_id=current_user.id)
    deleted = await cq.delete_category(category_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Category not found")
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()


@app.delete("/subcategories/{subcategory_id}", status_code=204)
async def delete_subcategory(
    subcategory_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cq = CategoryQueries(db, user_id=current_user.id)
    deleted = await cq.delete_subcategory(subcategory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Subcategory not found")
    await db.commit()
    await AiSummaryCacheQueries(db, user_id=current_user.id).invalidate_all()
    await db.commit()


@app.get("/budgets")
async def list_budgets(
    month: str | None = Query(None, description="YYYY-MM month (default: current)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if month is None:
        month = date.today().strftime("%Y-%m")
    bq = BudgetQueries(db, user_id=current_user.id)
    rows = await bq.list_with_spending(month)
    items = []
    for row in rows:
        spent = Decimal(row.spent or 0)
        forecast = _compute_forecast(spent, month)
        items.append(_budget_row_to_dict(row, spent, forecast))
    return {"items": items, "month": month}


@app.post("/budgets", status_code=201)
async def create_budget(
    body: BudgetCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    has_cat = body.category_id is not None
    has_sub = body.subcategory_id is not None
    if has_cat == has_sub:
        raise HTTPException(
            status_code=422,
            detail="Exactly one of category_id or subcategory_id must be set",
        )
    if body.amount_limit <= 0:
        raise HTTPException(status_code=422, detail="amount_limit must be positive")
    bq = BudgetQueries(db, user_id=current_user.id)
    try:
        budget = await bq.create(
            category_id=body.category_id,
            subcategory_id=body.subcategory_id,
            amount_limit=body.amount_limit,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Budget already exists for this category/subcategory",
        )
    # Re-fetch to get names
    rows = await bq.list_with_spending(date.today().strftime("%Y-%m"))
    row = next((r for r in rows if r.id == budget.id), None)
    if row is None:
        return {"id": budget.id}
    spent = Decimal(row.spent or 0)
    forecast = _compute_forecast(spent, date.today().strftime("%Y-%m"))
    return _budget_row_to_dict(row, spent, forecast)


@app.patch("/budgets/{budget_id}")
async def update_budget(
    budget_id: int,
    body: BudgetUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if body.amount_limit <= 0:
        raise HTTPException(status_code=422, detail="amount_limit must be positive")
    bq = BudgetQueries(db, user_id=current_user.id)
    budget = await bq.get(budget_id)
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget not found")
    bq.update(budget, body.amount_limit)
    await db.commit()
    month = date.today().strftime("%Y-%m")
    rows = await bq.list_with_spending(month)
    row = next((r for r in rows if r.id == budget_id), None)
    if row is None:
        return {"id": budget_id}
    spent = Decimal(row.spent or 0)
    forecast = _compute_forecast(spent, month)
    return _budget_row_to_dict(row, spent, forecast)


@app.delete("/budgets/{budget_id}", status_code=204)
async def delete_budget(
    budget_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    bq = BudgetQueries(db, user_id=current_user.id)
    deleted = await bq.delete(budget_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Budget not found")
    await db.commit()


@app.get("/budgets/wizard")
async def budget_wizard(
    months: int = Query(6, ge=1, le=24),
    scope: Literal["category", "subcategory"] = Query("category"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    aq = AnalyticsQueries(db, user_id=current_user.id)
    bq = BudgetQueries(db, user_id=current_user.id)

    all_months = await aq.list_months()
    look_back = all_months[:months]

    if not look_back:
        return {"items": [], "avg_monthly_income": "0", "months_analyzed": 0}

    total_income = Decimal(0)
    for m in look_back:
        stats = await aq.get_month_stats(m)
        total_income += Decimal(stats["income"])
    avg_income = total_income / len(look_back)

    suggestions = await bq.get_spending_averages(look_back, scope)

    existing = await bq.list_with_spending(date.today().strftime("%Y-%m"))
    budgeted_ids: set[int] = set()
    for row in existing:
        if scope == "category" and row.category_id is not None:
            budgeted_ids.add(row.category_id)
        elif scope == "subcategory" and row.subcategory_id is not None:
            budgeted_ids.add(row.subcategory_id)

    items = []
    for row in suggestions:
        avg = Decimal(row.avg_monthly)
        pct_of_income = float(avg / avg_income * 100) if avg_income > 0 else None
        items.append(
            {
                "id": row.id,
                "name": row.name,
                "scope": scope,
                "avg_monthly": str(avg.quantize(Decimal("0.01"))),
                "pct_of_income": round(pct_of_income, 1) if pct_of_income else None,
                "already_budgeted": row.id in budgeted_ids,
            }
        )

    return {
        "items": items,
        "avg_monthly_income": str(avg_income.quantize(Decimal("0.01"))),
        "months_analyzed": len(look_back),
    }


@app.get("/budgets/{month}/summary")
async def get_budget_summary(
    month: str,
    force: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cache = AiSummaryCacheQueries(db, user_id=current_user.id)
    if not force:
        cached = await cache.get("budget", month)
        if cached is not None:
            return cached

    bq = BudgetQueries(db, user_id=current_user.id)
    aq = AnalyticsQueries(db, user_id=current_user.id)
    rows, stats = await _in_order(
        bq.list_with_spending(month),
        aq.get_month_stats(month),
    )

    budget_items = []
    for row in rows:
        spent = Decimal(row.spent or 0)
        forecast = _compute_forecast(spent, month)
        d = _budget_row_to_dict(row, spent, forecast)
        budget_items.append(
            {
                "name": d["name"],
                "limit": d["amount_limit"],
                "spent": d["spent"],
                "pct_used": d["pct"],
                "severity": d["severity"],
                "forecast": d["forecast"],
            }
        )

    report = {
        "month": month,
        "income": str(stats["income"]),
        "expenses": str(stats["expenses"]),
        "budgets": budget_items,
    }

    try:
        budget_date_from, budget_date_to = _month_date_range(month)
        result, in_tok, out_tok = await asyncio.to_thread(
            report_summarizer.summarize,
            f"Budget — {_format_month_label(month)}",
            report,
            budget_date_from,
            budget_date_to,
            "This summary is for the Budget Performance report. The user is reviewing"
            " how actual spending compares to their set budget limits, and wants"
            " guidance on which categories to watch or adjust.",
        )
    except Exception as e:
        logger.exception("AI summarization failed")
        raise HTTPException(status_code=502, detail=f"AI summarization failed: {e}")

    await cache.set("budget", month, result, in_tok, out_tok)
    await db.commit()
    return result


@app.post("/budgets/batch", status_code=201)
async def create_budgets_batch(
    body: BudgetBatch,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    bq = BudgetQueries(db, user_id=current_user.id)

    existing_rows = await bq.list_with_spending(date.today().strftime("%Y-%m"))
    existing_cat_ids = {
        r.category_id for r in existing_rows if r.category_id is not None
    }
    existing_sub_ids = {
        r.subcategory_id for r in existing_rows if r.subcategory_id is not None
    }

    created = 0
    skipped = 0
    for item in body.items:
        has_cat = item.category_id is not None
        has_sub = item.subcategory_id is not None
        if has_cat == has_sub or item.amount_limit <= 0:
            skipped += 1
            continue
        if has_cat and item.category_id in existing_cat_ids:
            skipped += 1
            continue
        if has_sub and item.subcategory_id in existing_sub_ids:
            skipped += 1
            continue
        await bq.create(item.category_id, item.subcategory_id, item.amount_limit)
        created += 1

    await db.commit()
    return {"created": created, "skipped": skipped}


@app.get("/debug/enrichment-batches")
async def debug_enrichment_batches(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from .query import EnrichmentBatchQueries

    bq = EnrichmentBatchQueries(db, current_user.id)
    return await bq.summary()


@app.get("/debug/ai-summaries")
async def debug_ai_summaries(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from .query import AiSummaryCacheQueries

    cq = AiSummaryCacheQueries(db, current_user.id)
    return await cq.debug_summary()


# ---------------------------------------------------------------------------
# SimpleFIN routes
# ---------------------------------------------------------------------------


class SimplefinConnectRequest(BaseModel):
    setup_token: str


@app.post("/simplefin/connect")
async def simplefin_connect(
    body: SimplefinConnectRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        claim_url = base64.b64decode(body.setup_token).decode("utf-8").strip()
    except Exception:
        raise HTTPException(
            status_code=400, detail="Invalid setup token (not valid Base64)"
        )

    def _claim() -> str:
        import requests as _req  # type: ignore[import-untyped]

        resp = _req.post(claim_url, timeout=30)
        resp.raise_for_status()
        return resp.text.strip()

    try:
        access_url = await asyncio.to_thread(_claim)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to claim access URL: {e}")

    sfq = SimplefinQueries(db, user_id=current_user.id)
    conn = await sfq.upsert_connection(access_url)
    _cancel_all_simplefin_schedules(conn.scheduled_job_id)
    job_id = _schedule_simplefin_sync(
        conn.id, current_user.id, conn.sync_interval_hours
    )
    conn.scheduled_job_id = job_id
    await db.commit()
    return {"connected": True}


@app.get("/simplefin/connection")
async def simplefin_get_connection(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = await SimplefinQueries(db, user_id=current_user.id).get_connection()
    if conn is None:
        return {"connected": False}
    return {
        "connected": True,
        "created_at": conn.created_at.isoformat(),
        "last_synced_at": (
            conn.last_synced_at.isoformat() if conn.last_synced_at else None
        ),
        "sync_interval_hours": conn.sync_interval_hours,
        "auto_sync_enabled": conn.auto_sync_enabled,
        "scheduled_job_id": conn.scheduled_job_id,
        "next_run_at": _get_next_run_at(conn.scheduled_job_id),
    }


class SimplefinUpdateRequest(BaseModel):
    sync_interval_hours: int | None = None
    auto_sync_enabled: bool | None = None


@app.patch("/simplefin/connection")
async def simplefin_update_connection(
    body: SimplefinUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if body.sync_interval_hours is not None and body.sync_interval_hours < 6:
        raise HTTPException(
            status_code=422, detail="sync_interval_hours must be at least 6"
        )
    sfq = SimplefinQueries(db, user_id=current_user.id)
    conn = await sfq.get_connection()
    if conn is None:
        raise HTTPException(status_code=404, detail="No SimpleFIN connection found")

    if body.sync_interval_hours is not None:
        conn.sync_interval_hours = body.sync_interval_hours

    if body.auto_sync_enabled is not None:
        conn.auto_sync_enabled = body.auto_sync_enabled

    _cancel_all_simplefin_schedules(conn.scheduled_job_id)
    if conn.auto_sync_enabled:
        job_id = _schedule_simplefin_sync(
            conn.id, current_user.id, conn.sync_interval_hours
        )
        conn.scheduled_job_id = job_id
    else:
        conn.scheduled_job_id = None

    await db.commit()
    return {
        "sync_interval_hours": conn.sync_interval_hours,
        "auto_sync_enabled": conn.auto_sync_enabled,
        "scheduled_job_id": conn.scheduled_job_id,
        "next_run_at": _get_next_run_at(conn.scheduled_job_id),
    }


@app.delete("/simplefin/connection", status_code=204)
async def simplefin_delete_connection(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    conn = await sfq.get_connection()
    if conn is None:
        raise HTTPException(status_code=404, detail="No SimpleFIN connection found")
    _cancel_all_simplefin_schedules(conn.scheduled_job_id)
    await sfq.delete_connection()
    await db.commit()


@app.post("/simplefin/connection/reset-cursor", status_code=204)
async def simplefin_reset_cursor(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    reset = await sfq.reset_cursor()
    if not reset:
        raise HTTPException(status_code=404, detail="No SimpleFIN connection found")
    await db.commit()


@app.post("/simplefin/sync")
async def simplefin_sync(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    conn = await sfq.get_connection()
    if conn is None:
        raise HTTPException(
            status_code=400, detail="No SimpleFIN connection configured"
        )
    sync = await sfq.create_sync(conn.id, row_count=0)
    await db.commit()
    _enrichment_queue.enqueue(
        run_simplefin_sync_job, sync.id, conn.id, current_user.id, job_timeout=1800
    )
    return {"sync_id": sync.id, "status": "processing"}


@app.post("/simplefin/syncs/{sync_id}/abort")
async def abort_simplefin_sync(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    sync = await sfq.get_sync(sync_id)
    if sync is None or sync.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Sync not found")
    if sync.status != "in-progress":
        raise HTTPException(
            status_code=409,
            detail=f"Cannot abort sync with status '{sync.status}'",
        )
    await sfq.mark_sync_aborted(sync_id)
    await db.commit()
    return {"status": "aborted", "sync_id": sync_id}


@app.get("/simplefin/sync/{sync_id}/progress")
async def simplefin_sync_progress(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    sync = await sfq.get_sync(sync_id)
    if sync is None or sync.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Sync not found")
    return {
        "sync_id": sync.id,
        "row_count": sync.row_count,
        "enriched_rows": sync.enriched_rows,
        "skipped_duplicates": sync.skipped_duplicates,
        "status": sync.status,
        "error_message": sync.error_message,
        "complete": sync.status in ("complete", "failed", "aborted"),
        "aborted": sync.status == "aborted",
    }


@app.post("/simplefin/syncs/{sync_id}/re-enrich")
async def re_enrich_simplefin_sync(
    sync_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    sync = await sfq.get_sync(sync_id)
    if sync is None or sync.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Sync not found")
    if sync.status == "in-progress":
        raise HTTPException(status_code=409, detail="Sync is already being enriched")
    await sfq.reset_for_reenrichment(sync_id)
    await db.commit()
    _enrichment_queue.enqueue(
        run_reenrichment_for_sync_job, sync_id, current_user.id, job_timeout=1800
    )
    return {"status": "processing", "sync_id": sync_id}


@app.post("/simplefin/re-enrich-all")
async def re_enrich_all_simplefin(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    sfq = SimplefinQueries(db, user_id=current_user.id)
    syncs = await sfq.list_syncs(limit=1000)
    if not syncs:
        raise HTTPException(status_code=404, detail="No syncs found")
    if any(s.status == "in-progress" for s in syncs):
        raise HTTPException(status_code=409, detail="A sync is already in progress")
    _enrichment_queue.enqueue(
        run_reenrichment_for_all_simplefin_job, current_user.id, job_timeout=7200
    )
    return {"status": "processing", "sync_count": len(syncs)}


@app.get("/simplefin/accounts")
async def simplefin_accounts(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conn = await SimplefinQueries(db, user_id=current_user.id).get_connection()
    if conn is None:
        raise HTTPException(
            status_code=400, detail="No SimpleFIN connection configured"
        )

    def _fetch() -> dict:
        import requests as _req  # type: ignore[import-untyped]

        resp = _req.get(f"{conn.access_url}/accounts", timeout=30)
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    try:
        data = await asyncio.to_thread(_fetch)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to fetch accounts: {e}")

    aq = AccountQueries(db, user_id=current_user.id)
    accounts_out = []
    for sfin_acct in data.get("accounts", []):
        sfin_id = sfin_acct.get("id", "")
        acct_name = _clean_sfin_string(sfin_acct.get("name", sfin_id)) or sfin_id
        institution = (
            _clean_sfin_string(sfin_acct.get("org", {}).get("name"))
            if sfin_acct.get("org")
            else None
        )
        local = await aq.find_or_create_for_simplefin(sfin_id, acct_name, institution)
        accounts_out.append(
            {
                "sfin_id": sfin_id,
                "name": acct_name,
                "balance": sfin_acct.get("balance"),
                "local_account_id": local.id,
                "local_account_name": local.name,
                "sync_enabled": local.simplefin_sync_enabled,
            }
        )
    await db.commit()
    return {"accounts": accounts_out}


@app.get("/simplefin/syncs")
async def simplefin_list_syncs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    syncs = await SimplefinQueries(db, user_id=current_user.id).list_syncs(limit=20)
    return {
        "items": [
            {
                "id": s.id,
                "synced_at": s.synced_at.isoformat(),
                "row_count": s.row_count,
                "enriched_rows": s.enriched_rows,
                "skipped_duplicates": s.skipped_duplicates,
                "status": s.status,
                "error_message": s.error_message,
            }
            for s in syncs
        ]
    }
