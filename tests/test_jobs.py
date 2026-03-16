"""Tests for RQ job entry points in budget/jobs.py."""

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from budget.database import Base
from budget.jobs import (
    run_enrichment_job,
    run_reenrichment_for_sync_job,
    run_reenrichment_job,
)
from budget.models import Account, CsvImport, EnrichmentBatch, Transaction


class TestRunEnrichmentJob:
    async def _setup_db(self):
        eng = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return eng

    def test_run_enrichment_job_calls_async(self, mocker):
        mock = mocker.patch("budget.jobs._run_enrichment", new=AsyncMock())
        run_enrichment_job(
            enrich_input=[
                {
                    "index": 0,
                    "description": "Coffee",
                    "amount": "-5.00",
                    "date": "2024-01-15",
                }
            ],
            rows=[{"Date": "2024-01-15", "Amount": "-5.00", "Description": "Coffee"}],
            date_col="Date",
            amount_col="Amount",
            desc_col="Description",
            account_id=1,
            csv_import_id=1,
            account_type=None,
            user_id=1,
        )
        mock.assert_awaited_once()
        call_kwargs = mock.call_args
        assert call_kwargs.kwargs["csv_import_id"] == 1
        assert call_kwargs.kwargs["user_id"] == 1

    def test_run_enrichment_job_end_to_end(self, mocker):
        import asyncio

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Test Account", user_id=1)
                session.add(acct)
                await session.flush()
                ci = CsvImport(
                    user_id=1,
                    account_id=acct.id,
                    filename="test.csv",
                    row_count=1,
                    enriched_rows=0,
                    status="in-progress",
                )
                session.add(ci)
                await session.commit()
                return acct.id, ci.id

        account_id, ci_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Starbucks Coffee",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 72,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                0,
                0,
            ),
        )

        run_enrichment_job(
            enrich_input=[
                {
                    "index": 0,
                    "description": "STARBUCKS",
                    "amount": "-5.00",
                    "date": "2024-01-15",
                }
            ],
            rows=[
                {"Date": "2024-01-15", "Amount": "-5.00", "Description": "STARBUCKS"}
            ],
            date_col="Date",
            amount_col="Amount",
            desc_col="Description",
            account_id=account_id,
            csv_import_id=ci_id,
            account_type=None,
            user_id=1,
        )

        async def _verify():
            async with factory() as session:
                result = await session.execute(
                    select(Transaction).where(Transaction.account_id == account_id)
                )
                return result.scalars().all()

        txs = asyncio.run(_verify())
        assert len(txs) == 1
        assert txs[0].description == "Starbucks Coffee"
        assert txs[0].confidence_score == 72
        assert txs[0].suspicious_score == 0

        asyncio.run(eng.dispose())


class TestRunReenrichmentJob:
    def test_run_reenrichment_job_calls_async(self, mocker):
        mock = mocker.patch("budget.jobs._run_reenrichment_for_import", new=AsyncMock())
        run_reenrichment_job(csv_import_id=5, user_id=2)
        mock.assert_awaited_once_with(5, 2)


class TestRunSimplefinSyncJob:
    async def _setup_db(self):
        eng = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return eng

    def test_run_simplefin_sync_job_calls_async(self, mocker):
        from budget.jobs import run_simplefin_sync_job

        mock = mocker.patch("budget.jobs._run_simplefin_sync", new=AsyncMock())
        run_simplefin_sync_job(sync_id=1, connection_id=2, user_id=1)
        mock.assert_awaited_once_with(1, 2, 1)

    def test_run_simplefin_sync_end_to_end(self, mocker):
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Test Checking", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "Test Checking",
                            "org": {"name": "Big Bank"},
                            "transactions": [
                                {
                                    "id": "tx-001",
                                    "description": "Coffee Shop",
                                    "amount": "-5.50",
                                    "posted": 1700000000,
                                },
                                {
                                    "id": "tx-002",
                                    "description": "Grocery Store",
                                    "amount": "-42.00",
                                    "posted": 1700086400,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Coffee Shop",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 90,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    },
                    {
                        "index": 1,
                        "description": "Grocery Store",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 45,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    },
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(Transaction.user_id == 1)
                        )
                    )
                    .scalars()
                    .all()
                )
                sync = await session.get(SimplefinSync, sync_id)
                return txs, sync

        txs, sync = asyncio.run(_verify())
        assert len(txs) == 2
        external_ids = {t.external_id for t in txs}
        assert "tx-001" in external_ids
        assert "tx-002" in external_ids
        assert sync.status == "complete"
        scores = {t.external_id: t.confidence_score for t in txs}
        assert scores["tx-001"] == 90
        assert scores["tx-002"] == 45
        susp_scores = {t.external_id: t.suspicious_score for t in txs}
        assert susp_scores["tx-001"] == 0

        # simplefin_raw_json should be populated for all transactions
        import json as _json

        for tx in txs:
            assert tx.simplefin_raw_json is not None
            raw = _json.loads(tx.simplefin_raw_json)
            assert raw["id"] == tx.external_id

        # Account should have simplefin_raw_json (without transactions/pending)
        async def _verify_account():
            async with factory() as session:
                from sqlalchemy import select

                from budget.models import Account

                accts = (
                    (await session.execute(select(Account).where(Account.user_id == 1)))
                    .scalars()
                    .all()
                )
                return accts

        accts = asyncio.run(_verify_account())
        assert len(accts) == 1
        assert accts[0].simplefin_raw_json is not None
        acct_raw = _json.loads(accts[0].simplefin_raw_json)
        assert acct_raw["id"] == "sfin-acct-1"
        assert "transactions" not in acct_raw
        assert "pending" not in acct_raw

        asyncio.run(eng.dispose())

    def test_run_simplefin_sync_deduplication(self, mocker):
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            from datetime import date as _date
            from decimal import Decimal

            async with factory() as session:
                acct = Account(name="My Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                # Pre-existing transaction with external_id = "tx-old"
                existing_tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    date=_date(2024, 1, 10),
                    description="Old Transaction",
                    raw_description="Old Transaction",
                    amount=Decimal("-10.00"),
                    external_id="tx-old",
                )
                session.add(existing_tx)
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id, acct.id

        conn_id, sync_id, acct_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "My Bank",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-old",  # duplicate — already in DB
                                    "description": "Old Transaction",
                                    "amount": "-10.00",
                                    "posted": 1704844800,
                                },
                                {
                                    "id": "tx-new",  # new transaction
                                    "description": "New Transaction",
                                    "amount": "-20.00",
                                    "posted": 1704931200,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "New Transaction",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                    }
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(
                                Transaction.user_id == 1,
                                Transaction.external_id.isnot(None),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                sync = await session.get(SimplefinSync, sync_id)
                return txs, sync

        txs, sync = asyncio.run(_verify())
        # New transaction created; existing one updated (metadata-only, description unchanged)
        new_ids = {t.external_id for t in txs}
        assert "tx-new" in new_ids
        assert "tx-old" in new_ids
        # skipped_duplicates counts metadata-only updates (description unchanged)
        assert sync.skipped_duplicates == 1
        assert sync.status == "complete"
        # Existing transaction should have its simplefin_raw_json updated
        old_tx = next(t for t in txs if t.external_id == "tx-old")
        assert old_tx.simplefin_raw_json is not None

        asyncio.run(eng.dispose())

    def test_disabled_account_transactions_skipped(self, mocker):
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                # Account with sync disabled
                acct = Account(
                    name="Disabled Account", user_id=1, simplefin_sync_enabled=False
                )
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-disabled",
                            "name": "Disabled Account",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-skipped",
                                    "description": "Should Not Import",
                                    "amount": "-99.00",
                                    "posted": 1700000000,
                                }
                            ],
                        }
                    ]
                }
            ),
        )
        enrich_mock = mocker.patch("budget.jobs.enricher._enrich_batch")

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(Transaction.user_id == 1)
                        )
                    )
                    .scalars()
                    .all()
                )
                sync = await session.get(SimplefinSync, sync_id)
                return txs, sync

        txs, sync = asyncio.run(_verify())
        assert len(txs) == 0
        enrich_mock.assert_not_called()
        assert sync.status == "complete"

        asyncio.run(eng.dispose())

    def test_first_sync_sends_six_month_start_date(self, mocker):
        import asyncio
        from datetime import datetime, timedelta, timezone

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                    last_cursor=None,
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        captured_params = {}

        def _fake_get(url, params=None, timeout=30):
            captured_params.update(params or {})
            return _MockResponse({"accounts": []})

        mocker.patch("budget.jobs._requests.get", side_effect=_fake_get)

        before = int((datetime.now(timezone.utc) - timedelta(days=183)).timestamp())
        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)
        after = int((datetime.now(timezone.utc) - timedelta(days=183)).timestamp())

        assert "start-date" in captured_params
        sent = int(captured_params["start-date"])
        assert before - 2 <= sent <= after + 2
        assert captured_params.get("pending") == "1"

        asyncio.run(eng.dispose())

    def test_simplefin_sync_creates_enrichment_batch_records(self, mocker):
        """EnrichmentBatch rows should be written with simplefin_sync_id set."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Batch Test Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-batch",
                            "name": "Batch Test Bank",
                            "org": {"name": "Test Bank"},
                            "transactions": [
                                {
                                    "id": "tx-batch-1",
                                    "description": "Test Purchase",
                                    "amount": "-10.00",
                                    "posted": 1700000000,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Test Purchase",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 80,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                150,
                50,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                batches = (
                    (
                        await session.execute(
                            select(EnrichmentBatch).where(
                                EnrichmentBatch.simplefin_sync_id == sync_id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                return batches

        batches = asyncio.run(_verify())
        assert len(batches) == 1
        assert batches[0].simplefin_sync_id == sync_id
        assert batches[0].csv_import_id is None
        assert batches[0].row_count == 1
        assert batches[0].input_tokens == 150
        assert batches[0].output_tokens == 50
        assert batches[0].status == "success"

        asyncio.run(eng.dispose())

    def test_simplefin_sync_batch_failed_on_enrich_error(self, mocker):
        """When enrichment fails, batch record should have status='failed'."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Fail Test Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-fail",
                            "name": "Fail Test Bank",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-fail-1",
                                    "description": "Purchase",
                                    "amount": "-5.00",
                                    "posted": 1700000000,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            side_effect=RuntimeError("AI service unavailable"),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                batches = (
                    (
                        await session.execute(
                            select(EnrichmentBatch).where(
                                EnrichmentBatch.simplefin_sync_id == sync_id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                return batches

        batches = asyncio.run(_verify())
        assert len(batches) == 1
        assert batches[0].simplefin_sync_id == sync_id
        assert batches[0].status == "failed"

        asyncio.run(eng.dispose())

    def test_simplefin_strips_nonprintable_chars_from_account_name(self, mocker):
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import Account, SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        # Account name contains U+FE0F (variation selector, category Cf)
        # and transaction description contains U+200B (zero-width space, category Cf)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "WAY2SAVE\ufe0f SAVINGS",
                            "org": {"name": "Big\u200b Bank"},
                            "transactions": [
                                {
                                    "id": "tx-001",
                                    "description": "Coffee\ufe0f Shop",
                                    "amount": "-5.50",
                                    "posted": 1700000000,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Coffee Shop",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 80,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                accts = (
                    (
                        await session.execute(
                            select(Account).where(
                                Account.simplefin_account_id == "sfin-acct-1"
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(Transaction.user_id == 1)
                        )
                    )
                    .scalars()
                    .all()
                )
                return accts, txs

        accts, txs = asyncio.run(_verify())
        assert len(accts) == 1
        assert accts[0].name == "WAY2SAVE SAVINGS"
        assert accts[0].institution == "Big Bank"
        assert len(txs) == 1
        assert "\ufe0f" not in txs[0].description

        asyncio.run(eng.dispose())

    def test_pending_transactions_stored_with_is_pending_true(self, mocker):
        """Transactions from the 'pending' array should be stored with is_pending=True."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "Test Checking",
                            "transactions": [
                                {
                                    "id": "tx-posted",
                                    "description": "Posted Purchase",
                                    "amount": "-10.00",
                                    "posted": 1700000000,
                                },
                            ],
                            "pending": [
                                {
                                    "id": "tx-pending",
                                    "description": "Pending Purchase",
                                    "amount": "-25.00",
                                    "posted": 0,
                                },
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Posted Purchase",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 80,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    },
                    {
                        "index": 1,
                        "description": "Pending Purchase",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 70,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    },
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(Transaction.user_id == 1)
                        )
                    )
                    .scalars()
                    .all()
                )
                return txs

        txs = asyncio.run(_verify())
        assert len(txs) == 2
        by_ext = {t.external_id: t for t in txs}
        assert by_ext["tx-posted"].is_pending is False
        assert by_ext["tx-pending"].is_pending is True

        asyncio.run(eng.dispose())

    def test_pending_to_posted_flip(self, mocker):
        """A previously-pending transaction should be flipped to is_pending=False when
        it appears in the posted list on a subsequent sync."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import Account, SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Test Checking", user_id=1)
                session.add(acct)
                await session.flush()
                # Pre-seed a pending transaction in the DB
                tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    date=date(2024, 1, 15),
                    description="Pending Purchase",
                    amount=Decimal("-25.00"),
                    external_id="tx-was-pending",
                    is_pending=True,
                )
                session.add(tx)
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        # Second sync: tx-was-pending now appears in posted transactions
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "Test Checking",
                            "transactions": [
                                {
                                    "id": "tx-was-pending",
                                    "description": "Pending Purchase",
                                    "amount": "-25.00",
                                    "posted": 1700000000,
                                },
                            ],
                            "pending": [],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=([], 0, 0),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(
                                Transaction.user_id == 1,
                                Transaction.external_id == "tx-was-pending",
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                return txs

        txs = asyncio.run(_verify())
        assert len(txs) == 1
        assert txs[0].is_pending is False

        asyncio.run(eng.dispose())

    def test_pending_in_transactions_array(self, mocker):
        """A transaction in transactions[] with pending=true should be stored as is_pending=True."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        # Transaction appears in transactions[] but has "pending": true in its payload
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "Test Checking",
                            "transactions": [
                                {
                                    "id": "tx-still-pending",
                                    "description": "Clearing Purchase",
                                    "amount": "-42.00",
                                    "posted": 1700000000,
                                    "pending": True,
                                },
                            ],
                            "pending": [],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Clearing Purchase",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "confidence_score": 80,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                txs = (
                    (
                        await session.execute(
                            select(Transaction).where(
                                Transaction.user_id == 1,
                                Transaction.external_id == "tx-still-pending",
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                return txs

        txs = asyncio.run(_verify())
        assert len(txs) == 1
        assert txs[0].is_pending is True

        asyncio.run(eng.dispose())

    def test_existing_account_fields_updated_on_sync(self, mocker):
        """Existing account name and institution should be updated from SimpleFIN data."""
        import asyncio

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(
                    name="Old Name",
                    institution="Old Bank",
                    simplefin_account_id="sfin-acct-1",
                    user_id=1,
                )
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id, acct.id

        conn_id, sync_id, acct_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "New Name",
                            "org": {"name": "New Bank"},
                            "transactions": [],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=([], 0, 0),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                from budget.models import Account

                acct = await session.get(Account, acct_id)
                return acct

        acct = asyncio.run(_verify())
        assert acct.name == "New Name"
        assert acct.institution == "New Bank"

        asyncio.run(eng.dispose())


class TestReEnrichSimplefinSync:
    async def _setup_db(self):
        eng = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return eng

    def test_re_enrich_sync_updates_transactions(self, mocker):
        import asyncio
        from datetime import date

        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="Checking", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=1,
                    enriched_rows=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.flush()
                tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    simplefin_sync_id=sync.id,
                    date=date(2025, 11, 15),
                    description="RAW DESC",
                    raw_description="RAW DESC",
                    amount="-25.00",
                )
                session.add(tx)
                await session.commit()
                return sync.id, tx.id

        sync_id, tx_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "Coffee Shop",
                        "merchant_name": None,
                        "merchant_location": None,
                        "merchant_website": None,
                        "category": None,
                        "subcategory": None,
                        "card_number": None,
                        "need_want": "want",
                        "is_recurring": False,
                        "is_refund": False,
                        "is_international": False,
                        "payment_channel": "purchase",
                        "suggested_tags": [],
                        "actual_date": None,
                        "confidence_score": 85,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                100,
                50,
            ),
        )

        run_reenrichment_for_sync_job(sync_id=sync_id, user_id=1)

        async def _verify():
            async with factory() as session:
                tx = await session.get(Transaction, tx_id)
                sync = await session.get(SimplefinSync, sync_id)
                return tx, sync

        tx, sync = asyncio.run(_verify())
        assert tx.description == "Coffee Shop"
        assert tx.confidence_score == 85
        assert sync.status == "complete"
        assert sync.enriched_rows == 1

        asyncio.run(eng.dispose())

    def test_duplicate_updates_raw_json(self, mocker):
        """Duplicate with same description → simplefin_raw_json/is_pending updated, no re-enrichment."""
        import asyncio
        import json as _json
        from datetime import date as _date
        from decimal import Decimal

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="My Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                existing_tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    date=_date(2024, 1, 10),
                    description="Coffee Shop",
                    raw_description="Coffee Shop",
                    amount=Decimal("-5.00"),
                    external_id="tx-dup",
                    is_pending=True,
                    simplefin_raw_json=_json.dumps({"id": "tx-dup", "old": True}),
                )
                session.add(existing_tx)
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id, existing_tx.id

        conn_id, sync_id, tx_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "My Bank",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-dup",
                                    "description": "Coffee Shop",  # same description
                                    "amount": "-5.00",
                                    "posted": 1704844800,
                                }
                            ],
                        }
                    ]
                }
            ),
        )
        enrich_mock = mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=([], 0, 0),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                tx = await session.get(Transaction, tx_id)
                sync = await session.get(SimplefinSync, sync_id)
                return tx, sync

        tx, sync = asyncio.run(_verify())
        assert tx.simplefin_raw_json is not None
        raw = _json.loads(tx.simplefin_raw_json)
        assert raw.get("old") is not True  # updated from SimpleFIN
        assert tx.simplefin_sync_id == sync_id
        assert tx.is_pending is False  # posted in SimpleFIN response
        assert sync.skipped_duplicates == 1
        # Enricher should NOT be called for metadata-only duplicates
        enrich_mock.assert_not_called()

        asyncio.run(eng.dispose())

    def test_duplicate_triggers_reenrichment_on_description_change(self, mocker):
        """Duplicate with changed description → enricher called, fields updated."""
        import asyncio
        from datetime import date as _date
        from decimal import Decimal

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="My Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                existing_tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    date=_date(2024, 1, 10),
                    description="Old Desc",
                    raw_description="Old Desc",
                    amount=Decimal("-5.00"),
                    external_id="tx-changed",
                    confidence_score=10,
                )
                session.add(existing_tx)
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id, existing_tx.id

        conn_id, sync_id, tx_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "My Bank",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-changed",
                                    "description": "New Desc",  # changed!
                                    "amount": "-5.00",
                                    "posted": 1704844800,
                                }
                            ],
                        }
                    ]
                }
            ),
        )
        mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=(
                [
                    {
                        "index": 0,
                        "description": "New Desc Enriched",
                        "merchant_name": None,
                        "merchant_location": None,
                        "category": None,
                        "subcategory": None,
                        "is_recurring": False,
                        "is_refund": False,
                        "is_international": False,
                        "payment_channel": None,
                        "confidence_score": 75,
                        "suspicious_score": 0,
                        "suspicious_reason": None,
                    }
                ],
                0,
                0,
            ),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        async def _verify():
            async with factory() as session:
                tx = await session.get(Transaction, tx_id)
                sync = await session.get(SimplefinSync, sync_id)
                return tx, sync

        tx, sync = asyncio.run(_verify())
        assert tx.raw_description == "New Desc"
        assert tx.description == "New Desc Enriched"
        assert tx.confidence_score == 75
        assert tx.simplefin_sync_id == sync_id
        # skipped_duplicates should be 0 (it was re-enriched, not metadata-only)
        assert sync.skipped_duplicates == 0
        assert sync.enriched_rows == 1

        asyncio.run(eng.dispose())

    def test_duplicate_description_unchanged_no_enrichment(self, mocker):
        """Duplicate with same description → enricher is NOT called."""
        import asyncio
        from datetime import date as _date
        from decimal import Decimal

        from budget.jobs import run_simplefin_sync_job
        from budget.models import SimplefinConnection, SimplefinSync

        eng = asyncio.run(self._setup_db())
        factory = async_sessionmaker(
            bind=eng, class_=AsyncSession, expire_on_commit=False
        )

        async def _seed():
            async with factory() as session:
                acct = Account(name="My Bank", user_id=1)
                session.add(acct)
                await session.flush()
                conn = SimplefinConnection(
                    user_id=1,
                    access_url="https://user:pass@bridge.example.com/v1/TOKEN",
                )
                session.add(conn)
                await session.flush()
                existing_tx = Transaction(
                    user_id=1,
                    account_id=acct.id,
                    date=_date(2024, 1, 10),
                    description="Grocery Store",
                    raw_description="Grocery Store",
                    amount=Decimal("-20.00"),
                    external_id="tx-same",
                )
                session.add(existing_tx)
                sync = SimplefinSync(
                    user_id=1,
                    connection_id=conn.id,
                    row_count=0,
                    status="in-progress",
                )
                session.add(sync)
                await session.commit()
                return conn.id, sync.id

        conn_id, sync_id = asyncio.run(_seed())

        mocker.patch("budget.jobs.AsyncSessionLocal", factory)
        mocker.patch(
            "budget.jobs._requests.get",
            return_value=_MockResponse(
                {
                    "accounts": [
                        {
                            "id": "sfin-acct-1",
                            "name": "My Bank",
                            "org": None,
                            "transactions": [
                                {
                                    "id": "tx-same",
                                    "description": "Grocery Store",  # unchanged
                                    "amount": "-20.00",
                                    "posted": 1704844800,
                                }
                            ],
                        }
                    ]
                }
            ),
        )
        enrich_mock = mocker.patch(
            "budget.jobs.enricher._enrich_batch",
            return_value=([], 0, 0),
        )

        run_simplefin_sync_job(sync_id=sync_id, connection_id=conn_id, user_id=1)

        enrich_mock.assert_not_called()

        asyncio.run(eng.dispose())


class _MockResponse:
    """Minimal requests.Response stand-in for SimpleFIN tests."""

    def __init__(self, data: dict):
        self._data = data
        self.status_code = 200
        self.headers = {"content-type": "application/json"}

    def raise_for_status(self):
        pass

    def json(self):
        return self._data
