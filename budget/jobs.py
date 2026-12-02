from __future__ import annotations

import asyncio
import hashlib
import json as _json
import logging
import os
import unicodedata
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import anthropic
import requests as _requests  # type: ignore[import-untyped]
from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .ai import ENRICH_BATCH_SIZE, enricher
from .database import AsyncSessionLocal
from .models import (
    SimplefinConnection,
    SimplefinSync,
    Tag,
    Transaction,
    transaction_tags,
)
from .query import (
    AccountQueries,
    AiSummaryCacheQueries,
    AlertQueries,
    CardHolderQueries,
    CategoryQueries,
    CsvImportQueries,
    EnrichmentBatchQueries,
    MerchantQueries,
    SimplefinQueries,
    TransactionQueries,
)

logger = logging.getLogger(__name__)


_SAFE_CATEGORIES = frozenset(
    (
        "Lu",
        "Ll",
        "Lt",
        "Lm",
        "Lo",  # letters (all scripts)
        "Nd",
        "Nl",
        "No",  # numbers
        "Pc",
        "Pd",
        "Pe",
        "Pf",
        "Pi",
        "Po",
        "Ps",  # punctuation
        "Zs",  # space separators
        "Sc",  # currency symbols ($, €, £, …)
    )
)
_SO_ALLOWLIST = {"\u00a9", "\u00ae", "\u2122"}  # ©, ®, ™


async def _apply_enrichment_to_tx(
    tx: Transaction,
    r: dict,
    mq: MerchantQueries,
    cq: CategoryQueries,
    merchant_cache: dict,
    category_cache: dict,
    subcategory_cache: dict,
) -> None:
    """Apply a single enrichment result dict to a Transaction ORM object."""
    mname = r.get("merchant_name")
    if mname:
        mid, _ = await mq.find_or_create_for_enrichment(
            mname, r.get("merchant_location"), merchant_cache, r.get("merchant_website")
        )
        tx.merchant_id = mid
    else:
        tx.merchant_id = None

    cname, scname = r.get("category"), r.get("subcategory")
    if cname and scname:
        cid = await cq.find_or_create_for_enrichment(cname, category_cache)
        tx.subcategory_id = await cq.find_or_create_subcategory_for_enrichment(
            cid, scname, subcategory_cache, r.get("need_want")
        )
    else:
        tx.subcategory_id = None

    if r.get("description"):
        tx.description = r["description"]
    tx.is_recurring = r.get("is_recurring", False)
    tx.confidence_score = r.get("confidence_score")
    tx.suspicious_score = r.get("suspicious_score")
    tx.suspicious_reason = r.get("suspicious_reason")


def _format_errlist(errlist: list[dict]) -> str:
    parts = []
    for e in errlist:
        code = e.get("code", "")
        msg = e.get("msg", "")
        suffix = ""
        if e.get("account_id"):
            suffix = f" (account {e['account_id']})"
        elif e.get("conn_id"):
            suffix = f" (connection {e['conn_id']})"
        parts.append(f"[{code}] {msg}{suffix}" if code else msg + suffix)
    return "; ".join(parts)


def _clean_sfin_string(s: str | None) -> str | None:
    """Keep only letters, numbers, punctuation, spaces, currency symbols, and ©/®/™.
    Normalises to NFC first so composed and decomposed forms are treated the same.
    Strips everything else — control chars, format chars, decorative/geometric symbols,
    private-use, surrogates, combining marks not merged by NFC, etc."""
    if not s:
        return s
    s = unicodedata.normalize("NFC", s)
    cleaned = "".join(
        ch
        for ch in s
        if unicodedata.category(ch) in _SAFE_CATEGORIES or ch in _SO_ALLOWLIST
    )
    return " ".join(cleaned.split()) or None


def _parse_mmdd_date(mmdd: str, reference: date) -> date | None:
    """Parse a MM/DD string extracted from a transaction description.

    Uses the reference date's year, falling back to the prior year when the
    resulting date would be more than 30 days in the future (e.g. a December
    transaction that posts in January).
    """
    try:
        parts = mmdd.strip().split("/")
        if len(parts) != 2:
            return None
        month, day = int(parts[0]), int(parts[1])
        candidate = date(reference.year, month, day)
        if (candidate - reference).days > 30:
            candidate = date(reference.year - 1, month, day)
        return candidate
    except (ValueError, OverflowError):
        return None


def _setup_worker_logging() -> None:
    """Configure logging for the RQ worker entry points.

    logging.basicConfig is a no-op if handlers are already attached to the
    root logger (which RQ does before importing job modules).  Calling it here
    — inside the sync entry points — ensures it runs after the module is
    imported and still sets up a StreamHandler when none is present.  Setting
    the 'budget' logger level explicitly guarantees INFO messages are emitted
    even when the root logger's effective level is WARNING.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    logging.getLogger("budget").setLevel(logging.INFO)


DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%B %d, %Y"]


def parse_date(value: str) -> date:
    value = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date format: {value!r}")


def parse_amount(value: str) -> Decimal:
    cleaned = value.strip().lstrip("$").replace(",", "").replace(" ", "")
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    return Decimal(cleaned)


def _make_fingerprint(
    account_id: int,
    date_val: date,
    amount_val: Decimal,
    raw_desc: str | None,
) -> str:
    """Return a 16-char hex fingerprint for a transaction row.

    Stable across imports: re-importing an overlapping CSV silently skips
    already-present rows.  Identical rows within the same import collapse to
    one transaction; use the Duplicates page to review and exclude extras.
    """
    desc = (raw_desc or "").strip().lower()
    base = f"{account_id}:{date_val}:{amount_val}:{desc}"
    return hashlib.sha256(base.encode()).hexdigest()[:16]


async def _run_enrichment(
    enrich_input: list[dict],
    rows: list[dict],
    date_col: str,
    amount_col: str,
    desc_col: str | None,
    account_id: int,
    csv_import_id: int,
    account_type: str | None = None,
    user_id: int | None = None,
) -> None:
    logger.info(
        "Background enrichment starting for csv_import_id=%d (%d rows)",
        csv_import_id,
        len(rows),
    )

    batches = [
        enrich_input[i : i + ENRICH_BATCH_SIZE]
        for i in range(0, len(enrich_input), ENRICH_BATCH_SIZE)
    ]
    sem = asyncio.Semaphore(3)

    # Pre-count rows whose fingerprints already exist in the DB (duplicates)
    fp_list: list[str] = []
    for row in rows:
        try:
            d = parse_date(row[date_col])
            a = parse_amount(row[amount_col])
            if account_type == "Credit Card":
                a = -a
            raw = row[desc_col].strip() if desc_col else None
            fp_list.append(_make_fingerprint(account_id, d, a, raw))
        except (ValueError, InvalidOperation) as e:
            logger.debug("Row %d unparseable for fingerprint: %s", rows.index(row), e)
    if fp_list:
        async with AsyncSessionLocal() as db:
            dup_count = (
                await db.scalar(
                    select(func.count())
                    .select_from(Transaction)
                    .where(
                        Transaction.user_id == user_id,
                        Transaction.fingerprint.in_(fp_list),
                    )
                )
                or 0
            )
            await CsvImportQueries(db).set_skipped_duplicates(csv_import_id, dup_count)
            await db.commit()

    async def fetch_batch(batch, batch_num):
        async with AsyncSessionLocal() as db:
            eb = await EnrichmentBatchQueries(db).create(
                batch_num, len(batch), csv_import_id=csv_import_id
            )
            batch_id = eb.id
            await db.commit()

        for attempt in range(1, 4):  # attempts 1, 2, 3
            async with sem:
                try:
                    results, input_tok, output_tok = await asyncio.to_thread(
                        enricher._enrich_batch, batch, batch_num
                    )
                    async with AsyncSessionLocal() as db:
                        await EnrichmentBatchQueries(db).complete(
                            batch_id, input_tok, output_tok
                        )
                        await db.commit()
                    return results
                except (
                    anthropic.APIError,
                    anthropic.APIConnectionError,
                    anthropic.APITimeoutError,
                    ValueError,
                    Exception,
                ) as exc:
                    if attempt == 3:
                        async with AsyncSessionLocal() as db:
                            await EnrichmentBatchQueries(db).fail(batch_id)
                            await db.commit()
                        raise
                    logger.warning(
                        "Batch %d attempt %d/%d failed (%s: %s) for csv_import_id=%d, retrying…",
                        batch_num,
                        attempt,
                        3,
                        type(exc).__name__,
                        exc,
                        csv_import_id,
                    )
            await asyncio.sleep(2**attempt)  # 2s, 4s between retries (outside sem)

    tasks = [
        asyncio.create_task(fetch_batch(batch, i)) for i, batch in enumerate(batches)
    ]

    async with AsyncSessionLocal() as db:
        mq = MerchantQueries(db, user_id=user_id)
        cq = CategoryQueries(db, user_id=user_id)
        chq = CardHolderQueries(db, user_id=user_id)
        csq = CsvImportQueries(db, user_id=user_id)
        merchant_cache: dict[str, tuple[int, bool]] = (
            {}
        )  # "name|||location" → (id, is_new)
        category_cache: dict[str, int] = {}
        subcategory_cache: dict[tuple, int] = {}
        cardholder_cache: dict[str, int] = {}
        new_merchant_ids: set[int] = set()

        for coro in asyncio.as_completed(tasks):
            try:
                batch_results = await coro
            except Exception:
                logger.exception("A batch failed for csv_import_id=%d", csv_import_id)
                continue

            attempted = len(batch_results)
            batch_tx_ids: list[int] = []

            for r in batch_results:
                i = r["index"]
                row = rows[i]

                try:
                    date_val = parse_date(row[date_col])
                    amount_val = parse_amount(row[amount_col])
                    if account_type == "Credit Card":
                        amount_val = -amount_val
                except (ValueError, InvalidOperation) as e:
                    logger.warning(
                        "csv_import_id=%d row %d parse error: %s", csv_import_id, i, e
                    )
                    continue

                mname = r.get("merchant_name")
                mlocation = r.get("merchant_location")
                mwebsite = r.get("merchant_website")
                cname = r.get("category")
                need_want = r.get("need_want")
                scname = r.get("subcategory")
                cn = r.get("card_number")

                merchant_id = None
                if mname:
                    merchant_id, is_new = await mq.find_or_create_for_enrichment(
                        mname, mlocation, merchant_cache, mwebsite
                    )
                    if is_new:
                        new_merchant_ids.add(merchant_id)

                category_id = None
                if cname:
                    category_id = await cq.find_or_create_for_enrichment(
                        cname, category_cache
                    )

                subcategory_id = None
                if cname and scname:
                    assert category_id is not None
                    subcategory_id = await cq.find_or_create_subcategory_for_enrichment(
                        category_id, scname, subcategory_cache, need_want
                    )

                cardholder_id = None
                if cn:
                    cardholder_id = await chq.find_or_create_for_enrichment(
                        cn, cardholder_cache
                    )

                raw_description = row[desc_col].strip() if desc_col else None
                description = r.get("description") or raw_description or ""
                is_recurring = r.get("is_recurring", False)
                is_refund = r.get("is_refund", False)
                is_international = r.get("is_international", False)
                payment_channel = r.get("payment_channel")
                confidence_score = r.get("confidence_score")
                suspicious_score = r.get("suspicious_score")
                suspicious_reason = r.get("suspicious_reason")
                tag_names = [
                    t.strip().lower()
                    for t in (r.get("suggested_tags") or [])
                    if t.strip()
                ]
                fp = _make_fingerprint(
                    account_id, date_val, amount_val, raw_description
                )
                stmt = sqlite_insert(Transaction).values(
                    account_id=account_id,
                    csv_import_id=csv_import_id,
                    date=date_val,
                    description=description,
                    raw_description=raw_description,
                    amount=amount_val,
                    merchant_id=merchant_id,
                    subcategory_id=subcategory_id,
                    cardholder_id=cardholder_id,
                    is_recurring=is_recurring,
                    is_refund=is_refund,
                    is_international=is_international,
                    payment_channel=payment_channel,
                    confidence_score=confidence_score,
                    suspicious_score=suspicious_score,
                    suspicious_reason=suspicious_reason,
                    fingerprint=fp,
                    user_id=user_id,
                )
                upsert_stmt = stmt.on_conflict_do_update(
                    index_elements=["user_id", "fingerprint"],
                    set_={
                        "description": stmt.excluded.description,
                        "merchant_id": stmt.excluded.merchant_id,
                        "subcategory_id": stmt.excluded.subcategory_id,
                        "cardholder_id": stmt.excluded.cardholder_id,
                        "is_recurring": stmt.excluded.is_recurring,
                        "is_refund": stmt.excluded.is_refund,
                        "is_international": stmt.excluded.is_international,
                        "payment_channel": stmt.excluded.payment_channel,
                        "csv_import_id": stmt.excluded.csv_import_id,
                        "confidence_score": stmt.excluded.confidence_score,
                        "suspicious_score": stmt.excluded.suspicious_score,
                        "suspicious_reason": stmt.excluded.suspicious_reason,
                    },
                ).returning(Transaction.id)
                result = await db.execute(upsert_stmt)
                tx_id = result.scalar_one()
                batch_tx_ids.append(tx_id)
                for tag_name in tag_names:
                    tag = await db.scalar(
                        select(Tag).where(Tag.user_id == user_id, Tag.name == tag_name)
                    )
                    if not tag:
                        tag = Tag(user_id=user_id, name=tag_name)
                        db.add(tag)
                        await db.flush()
                    await db.execute(
                        sqlite_insert(transaction_tags)
                        .values(transaction_id=tx_id, tag_id=tag.id)
                        .on_conflict_do_nothing()
                    )

            await db.commit()

            await csq.increment_enriched(csv_import_id, attempted)
            await db.commit()

            # Run anomaly alert detection for this batch
            if batch_tx_ids and user_id is not None:
                async with AsyncSessionLocal() as alert_db:
                    aq = AlertQueries(alert_db, user_id=user_id)
                    await aq.detect_for_transactions(batch_tx_ids)
                    await alert_db.commit()

            # Check for abort between batches
            async with AsyncSessionLocal() as abort_check:
                imp_check = await CsvImportQueries(abort_check).get_by_id(csv_import_id)
                if imp_check and imp_check.status == "aborted":
                    for t in tasks:
                        if not t.done():
                            t.cancel()
                    logger.info(
                        "Background enrichment aborted for csv_import_id=%d",
                        csv_import_id,
                    )
                    return  # Do NOT mark complete

    if user_id is not None:
        async with AsyncSessionLocal() as db:
            tq = TransactionQueries(db, user_id=user_id)
            await tq.match_transfers()
            await db.commit()

    async with AsyncSessionLocal() as db:
        csq = CsvImportQueries(db)
        await csq.mark_complete(csv_import_id)
        await db.commit()

    if user_id is not None:
        async with AsyncSessionLocal() as db:
            await AiSummaryCacheQueries(db, user_id=user_id).invalidate_all()
            await db.commit()

    _enqueue_places_jobs(new_merchant_ids, user_id)
    logger.info("Background enrichment complete for csv_import_id=%d", csv_import_id)


async def _run_reenrichment_for_import(
    csv_import_id: int, user_id: int | None = None
) -> None:
    logger.info("Re-enrichment starting for csv_import_id=%d", csv_import_id)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(
                Transaction.id,
                Transaction.raw_description,
                Transaction.amount,
                Transaction.date,
            ).where(
                Transaction.csv_import_id == csv_import_id,
                Transaction.raw_description.isnot(None),
            )
        )
        rows = result.all()

    if not rows:
        async with AsyncSessionLocal() as db:
            await CsvImportQueries(db).mark_complete(csv_import_id)
            await db.commit()
        return

    enrich_input = [
        {
            "index": i,
            "description": r.raw_description,
            "amount": str(r.amount),
            "date": str(r.date),
        }
        for i, r in enumerate(rows)
    ]
    tx_ids = [r.id for r in rows]

    batches = [
        enrich_input[i : i + ENRICH_BATCH_SIZE]
        for i in range(0, len(enrich_input), ENRICH_BATCH_SIZE)
    ]
    sem = asyncio.Semaphore(3)

    async def fetch_batch(batch, batch_num):
        async with AsyncSessionLocal() as db:
            eb = await EnrichmentBatchQueries(db).create(
                batch_num, len(batch), csv_import_id=csv_import_id
            )
            batch_id = eb.id
            await db.commit()

        for attempt in range(1, 4):
            async with sem:
                try:
                    results, input_tok, output_tok = await asyncio.to_thread(
                        enricher._enrich_batch, batch, batch_num
                    )
                    async with AsyncSessionLocal() as db:
                        await EnrichmentBatchQueries(db).complete(
                            batch_id, input_tok, output_tok
                        )
                        await db.commit()
                    return results
                except (
                    anthropic.APIError,
                    anthropic.APIConnectionError,
                    anthropic.APITimeoutError,
                    ValueError,
                    Exception,
                ) as exc:
                    if attempt == 3:
                        async with AsyncSessionLocal() as db:
                            await EnrichmentBatchQueries(db).fail(batch_id)
                            await db.commit()
                        raise
                    logger.warning(
                        "Re-enrich batch %d attempt %d/%d failed (%s: %s) for csv_import_id=%d, retrying…",
                        batch_num,
                        attempt,
                        3,
                        type(exc).__name__,
                        exc,
                        csv_import_id,
                    )
            await asyncio.sleep(2**attempt)

    tasks = [
        asyncio.create_task(fetch_batch(batch, i)) for i, batch in enumerate(batches)
    ]

    async with AsyncSessionLocal() as db:
        mq = MerchantQueries(db, user_id=user_id)
        cq = CategoryQueries(db, user_id=user_id)
        chq = CardHolderQueries(db, user_id=user_id)
        csq = CsvImportQueries(db, user_id=user_id)
        merchant_cache: dict[str, tuple[int, bool]] = (
            {}
        )  # "name|||location" → (id, is_new)
        category_cache: dict[str, int] = {}
        subcategory_cache: dict[tuple, int] = {}
        cardholder_cache: dict[str, int] = {}

        for coro in asyncio.as_completed(tasks):
            try:
                batch_results = await coro
            except Exception:
                logger.exception(
                    "Re-enrich batch failed for csv_import_id=%d", csv_import_id
                )
                continue

            reenrich_batch_tx_ids: list[int] = []
            for r in batch_results:
                tx = await db.get(Transaction, tx_ids[r["index"]])
                if tx is None:
                    continue

                await _apply_enrichment_to_tx(
                    tx, r, mq, cq, merchant_cache, category_cache, subcategory_cache
                )
                cn = r.get("card_number")
                if cn:
                    tx.cardholder_id = await chq.find_or_create_for_enrichment(
                        cn, cardholder_cache
                    )
                else:
                    tx.cardholder_id = None
                reenrich_batch_tx_ids.append(tx.id)

            await db.commit()
            await csq.increment_enriched(csv_import_id, len(batch_results))
            await db.commit()

            # Run anomaly alert detection for this batch
            if reenrich_batch_tx_ids and user_id is not None:
                async with AsyncSessionLocal() as alert_db:
                    aq = AlertQueries(alert_db, user_id=user_id)
                    await aq.detect_for_transactions(reenrich_batch_tx_ids)
                    await alert_db.commit()

            # Check for abort between batches
            async with AsyncSessionLocal() as abort_check:
                imp_check = await CsvImportQueries(abort_check).get_by_id(csv_import_id)
                if imp_check and imp_check.status == "aborted":
                    for t in tasks:
                        if not t.done():
                            t.cancel()
                    logger.info(
                        "Re-enrichment aborted for csv_import_id=%d", csv_import_id
                    )
                    return  # Do NOT mark complete

    async with AsyncSessionLocal() as db:
        await CsvImportQueries(db).mark_complete(csv_import_id)
        await db.commit()

    logger.info("Re-enrichment complete for csv_import_id=%d", csv_import_id)


async def _run_reenrichment_for_sync(sync_id: int, user_id: int | None = None) -> None:
    logger.info("Re-enrichment starting for simplefin_sync_id=%d", sync_id)

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(
                Transaction.id,
                Transaction.raw_description,
                Transaction.amount,
                Transaction.date,
            ).where(
                Transaction.simplefin_sync_id == sync_id,
                Transaction.raw_description.isnot(None),
            )
        )
        rows = result.all()

    if not rows:
        async with AsyncSessionLocal() as db:
            await SimplefinQueries(db).mark_sync_complete(sync_id)
            await db.commit()
        return

    enrich_input = [
        {
            "index": i,
            "description": r.raw_description,
            "amount": str(r.amount),
            "date": str(r.date),
        }
        for i, r in enumerate(rows)
    ]
    tx_ids = [r.id for r in rows]

    batches = [
        enrich_input[i : i + ENRICH_BATCH_SIZE]
        for i in range(0, len(enrich_input), ENRICH_BATCH_SIZE)
    ]
    sem = asyncio.Semaphore(3)

    async def fetch_batch(batch, batch_num):
        async with AsyncSessionLocal() as db:
            eb = await EnrichmentBatchQueries(db).create(
                batch_num, len(batch), simplefin_sync_id=sync_id
            )
            batch_id = eb.id
            await db.commit()

        for attempt in range(1, 4):
            async with sem:
                try:
                    results, input_tok, output_tok = await asyncio.to_thread(
                        enricher._enrich_batch, batch, batch_num
                    )
                    async with AsyncSessionLocal() as db:
                        await EnrichmentBatchQueries(db).complete(
                            batch_id, input_tok, output_tok
                        )
                        await db.commit()
                    return results
                except (
                    anthropic.APIError,
                    anthropic.APIConnectionError,
                    anthropic.APITimeoutError,
                    ValueError,
                    Exception,
                ) as exc:
                    if attempt == 3:
                        async with AsyncSessionLocal() as db:
                            await EnrichmentBatchQueries(db).fail(batch_id)
                            await db.commit()
                        raise
                    logger.warning(
                        "Re-enrich sync batch %d attempt %d/%d failed (%s: %s) for sync_id=%d, retrying…",
                        batch_num,
                        attempt,
                        3,
                        type(exc).__name__,
                        exc,
                        sync_id,
                    )
            await asyncio.sleep(2**attempt)

    tasks = [
        asyncio.create_task(fetch_batch(batch, i)) for i, batch in enumerate(batches)
    ]

    async with AsyncSessionLocal() as db:
        mq = MerchantQueries(db, user_id=user_id)
        cq = CategoryQueries(db, user_id=user_id)
        sfq = SimplefinQueries(db, user_id=user_id)
        merchant_cache: dict[str, tuple[int, bool]] = (
            {}
        )  # "name|||location" → (id, is_new)
        category_cache: dict[str, int] = {}
        subcategory_cache: dict[tuple, int] = {}

        for coro in asyncio.as_completed(tasks):
            try:
                batch_results = await coro
            except Exception:
                logger.exception("Re-enrich sync batch failed for sync_id=%d", sync_id)
                continue

            for r in batch_results:
                tx = await db.get(Transaction, tx_ids[r["index"]])
                if tx is None:
                    continue

                await _apply_enrichment_to_tx(
                    tx, r, mq, cq, merchant_cache, category_cache, subcategory_cache
                )
                actual_date_str = r.get("actual_date")
                if actual_date_str:
                    parsed_date = _parse_mmdd_date(actual_date_str, tx.date)
                    if parsed_date is not None:
                        tx.date = parsed_date

            await db.commit()
            await sfq.increment_sync_enriched(sync_id, len(batch_results))
            await db.commit()

    async with AsyncSessionLocal() as db:
        await SimplefinQueries(db).mark_sync_complete(sync_id)
        await db.commit()

    if user_id is not None:
        async with AsyncSessionLocal() as db:
            await AiSummaryCacheQueries(db, user_id=user_id).invalidate_all()
            await db.commit()

    logger.info("Re-enrichment complete for simplefin_sync_id=%d", sync_id)


def run_reenrichment_for_sync_job(sync_id: int, user_id: int | None = None) -> None:
    _setup_worker_logging()
    logger.info("run_reenrichment_for_sync_job starting for sync_id=%d", sync_id)
    try:
        asyncio.run(_run_reenrichment_for_sync(sync_id, user_id))
    except Exception:
        logger.exception("run_reenrichment_for_sync_job failed for sync_id=%d", sync_id)
        raise


async def _run_reenrichment_for_all_simplefin(user_id: int) -> None:
    logger.info("Re-enrichment-all starting for user_id=%d", user_id)
    async with AsyncSessionLocal() as db:
        syncs = await SimplefinQueries(db, user_id=user_id).list_syncs(limit=1000)
        sync_ids = [s.id for s in syncs]

    for sync_id in sync_ids:
        async with AsyncSessionLocal() as db:
            await SimplefinQueries(db).reset_for_reenrichment(sync_id)
            await db.commit()
        await _run_reenrichment_for_sync(sync_id, user_id)

    logger.info("Re-enrichment-all complete for user_id=%d", user_id)


def run_reenrichment_for_all_simplefin_job(user_id: int) -> None:
    _setup_worker_logging()
    logger.info(
        "run_reenrichment_for_all_simplefin_job starting for user_id=%d", user_id
    )
    try:
        asyncio.run(_run_reenrichment_for_all_simplefin(user_id))
    except Exception:
        logger.exception(
            "run_reenrichment_for_all_simplefin_job failed for user_id=%d", user_id
        )
        raise


def run_enrichment_job(
    enrich_input: list[dict],
    rows: list[dict],
    date_col: str,
    amount_col: str,
    desc_col: str | None,
    account_id: int,
    csv_import_id: int,
    account_type: str | None = None,
    user_id: int | None = None,
) -> None:
    _setup_worker_logging()
    logger.info("run_enrichment_job starting for csv_import_id=%d", csv_import_id)
    try:
        asyncio.run(
            _run_enrichment(
                enrich_input=enrich_input,
                rows=rows,
                date_col=date_col,
                amount_col=amount_col,
                desc_col=desc_col,
                account_id=account_id,
                csv_import_id=csv_import_id,
                account_type=account_type,
                user_id=user_id,
            )
        )
    except Exception:
        logger.exception(
            "run_enrichment_job failed for csv_import_id=%d", csv_import_id
        )
        raise


def run_reenrichment_job(csv_import_id: int, user_id: int | None = None) -> None:
    _setup_worker_logging()
    logger.info("run_reenrichment_job starting for csv_import_id=%d", csv_import_id)
    try:
        asyncio.run(_run_reenrichment_for_import(csv_import_id, user_id))
    except Exception:
        logger.exception(
            "run_reenrichment_job failed for csv_import_id=%d", csv_import_id
        )
        raise


async def _run_simplefin_sync(
    sync_id: int, connection_id: int, user_id: int | None = None
) -> None:
    logger.info("SimpleFIN sync starting for sync_id=%d", sync_id)

    # Fetch access URL
    async with AsyncSessionLocal() as db:
        conn = await db.get(SimplefinConnection, connection_id)
        if conn is None:
            logger.error("SimpleFIN connection %d not found", connection_id)
            return
        access_url = conn.access_url
        if conn.last_cursor is not None:
            start_date = conn.last_cursor
        else:
            # First sync: request last 6 months of history
            six_months_ago = datetime.now(timezone.utc) - timedelta(days=183)
            start_date = int(six_months_ago.timestamp())

    # Build request URL
    accounts_url = f"{access_url}/accounts"
    params: dict[str, str] = {"start-date": str(start_date), "pending": "1"}

    # Redact credentials from the URL for logging (access URLs contain a token in the path)
    try:
        _parsed = urlparse(accounts_url)
        _host = _parsed.hostname or _parsed.netloc
        _safe_url = f"{_parsed.scheme}://***@{_host}{_parsed.path}"
    except Exception:
        _safe_url = "<redacted>"
    logger.info(
        "SimpleFIN HTTP request: GET %s params=%s (sync_id=%d)",
        _safe_url,
        params or "(none)",
        sync_id,
    )

    def _fetch() -> dict:
        resp = _requests.get(accounts_url, params=params, timeout=30)
        logger.info(
            "SimpleFIN HTTP response: status=%d (sync_id=%d)",
            resp.status_code,
            sync_id,
        )
        resp.raise_for_status()
        body = resp.json()
        logger.debug(
            "SimpleFIN HTTP response body (sync_id=%d): %s",
            sync_id,
            body,
        )
        return body  # type: ignore[no-any-return]

    try:
        data = await asyncio.to_thread(_fetch)
    except Exception as exc:
        logger.exception("SimpleFIN HTTP fetch failed for sync_id=%d", sync_id)
        async with AsyncSessionLocal() as db:
            await SimplefinQueries(db, user_id=user_id).mark_sync_failed(
                sync_id, error_message=str(exc)
            )
            await db.commit()
        return

    sfin_accounts = data.get("accounts", [])
    logger.info(
        "SimpleFIN returned %d account(s) for sync_id=%d (start-date=%s)",
        len(sfin_accounts),
        sync_id,
        params.get("start-date", "none"),
    )

    # Process errlist from AccountSet
    errlist = data.get("errlist", [])
    sync_warning: str | None = None
    if errlist:
        formatted = _format_errlist(errlist)
        logger.warning("SimpleFIN errlist for sync_id=%d: %s", sync_id, formatted)
        fatal = any(e.get("code", "").startswith("gen.") for e in errlist)
        if fatal:
            async with AsyncSessionLocal() as db:
                await SimplefinQueries(db, user_id=user_id).mark_sync_failed(
                    sync_id, error_message=formatted
                )
                await db.commit()
            return
        sync_warning = formatted

    # Map/create local accounts and collect all transactions
    all_transactions: list[tuple[int, dict, bool]] = (
        []
    )  # (account_id, tx_dict, is_pending)
    async with AsyncSessionLocal() as db:
        aq = AccountQueries(db, user_id=user_id)
        for sfin_acct in sfin_accounts:
            sfin_id = sfin_acct.get("id", "")
            acct_name = _clean_sfin_string(sfin_acct.get("name", sfin_id)) or sfin_id
            institution = (
                _clean_sfin_string(sfin_acct.get("org", {}).get("name"))
                if sfin_acct.get("org")
                else None
            )
            account_raw = {
                k: v
                for k, v in sfin_acct.items()
                if k not in ("transactions", "pending")
            }
            account = await aq.find_or_create_for_simplefin(
                sfin_id, acct_name, institution, raw_json=_json.dumps(account_raw)
            )
            tx_list = sfin_acct.get("transactions", [])
            pending_list = sfin_acct.get("pending", [])
            if not account.simplefin_sync_enabled:
                logger.info(
                    "  account %r (%s): sync disabled, skipping %d posted + %d pending",
                    acct_name,
                    sfin_id,
                    len(tx_list),
                    len(pending_list),
                )
                continue
            logger.info(
                "  account %r (%s): %d posted + %d pending transaction(s)",
                acct_name,
                sfin_id,
                len(tx_list),
                len(pending_list),
            )
            for tx in tx_list:
                all_transactions.append(
                    (account.id, tx, bool(tx.get("pending", False)))
                )
            for tx in pending_list:
                all_transactions.append((account.id, tx, True))
        await db.commit()

    total_tx_count = len(all_transactions)

    # Update sync row_count
    async with AsyncSessionLocal() as db:
        await db.execute(
            sa_update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(row_count=total_tx_count)
        )
        await db.commit()

    if not all_transactions:
        async with AsyncSessionLocal() as db:
            sfq = SimplefinQueries(db, user_id=user_id)
            # Don't advance the cursor — SimpleFIN returned nothing for this range,
            # so keep last_cursor unchanged to avoid skipping history on next sync.
            # Only update last_synced_at.
            await db.execute(
                sa_update(SimplefinConnection)
                .where(SimplefinConnection.id == connection_id)
                .values(last_synced_at=datetime.utcnow())
            )
            await sfq.mark_sync_complete(sync_id, error_message=sync_warning)
            await db.commit()
        logger.info("SimpleFIN sync complete (no transactions) for sync_id=%d", sync_id)
        return

    # Flip pending→posted: any transaction that was stored as pending but now
    # appears in the posted list should be marked as no longer pending.
    posted_ext_ids = [
        tx.get("id")
        for _, tx, is_pending in all_transactions
        if not is_pending and tx.get("id")
    ]
    if posted_ext_ids:
        async with AsyncSessionLocal() as db:
            await db.execute(
                sa_update(Transaction)
                .where(
                    Transaction.user_id == user_id,
                    Transaction.external_id.in_(posted_ext_ids),
                    Transaction.is_pending == True,  # noqa: E712
                )
                .values(is_pending=False)
            )
            await db.commit()

    # Bulk dedup: fetch existing transactions by external_id for update logic
    all_sfin_ids = [tx.get("id") for _, tx, _ in all_transactions if tx.get("id")]
    existing_by_ext_id: dict[str, tuple[int, str | None]] = (
        {}
    )  # ext_id -> (tx_id, raw_description)
    if all_sfin_ids:
        async with AsyncSessionLocal() as db:
            rows = (
                await db.execute(
                    select(
                        Transaction.id,
                        Transaction.external_id,
                        Transaction.raw_description,
                    ).where(
                        Transaction.user_id == user_id,
                        Transaction.external_id.in_(all_sfin_ids),
                    )
                )
            ).all()
            existing_by_ext_id = {
                r.external_id: (r.id, r.raw_description) for r in rows
            }

    new_transactions = [
        (acct_id, tx, is_pending)
        for acct_id, tx, is_pending in all_transactions
        if tx.get("id") not in existing_by_ext_id
    ]
    duplicate_transactions = [
        (acct_id, tx, is_pending)
        for acct_id, tx, is_pending in all_transactions
        if tx.get("id") in existing_by_ext_id
    ]

    # Split duplicates: those needing re-enrichment (description changed) vs metadata-only
    dup_need_reenrich: list[tuple] = []
    dup_json_only: list[tuple] = []
    for acct_id, tx, is_pending in duplicate_transactions:
        ext_id = str(tx["id"])
        tx_id, old_raw_desc = existing_by_ext_id[ext_id]
        new_raw_desc = _clean_sfin_string(
            tx.get("description") or tx.get("id", "")
        ) or tx.get("id", "")
        new_raw_json = _json.dumps(tx)
        if new_raw_desc != (old_raw_desc or ""):
            dup_need_reenrich.append(
                (acct_id, tx, is_pending, tx_id, new_raw_desc, new_raw_json)
            )
        else:
            dup_json_only.append((tx_id, new_raw_json, is_pending))

    # Bulk-update metadata-only duplicates (description unchanged — no re-enrichment)
    if dup_json_only:
        async with AsyncSessionLocal() as db:
            for tx_id, new_raw_json, is_pending in dup_json_only:
                await db.execute(
                    sa_update(Transaction)
                    .where(Transaction.id == tx_id)
                    .values(
                        simplefin_raw_json=new_raw_json,
                        is_pending=is_pending,
                        simplefin_sync_id=sync_id,
                    )
                )
            await db.commit()

    async with AsyncSessionLocal() as db:
        sfq = SimplefinQueries(db, user_id=user_id)
        await sfq.set_sync_skipped(sync_id, len(dup_json_only))
        await db.commit()

    # Build enrich_input list
    enrich_input = []
    for i, (acct_id, tx, is_pending) in enumerate(new_transactions):
        desc = _clean_sfin_string(tx.get("description") or tx.get("id", "")) or tx.get(
            "id", ""
        )
        amount = str(tx.get("amount", "0"))
        posted = tx.get("posted", 0)
        tx_date_str = (
            datetime.utcfromtimestamp(posted).strftime("%Y-%m-%d")
            if posted
            else "1970-01-01"
        )
        enrich_input.append(
            {"index": i, "description": desc, "amount": amount, "date": tx_date_str}
        )

    batches = [
        enrich_input[i : i + ENRICH_BATCH_SIZE]
        for i in range(0, len(enrich_input), ENRICH_BATCH_SIZE)
    ]
    sem = asyncio.Semaphore(3)

    async def fetch_batch(
        batch: list[dict], batch_num: int
    ) -> tuple[int, list[dict], int, int]:
        for attempt in range(1, 4):
            async with sem:
                try:
                    results, in_tok, out_tok = await asyncio.to_thread(
                        enricher._enrich_batch, batch, batch_num
                    )
                    return batch_num, results, in_tok, out_tok  # type: ignore[return-value]
                except Exception:
                    if attempt == 3:
                        logger.warning(
                            "SimpleFIN enrich batch %d failed",
                            batch_num,
                            exc_info=True,
                        )
                        return batch_num, [], 0, 0
                    logger.warning(
                        "SimpleFIN enrich batch %d attempt %d failed, retrying…",
                        batch_num,
                        attempt,
                        exc_info=True,
                    )
            await asyncio.sleep(2**attempt)
        return batch_num, [], 0, 0

    tasks = [
        asyncio.create_task(fetch_batch(batch, i)) for i, batch in enumerate(batches)
    ]

    # Re-enrich duplicates whose raw_description changed
    if dup_need_reenrich:
        dup_enrich_input = []
        for i, (
            acct_id,
            tx,
            is_pending,
            tx_id,
            new_raw_desc,
            new_raw_json,
        ) in enumerate(dup_need_reenrich):
            posted = tx.get("posted", 0) or 0
            tx_date_str = (
                datetime.utcfromtimestamp(posted).strftime("%Y-%m-%d")
                if posted
                else "1970-01-01"
            )
            dup_enrich_input.append(
                {
                    "index": i,
                    "description": new_raw_desc,
                    "amount": str(tx.get("amount", "0")),
                    "date": tx_date_str,
                }
            )

        dup_batches = [
            dup_enrich_input[i : i + ENRICH_BATCH_SIZE]
            for i in range(0, len(dup_enrich_input), ENRICH_BATCH_SIZE)
        ]
        dup_tasks = [
            asyncio.create_task(fetch_batch(batch, i))
            for i, batch in enumerate(dup_batches)
        ]

        async with AsyncSessionLocal() as db:
            mq = MerchantQueries(db, user_id=user_id)
            cq = CategoryQueries(db, user_id=user_id)
            chq = CardHolderQueries(db, user_id=user_id)
            sfq = SimplefinQueries(db, user_id=user_id)
            dup_merchant_cache: dict[str, tuple[int, bool]] = (
                {}
            )  # "name|||location" → (id, is_new)
            dup_category_cache: dict[str, int] = {}
            dup_subcategory_cache: dict[tuple, int] = {}
            dup_cardholder_cache: dict[str, int] = {}

            for coro in asyncio.as_completed(dup_tasks):
                try:
                    _, batch_results, _in_tok, _out_tok = await coro
                except Exception:
                    logger.exception(
                        "A SimpleFIN dup re-enrich batch failed for sync_id=%d", sync_id
                    )
                    continue

                for r in batch_results:
                    idx = r["index"]
                    acct_id, tx, is_pending, tx_id, new_raw_desc, new_raw_json = (
                        dup_need_reenrich[idx]
                    )
                    posted_ts = tx.get("posted", 0) or 0
                    try:
                        tx_date = (
                            datetime.utcfromtimestamp(posted_ts).date()
                            if posted_ts
                            else date.today()
                        )
                        amount_val = Decimal(str(tx.get("amount", "0")))
                    except (ValueError, InvalidOperation) as e:
                        logger.warning("SimpleFIN dup tx parse error: %s", e)
                        continue

                    mname = r.get("merchant_name")
                    mlocation = r.get("merchant_location")
                    mwebsite = r.get("merchant_website")
                    cname = r.get("category")
                    need_want = r.get("need_want")
                    scname = r.get("subcategory")

                    merchant_id = None
                    if mname:
                        merchant_id, _ = await mq.find_or_create_for_enrichment(
                            mname, mlocation, dup_merchant_cache, mwebsite
                        )

                    category_id = None
                    if cname:
                        category_id = await cq.find_or_create_for_enrichment(
                            cname, dup_category_cache
                        )

                    subcategory_id = None
                    if cname and scname:
                        assert category_id is not None
                        subcategory_id = (
                            await cq.find_or_create_subcategory_for_enrichment(
                                category_id, scname, dup_subcategory_cache, need_want
                            )
                        )

                    dup_cn = r.get("card_number")
                    dup_cardholder_id = None
                    if dup_cn:
                        dup_cardholder_id = await chq.find_or_create_for_enrichment(
                            dup_cn, dup_cardholder_cache
                        )

                    description = r.get("description") or new_raw_desc
                    new_fingerprint = _make_fingerprint(
                        acct_id, tx_date, amount_val, new_raw_desc
                    )

                    await db.execute(
                        sa_update(Transaction)
                        .where(Transaction.id == tx_id)
                        .values(
                            raw_description=new_raw_desc,
                            description=description,
                            merchant_id=merchant_id,
                            subcategory_id=subcategory_id,
                            cardholder_id=dup_cardholder_id,
                            is_recurring=r.get("is_recurring", False),
                            is_refund=r.get("is_refund", False),
                            is_international=r.get("is_international", False),
                            payment_channel=r.get("payment_channel"),
                            confidence_score=r.get("confidence_score"),
                            suspicious_score=r.get("suspicious_score"),
                            suspicious_reason=r.get("suspicious_reason"),
                            is_pending=is_pending,
                            simplefin_sync_id=sync_id,
                            simplefin_raw_json=new_raw_json,
                            fingerprint=new_fingerprint,
                        )
                    )

                await db.commit()
                await sfq.increment_sync_enriched(sync_id, len(batch_results))
                await db.commit()

                # Check for abort between batches (dup re-enrich path)
                async with AsyncSessionLocal() as abort_check:
                    sync_check = await SimplefinQueries(abort_check).get_sync(sync_id)
                    if sync_check and sync_check.status == "aborted":
                        for t in tasks:
                            if not t.done():
                                t.cancel()
                        logger.info(
                            "SimpleFIN sync aborted (dup re-enrich) for sync_id=%d",
                            sync_id,
                        )
                        return

    # Compute max posted timestamp from ALL transactions returned by SimpleFIN
    # (including duplicates) so the cursor always advances to the most recent
    # transaction seen, preventing future syncs from re-fetching old history.
    max_posted = max(
        (tx.get("posted", 0) or 0 for _, tx, _ in all_transactions),
        default=0,
    )

    async with AsyncSessionLocal() as db:
        mq = MerchantQueries(db, user_id=user_id)
        cq = CategoryQueries(db, user_id=user_id)
        chq = CardHolderQueries(db, user_id=user_id)
        sfq = SimplefinQueries(db, user_id=user_id)
        bq = EnrichmentBatchQueries(db, user_id=user_id)
        merchant_cache: dict[str, tuple[int, bool]] = (
            {}
        )  # "name|||location" → (id, is_new)
        category_cache: dict[str, int] = {}
        subcategory_cache: dict[tuple, int] = {}
        cardholder_cache: dict[str, int] = {}
        new_merchant_ids: set[int] = set()

        for coro in asyncio.as_completed(tasks):
            try:
                batch_num_r, batch_results, in_tok, out_tok = await coro
            except Exception:
                logger.exception(
                    "A SimpleFIN enrich batch failed for sync_id=%d", sync_id
                )
                continue

            batch_rec = await bq.create(
                batch_num_r,
                len(batches[batch_num_r]),
                simplefin_sync_id=sync_id,
            )
            if in_tok or out_tok:
                await bq.complete(batch_rec.id, in_tok, out_tok)
            else:
                await bq.fail(batch_rec.id)

            for r in batch_results:
                idx = r["index"]
                acct_id, tx, is_pending = new_transactions[idx]
                posted_ts = tx.get("posted", 0) or 0
                try:
                    tx_date = (
                        datetime.utcfromtimestamp(posted_ts).date()
                        if posted_ts
                        else date.today()
                    )
                    amount_val = Decimal(str(tx.get("amount", "0")))
                except (ValueError, InvalidOperation) as e:
                    logger.warning("SimpleFIN tx parse error: %s", e)
                    continue

                actual_date_str = r.get("actual_date")
                if actual_date_str:
                    parsed_date = _parse_mmdd_date(actual_date_str, tx_date)
                    if parsed_date is not None:
                        logger.debug(
                            "SimpleFIN tx date overridden from description: %s → %s",
                            tx_date,
                            parsed_date,
                        )
                        tx_date = parsed_date

                mname = r.get("merchant_name")
                mlocation = r.get("merchant_location")
                mwebsite = r.get("merchant_website")
                cname = r.get("category")
                need_want = r.get("need_want")
                scname = r.get("subcategory")

                merchant_id = None
                if mname:
                    merchant_id, is_new = await mq.find_or_create_for_enrichment(
                        mname, mlocation, merchant_cache, mwebsite
                    )
                    if is_new:
                        new_merchant_ids.add(merchant_id)

                category_id = None
                if cname:
                    category_id = await cq.find_or_create_for_enrichment(
                        cname, category_cache
                    )

                subcategory_id = None
                if cname and scname:
                    assert category_id is not None
                    subcategory_id = await cq.find_or_create_subcategory_for_enrichment(
                        category_id, scname, subcategory_cache, need_want
                    )

                cn = r.get("card_number")
                cardholder_id = None
                if cn:
                    cardholder_id = await chq.find_or_create_for_enrichment(
                        cn, cardholder_cache
                    )

                raw_description = _clean_sfin_string(
                    tx.get("description") or tx.get("id", "")
                ) or tx.get("id", "")
                description = r.get("description") or raw_description
                is_recurring = r.get("is_recurring", False)
                is_refund = r.get("is_refund", False)
                is_international = r.get("is_international", False)
                payment_channel = r.get("payment_channel")
                confidence_score = r.get("confidence_score")
                suspicious_score = r.get("suspicious_score")
                suspicious_reason = r.get("suspicious_reason")
                external_id = tx.get("id")

                fp = _make_fingerprint(acct_id, tx_date, amount_val, raw_description)
                stmt = sqlite_insert(Transaction).values(
                    account_id=acct_id,
                    date=tx_date,
                    description=description,
                    raw_description=raw_description,
                    amount=amount_val,
                    merchant_id=merchant_id,
                    subcategory_id=subcategory_id,
                    cardholder_id=cardholder_id,
                    is_recurring=is_recurring,
                    is_refund=is_refund,
                    is_international=is_international,
                    payment_channel=payment_channel,
                    confidence_score=confidence_score,
                    suspicious_score=suspicious_score,
                    suspicious_reason=suspicious_reason,
                    is_pending=is_pending,
                    fingerprint=fp,
                    external_id=external_id,
                    simplefin_sync_id=sync_id,
                    simplefin_raw_json=_json.dumps(tx),
                    user_id=user_id,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["user_id", "fingerprint"],
                    set_={
                        "description": stmt.excluded.description,
                        "merchant_id": stmt.excluded.merchant_id,
                        "subcategory_id": stmt.excluded.subcategory_id,
                        "cardholder_id": stmt.excluded.cardholder_id,
                        "is_recurring": stmt.excluded.is_recurring,
                        "is_refund": stmt.excluded.is_refund,
                        "is_international": stmt.excluded.is_international,
                        "payment_channel": stmt.excluded.payment_channel,
                        "confidence_score": stmt.excluded.confidence_score,
                        "suspicious_score": stmt.excluded.suspicious_score,
                        "suspicious_reason": stmt.excluded.suspicious_reason,
                        "is_pending": stmt.excluded.is_pending,
                        "external_id": stmt.excluded.external_id,
                        "simplefin_sync_id": stmt.excluded.simplefin_sync_id,
                        "simplefin_raw_json": stmt.excluded.simplefin_raw_json,
                    },
                )
                await db.execute(stmt)

            await db.commit()
            await sfq.increment_sync_enriched(sync_id, len(batch_results))
            await db.commit()

            # Check for abort between batches
            async with AsyncSessionLocal() as abort_check:
                sync_check = await SimplefinQueries(abort_check).get_sync(sync_id)
                if sync_check and sync_check.status == "aborted":
                    for t in tasks:
                        if not t.done():
                            t.cancel()
                    logger.info("SimpleFIN sync aborted for sync_id=%d", sync_id)
                    return  # Do NOT mark complete or advance cursor

    # Post-sync
    if user_id is not None:
        async with AsyncSessionLocal() as db:
            tq = TransactionQueries(db, user_id=user_id)
            await tq.match_transfers()
            await db.commit()

    new_cursor = max_posted if max_posted > 0 else int(datetime.utcnow().timestamp())
    async with AsyncSessionLocal() as db:
        sfq = SimplefinQueries(db, user_id=user_id)
        await sfq.update_connection_cursor(connection_id, new_cursor)
        await sfq.mark_sync_complete(sync_id, error_message=sync_warning)
        await db.commit()

    if user_id is not None:
        async with AsyncSessionLocal() as db:
            await AiSummaryCacheQueries(db, user_id=user_id).invalidate_all()
            await db.commit()

    _enqueue_places_jobs(new_merchant_ids, user_id)
    logger.info("SimpleFIN sync complete for sync_id=%d", sync_id)


def run_simplefin_sync_job(
    sync_id: int, connection_id: int, user_id: int | None = None
) -> None:
    _setup_worker_logging()
    logger.info(
        "run_simplefin_sync_job starting for sync_id=%d connection_id=%d",
        sync_id,
        connection_id,
    )
    try:
        asyncio.run(_run_simplefin_sync(sync_id, connection_id, user_id))
    except Exception:
        logger.exception("run_simplefin_sync_job failed for sync_id=%d", sync_id)
        raise


async def _run_scheduled_simplefin_sync(
    connection_id: int, user_id: int | None
) -> None:
    async with AsyncSessionLocal() as db:
        conn = await db.get(SimplefinConnection, connection_id)
        if conn is None:
            logger.warning(
                "Scheduled sync: SimpleFIN connection %d not found — skipping",
                connection_id,
            )
            return
        existing = await db.scalar(
            select(SimplefinSync)
            .where(SimplefinSync.connection_id == connection_id)
            .where(SimplefinSync.status == "in-progress")
            .limit(1)
        )
        if existing is not None:
            logger.info(
                "Scheduled sync skipped — sync_id=%d already in progress for connection_id=%d",
                existing.id,
                connection_id,
            )
            return
        # Rate-limit guard: skip if we synced too recently.
        # Protects against duplicate scheduled jobs that survived a sweep.
        if conn.last_synced_at is not None:
            elapsed = datetime.utcnow() - conn.last_synced_at
            min_interval = timedelta(hours=conn.sync_interval_hours * 0.8)
            if elapsed < min_interval:
                logger.warning(
                    "Scheduled sync skipped — last sync was %.1fh ago, "
                    "minimum %.1fh for connection_id=%d",
                    elapsed.total_seconds() / 3600,
                    min_interval.total_seconds() / 3600,
                    connection_id,
                )
                return
        sfq = SimplefinQueries(db, user_id=user_id)
        sync = await sfq.create_sync(connection_id, row_count=0)
        await db.commit()
        sync_id = sync.id
    await _run_simplefin_sync(sync_id, connection_id, user_id)


def run_scheduled_simplefin_sync_job(
    connection_id: int, user_id: int | None = None
) -> None:
    _setup_worker_logging()
    logger.info("Scheduled SimpleFIN sync starting for connection_id=%d", connection_id)
    try:
        asyncio.run(_run_scheduled_simplefin_sync(connection_id, user_id))
    except Exception:
        logger.exception(
            "run_scheduled_simplefin_sync_job failed for connection_id=%d",
            connection_id,
        )
        raise


def _enqueue_places_jobs(merchant_ids: set[int], user_id: int | None) -> None:
    """Enqueue Google Places enrichment jobs for newly created merchants."""
    if not merchant_ids:
        return
    try:
        import redis  # type: ignore[import-untyped]
        from rq import Queue as _Queue

        _conn = redis.Redis.from_url(
            os.environ.get("REDIS_URL", "redis://localhost:6379")
        )
        _q = _Queue("enrichment", connection=_conn)
        for mid in merchant_ids:
            _q.enqueue(enrich_merchant_places_job, mid, user_id, job_timeout=60)
        logger.info("Enqueued %d Places enrichment job(s)", len(merchant_ids))
    except Exception:
        logger.warning("Failed to enqueue Places jobs", exc_info=True)


async def _run_enrich_merchant_places(
    merchant_id: int, user_id: int | None = None
) -> None:
    from .places import PlacesClient

    client = PlacesClient()
    if not client.is_configured():
        logger.info("GOOGLE_PLACES_API_KEY not set; skipping Places enrichment")
        return

    from .models import Merchant

    async with AsyncSessionLocal() as db:
        merchant = await db.get(Merchant, merchant_id)
        if merchant is None:
            logger.info(
                "merchant_id=%d not found, skipping Places enrichment", merchant_id
            )
            return

        if merchant.place_fetched_at is not None:
            age = datetime.utcnow() - merchant.place_fetched_at
            if age.days < 30:
                logger.info(
                    "Skipping Places re-fetch for merchant_id=%d (fetched %d days ago)",
                    merchant_id,
                    age.days,
                )
                return

        result = client.lookup(merchant.name, merchant.location)
        if result is None:
            merchant.place_fetched_at = datetime.utcnow()
        else:
            merchant.place_id = result["place_id"]
            merchant.formatted_address = result["formatted_address"]
            merchant.phone = result["phone"]
            merchant.google_types = result["google_types"]
            merchant.place_fetched_at = result["place_fetched_at"]
            if merchant.website is None and result.get("website"):
                merchant.website = result["website"]
        await db.commit()
        logger.info(
            "Places enrichment complete for merchant_id=%d place_id=%s",
            merchant_id,
            merchant.place_id,
        )


def enrich_merchant_places_job(merchant_id: int, user_id: int | None = None) -> None:
    _setup_worker_logging()
    logger.info("enrich_merchant_places_job starting for merchant_id=%d", merchant_id)
    try:
        asyncio.run(_run_enrich_merchant_places(merchant_id, user_id))
    except Exception:
        logger.exception(
            "enrich_merchant_places_job failed for merchant_id=%d", merchant_id
        )
        raise
