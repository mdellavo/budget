"""Tests for query helper classes in budget/query.py.

Each test gets a fresh in-memory SQLite database via the engine/db_session fixtures.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from budget.models import (
    CsvImport,
    EnrichmentBatch,
    Merchant,
    SimplefinSync,
    Transaction,
)
from budget.query import (
    AccountQueries,
    AnalyticsQueries,
    BudgetQueries,
    CardHolderQueries,
    CategoryQueries,
    CsvImportQueries,
    MerchantQueries,
    SimplefinQueries,
    TransactionQueries,
)

# ---------------------------------------------------------------------------
# AccountQueries
# ---------------------------------------------------------------------------


class TestAccountQueries:
    async def test_find_or_create_new(self, db_session):
        aq = AccountQueries(db_session, user_id=1)
        acct = await aq.find_or_create("Checking")
        await db_session.commit()
        assert acct.id is not None
        assert acct.name == "Checking"

    async def test_find_or_create_no_duplicate(self, db_session):
        aq = AccountQueries(db_session, user_id=1)
        a1 = await aq.find_or_create("Checking")
        await db_session.commit()
        a2 = await aq.find_or_create("Checking")
        await db_session.commit()
        assert a1.id == a2.id

    async def test_list_empty(self, db_session):
        aq = AccountQueries(db_session)
        items, has_more, cursor = await aq.list(
            name=None,
            institution=None,
            account_type=None,
            sort_by="name",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert items == []
        assert has_more is False
        assert cursor is None

    async def test_list_name_filter(self, db_session, make_account):
        await make_account("Checking")
        await make_account("Savings")
        aq = AccountQueries(db_session)
        items, _, _ = await aq.list(
            name="check",
            institution=None,
            account_type=None,
            sort_by="name",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert len(items) == 1
        assert items[0].name == "Checking"

    async def test_list_cursor_pagination(self, db_session, make_account):
        for i in range(1, 6):
            await make_account(f"Account {i:02d}")
        aq = AccountQueries(db_session)
        page1, has_more, cursor = await aq.list(
            name=None,
            institution=None,
            account_type=None,
            sort_by="name",
            sort_dir="asc",
            limit=3,
            after_id=None,
        )
        assert len(page1) == 3
        assert has_more is True
        assert cursor is not None
        page2, has_more2, _ = await aq.list(
            name=None,
            institution=None,
            account_type=None,
            sort_by="name",
            sort_dir="asc",
            limit=3,
            after_id=cursor,
        )
        assert len(page2) == 2
        assert has_more2 is False
        # no overlap
        ids1 = {r.id for r in page1}
        ids2 = {r.id for r in page2}
        assert ids1.isdisjoint(ids2)


# ---------------------------------------------------------------------------
# CsvImportQueries
# ---------------------------------------------------------------------------


class TestCsvImportQueries:
    async def test_upsert_new(self, db_session, make_account):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        ci = await csq.upsert(
            acct.id, "data.csv", 10, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.commit()
        assert ci.id is not None
        assert ci.status == "in-progress"
        assert ci.enriched_rows == 0
        assert ci.row_count == 10

    async def test_upsert_reimport_resets(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        existing = await csq.upsert(
            acct.id, "data.csv", 5, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.commit()
        # Add a transaction linked to this import
        await make_transaction(account_id=acct.id, csv_import_id=existing.id)
        # Re-import
        refreshed = await csq.get_by_id(existing.id)
        ci2 = await csq.upsert(
            acct.id,
            "data.csv",
            8,
            {"date": 0, "amount": 1, "description": 2},
            refreshed,
        )
        await db_session.commit()
        assert ci2.id == existing.id
        assert ci2.enriched_rows == 0
        assert ci2.row_count == 8
        assert ci2.status == "in-progress"
        # Existing transactions are preserved — upsert by fingerprint keeps them
        from sqlalchemy import select

        count = await db_session.scalar(
            select(__import__("sqlalchemy").func.count(Transaction.id)).where(
                Transaction.csv_import_id == existing.id
            )
        )
        assert count == 1

    async def test_mark_complete(self, db_session, make_account):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        ci = await csq.upsert(
            acct.id, "data.csv", 5, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.commit()
        await csq.mark_complete(ci.id)
        await db_session.commit()
        await db_session.refresh(ci)
        assert ci.status == "complete"

    async def test_increment_enriched(self, db_session, make_account):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        ci = await csq.upsert(
            acct.id, "data.csv", 20, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.commit()
        await csq.increment_enriched(ci.id, 10)
        await db_session.commit()
        await csq.increment_enriched(ci.id, 5)
        await db_session.commit()
        await db_session.refresh(ci)
        assert ci.enriched_rows == 15

    async def test_find_by_filename_found(self, db_session, make_account):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        ci = await csq.upsert(
            acct.id, "bank.csv", 5, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.commit()
        found = await csq.find_by_filename("bank.csv")
        assert found is not None
        assert found.id == ci.id

    async def test_find_by_filename_not_found(self, db_session):
        csq = CsvImportQueries(db_session)
        result = await csq.find_by_filename("nonexistent.csv")
        assert result is None

    async def test_reset_for_reenrichment(self, db_session, make_account):
        acct = await make_account()
        ci = CsvImport(
            user_id=1,
            account_id=acct.id,
            filename="f.csv",
            row_count=10,
            enriched_rows=10,
            status="complete",
        )
        db_session.add(ci)
        await db_session.flush()
        batch = EnrichmentBatch(csv_import_id=ci.id, batch_num=1, row_count=10)
        db_session.add(batch)
        await db_session.commit()
        csq = CsvImportQueries(db_session)
        await csq.reset_for_reenrichment(ci.id)
        await db_session.commit()
        await db_session.refresh(ci)
        assert ci.status == "in-progress"
        assert ci.enriched_rows == 0
        remaining = await db_session.execute(
            select(EnrichmentBatch).where(EnrichmentBatch.csv_import_id == ci.id)
        )
        assert remaining.scalars().all() == []

    async def test_upsert_reimport_clears_batches(self, db_session, make_account):
        acct = await make_account()
        csq = CsvImportQueries(db_session, user_id=1)
        ci = await csq.upsert(
            acct.id, "bank.csv", 5, {"date": 0, "amount": 1, "description": 2}, None
        )
        await db_session.flush()
        batch = EnrichmentBatch(csv_import_id=ci.id, batch_num=1, row_count=5)
        db_session.add(batch)
        await db_session.commit()
        # Re-import same file — upsert with existing record
        existing = await csq.find_by_filename("bank.csv")
        await csq.upsert(
            acct.id, "bank.csv", 5, {"date": 0, "amount": 1, "description": 2}, existing
        )
        await db_session.commit()
        remaining = await db_session.execute(
            select(EnrichmentBatch).where(EnrichmentBatch.csv_import_id == ci.id)
        )
        assert remaining.scalars().all() == []


# ---------------------------------------------------------------------------
# MerchantQueries
# ---------------------------------------------------------------------------


class TestMerchantQueries:
    async def test_find_or_create_for_enrichment_new(self, db_session):
        mq = MerchantQueries(db_session, user_id=1)
        cache: dict = {}
        mid, is_new = await mq.find_or_create_for_enrichment(
            "Starbucks", "Seattle, WA", cache
        )
        await db_session.commit()
        assert mid is not None
        assert is_new is True
        assert "Starbucks|||Seattle, WA" in cache

    async def test_find_or_create_for_enrichment_cache_hit(self, db_session):
        mq = MerchantQueries(db_session, user_id=1)
        cache: dict = {}
        mid1 = await mq.find_or_create_for_enrichment("Starbucks", None, cache)
        await db_session.commit()
        mid2 = await mq.find_or_create_for_enrichment("Starbucks", None, cache)
        assert mid1 == mid2

    async def test_find_or_create_different_locations_are_separate_merchants(
        self, db_session
    ):
        mq = MerchantQueries(db_session, user_id=1)
        cache: dict = {}
        mid1, is_new1 = await mq.find_or_create_for_enrichment("Target", None, cache)
        await db_session.commit()
        # Different location → different merchant (location is part of identity)
        mid2, is_new2 = await mq.find_or_create_for_enrichment(
            "Target", "Austin, TX", cache
        )
        await db_session.commit()
        assert mid1 != mid2
        assert is_new1 is True
        assert is_new2 is True

    async def test_merge(
        self, db_session, make_account, make_merchant, make_transaction
    ):
        acct = await make_account()
        m1 = await make_merchant("AMZN")
        m2 = await make_merchant("AMAZON.COM")
        await make_transaction(acct.id, merchant_id=m1.id)
        tx2 = await make_transaction(acct.id, merchant_id=m2.id)
        mq = MerchantQueries(db_session)
        await mq.merge(m1, [m2.id], "Amazon", None)
        await db_session.commit()
        # m2 should be deleted
        assert await db_session.get(Merchant, m2.id) is None
        # tx2 should now point to m1
        await db_session.refresh(tx2)
        assert tx2.merchant_id == m1.id
        # m1 name updated
        await db_session.refresh(m1)
        assert m1.name == "Amazon"

    async def test_list_for_duplicate_detection(
        self, db_session, make_account, make_merchant, make_transaction
    ):
        acct = await make_account()
        m = await make_merchant("Starbucks")
        await make_transaction(acct.id, merchant_id=m.id)
        await make_transaction(acct.id, merchant_id=m.id)
        mq = MerchantQueries(db_session)
        rows = await mq.list_for_duplicate_detection()
        assert len(rows) == 1
        assert rows[0].name == "Starbucks"
        assert rows[0].transaction_count == 2

    async def test_list_location_filter(self, db_session, make_merchant):
        await make_merchant("Starbucks", "Seattle, WA")
        await make_merchant("Target", "Austin, TX")
        await make_merchant("Amazon")  # no location
        mq = MerchantQueries(db_session)
        items, _, _ = await mq.paginate(
            name=None,
            location="seattle",
            sort_by="name",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert len(items) == 1
        assert items[0].name == "Starbucks"


# ---------------------------------------------------------------------------
# CategoryQueries
# ---------------------------------------------------------------------------


class TestCategoryQueries:
    async def test_find_or_create_for_enrichment_new(self, db_session):
        cq = CategoryQueries(db_session, user_id=1)
        cache: dict = {}
        cid = await cq.find_or_create_for_enrichment("Food & Drink", cache)
        await db_session.commit()
        assert cid is not None
        assert cache["Food & Drink"] == cid

    async def test_find_or_create_for_enrichment_cache_hit(self, db_session):
        cq = CategoryQueries(db_session, user_id=1)
        cache: dict = {}
        cid1 = await cq.find_or_create_for_enrichment("Food & Drink", cache)
        await db_session.commit()
        cid2 = await cq.find_or_create_for_enrichment("Food & Drink", cache)
        assert cid1 == cid2

    async def test_find_or_create_subcategory_for_enrichment(self, db_session):
        cq = CategoryQueries(db_session, user_id=1)
        cat_cache: dict = {}
        sub_cache: dict = {}
        cid = await cq.find_or_create_for_enrichment("Food & Drink", cat_cache)
        await db_session.commit()
        sid = await cq.find_or_create_subcategory_for_enrichment(
            cid, "Restaurants", sub_cache
        )
        await db_session.commit()
        assert sid is not None
        assert (cid, "Restaurants") in sub_cache

    async def test_find_or_create_subcategory_cache_hit(self, db_session):
        cq = CategoryQueries(db_session, user_id=1)
        cat_cache: dict = {}
        sub_cache: dict = {}
        cid = await cq.find_or_create_for_enrichment("Shopping", cat_cache)
        await db_session.commit()
        sid1 = await cq.find_or_create_subcategory_for_enrichment(
            cid, "Online Shopping", sub_cache
        )
        await db_session.commit()
        sid2 = await cq.find_or_create_subcategory_for_enrichment(
            cid, "Online Shopping", sub_cache
        )
        assert sid1 == sid2

    async def test_list_all(self, db_session):
        cq = CategoryQueries(db_session, user_id=1)
        cat_cache: dict = {}
        sub_cache: dict = {}
        cid = await cq.find_or_create_for_enrichment("Food & Drink", cat_cache)
        await db_session.commit()
        await cq.find_or_create_subcategory_for_enrichment(
            cid, "Restaurants", sub_cache
        )
        await cq.find_or_create_subcategory_for_enrichment(
            cid, "Coffee & Tea", sub_cache
        )
        await db_session.commit()
        rows = await cq.list_all()
        assert len(rows) == 2
        sub_names = {r.sub for r in rows}
        assert sub_names == {"Restaurants", "Coffee & Tea"}

    async def test_list_with_stats_category_filter(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat1, sub1 = await make_category("Food & Drink", "Restaurants")
        cat2, sub2 = await make_category("Shopping", "Online Shopping")
        await make_transaction(
            acct.id, amount=Decimal("-30.00"), subcategory_id=sub1.id
        )
        await make_transaction(
            acct.id, amount=Decimal("-50.00"), subcategory_id=sub2.id
        )
        cq = CategoryQueries(db_session)
        rows = await cq.list_with_stats(
            date_from=None,
            date_to=None,
            category="food",
            subcategory=None,
            sort_by="category",
            sort_dir="asc",
        )
        assert len(rows) == 1
        assert rows[0].category == "Food & Drink"

    async def test_list_with_stats_date_range(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Restaurants")
        await make_transaction(
            acct.id,
            amount=Decimal("-30.00"),
            txn_date=date(2024, 1, 15),
            subcategory_id=sub.id,
        )
        await make_transaction(
            acct.id,
            amount=Decimal("-50.00"),
            txn_date=date(2024, 3, 10),
            subcategory_id=sub.id,
        )
        cq = CategoryQueries(db_session)
        rows = await cq.list_with_stats(
            date_from=date(2024, 2, 1),
            date_to=None,
            category=None,
            subcategory=None,
            sort_by="category",
            sort_dir="asc",
        )
        assert len(rows) == 1
        assert rows[0].transaction_count == 1
        assert rows[0].total_amount == Decimal("-50.00")


# ---------------------------------------------------------------------------
# TransactionQueries
# ---------------------------------------------------------------------------


class TestTransactionQueries:
    async def test_build_conditions_date_range(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(
            date_from=date(2024, 1, 1),
            date_to=date(2024, 1, 31),
        )
        assert len(conds) == 2

    async def test_build_conditions_merchant_substring(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(merchant="starbucks")
        assert len(conds) == 1

    async def test_build_conditions_uncategorized(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(uncategorized=True)
        assert len(conds) == 1

    async def test_build_conditions_is_recurring(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(is_recurring=True)
        assert len(conds) == 1

    async def test_build_conditions_description(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(description="coffee")
        assert len(conds) == 1

    async def test_build_conditions_amount_range(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(
            amount_min=Decimal("-100"), amount_max=Decimal("-10")
        )
        assert len(conds) == 2

    async def test_build_conditions_category(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(category="Food")
        assert len(conds) == 1

    async def test_build_conditions_account(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(account=["Checking"])
        assert len(conds) == 1

    async def test_build_conditions_import_id(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(import_id=42)
        assert len(conds) == 1

    async def test_list_filter_by_description(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        await make_transaction(acct.id, description="Coffee Run")
        await make_transaction(acct.id, description="Grocery Shopping")
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(description="coffee")
        items, _, _ = await txq.list(
            conds, sort_by="date", sort_dir="desc", limit=50, after_id=None
        )
        assert len(items) == 1
        assert "Coffee" in items[0].description

    async def test_count_all(self, db_session, make_account, make_transaction):
        acct = await make_account()
        await make_transaction(acct.id)
        await make_transaction(acct.id)
        txq = TransactionQueries(db_session)
        n = await txq.count([])
        assert n == 2

    async def test_count_with_date_filter(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        await make_transaction(acct.id, txn_date=date(2024, 1, 10))
        await make_transaction(acct.id, txn_date=date(2024, 2, 10))
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(date_from=date(2024, 2, 1))
        n = await txq.count(conds)
        assert n == 1

    async def test_list_sorted_by_date_desc(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        await make_transaction(acct.id, txn_date=date(2024, 1, 1))
        await make_transaction(acct.id, txn_date=date(2024, 3, 1))
        await make_transaction(acct.id, txn_date=date(2024, 2, 1))
        txq = TransactionQueries(db_session)
        items, _, _ = await txq.list(
            [], sort_by="date", sort_dir="desc", limit=50, after_id=None
        )
        dates = [tx.date for tx in items]
        assert dates == sorted(dates, reverse=True)

    async def test_list_cursor_pagination(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        for i in range(1, 6):
            await make_transaction(acct.id, txn_date=date(2024, 1, i))
        txq = TransactionQueries(db_session)
        page1, has_more, cursor = await txq.list(
            [], sort_by="date", sort_dir="desc", limit=3, after_id=None
        )
        assert len(page1) == 3
        assert has_more is True
        page2, has_more2, _ = await txq.list(
            [], sort_by="date", sort_dir="desc", limit=3, after_id=cursor
        )
        assert len(page2) == 2
        assert has_more2 is False
        ids1 = {tx.id for tx in page1}
        ids2 = {tx.id for tx in page2}
        assert ids1.isdisjoint(ids2)

    async def test_get_by_id_missing(self, db_session):
        txq = TransactionQueries(db_session)
        result = await txq.get_by_id(99999)
        assert result is None

    async def test_get_by_id_with_relations(
        self, db_session, make_account, make_merchant, make_category, make_transaction
    ):
        acct = await make_account()
        merchant = await make_merchant("Starbucks")
        cat, sub = await make_category("Food & Drink", "Coffee & Tea")
        tx = await make_transaction(
            acct.id, merchant_id=merchant.id, subcategory_id=sub.id
        )
        txq = TransactionQueries(db_session)
        result = await txq.get_by_id(tx.id)
        assert result is not None
        assert result.merchant.name == "Starbucks"
        assert result.subcategory.name == "Coffee & Tea"
        assert result.subcategory.category.name == "Food & Drink"
        assert result.account.name == "Checking"

    async def test_find_or_create_merchant(self, db_session):
        txq = TransactionQueries(db_session, user_id=1)
        m = await txq.find_or_create_merchant("Target")
        await db_session.commit()
        assert m.id is not None
        m2 = await txq.find_or_create_merchant("Target")
        assert m.id == m2.id

    async def test_find_or_create_category(self, db_session):
        txq = TransactionQueries(db_session, user_id=1)
        cat = await txq.find_or_create_category("Shopping")
        await db_session.commit()
        cat2 = await txq.find_or_create_category("Shopping")
        assert cat.id == cat2.id

    async def test_find_or_create_subcategory(self, db_session):
        txq = TransactionQueries(db_session, user_id=1)
        cat = await txq.find_or_create_category("Shopping")
        await db_session.commit()
        sub = await txq.find_or_create_subcategory(cat.id, "Online Shopping")
        await db_session.commit()
        sub2 = await txq.find_or_create_subcategory(cat.id, "Online Shopping")
        assert sub.id == sub2.id

    async def test_get_by_ids_returns_transactions(
        self, db_session, make_account, make_merchant, make_category, make_transaction
    ):
        acct = await make_account()
        merchant = await make_merchant("Starbucks")
        cat, sub = await make_category("Food & Drink", "Coffee & Tea")
        tx1 = await make_transaction(
            acct.id, merchant_id=merchant.id, subcategory_id=sub.id
        )
        tx2 = await make_transaction(acct.id)
        txq = TransactionQueries(db_session)
        results = await txq.get_by_ids([tx1.id, tx2.id])
        assert len(results) == 2
        assert {r.id for r in results} == {tx1.id, tx2.id}
        # Relations eagerly loaded
        enriched = next(r for r in results if r.id == tx1.id)
        assert enriched.merchant.name == "Starbucks"
        assert enriched.subcategory.name == "Coffee & Tea"
        assert enriched.account.name == "Checking"

    async def test_get_by_ids_empty_list(self, db_session):
        txq = TransactionQueries(db_session)
        results = await txq.get_by_ids([])
        assert results == []

    async def test_get_by_ids_ignores_missing(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        tx = await make_transaction(acct.id)
        txq = TransactionQueries(db_session)
        results = await txq.get_by_ids([tx.id, 99999])
        assert len(results) == 1
        assert results[0].id == tx.id

    async def test_build_conditions_cardholder(self, db_session):
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(cardholder="1234")
        assert len(conds) == 1

    async def test_filter_by_cardholder_card_number(
        self, db_session, make_account, make_cardholder, make_transaction
    ):
        acct = await make_account()
        ch = await make_cardholder("1234")
        await make_transaction(acct.id, cardholder_id=ch.id, description="Card tx")
        await make_transaction(acct.id, description="No card tx")
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(cardholder="1234")
        items, _, _ = await txq.list(
            conds, sort_by="date", sort_dir="desc", limit=50, after_id=None
        )
        assert len(items) == 1
        assert items[0].description == "Card tx"

    async def test_filter_by_cardholder_name(
        self, db_session, make_account, make_cardholder, make_transaction
    ):
        acct = await make_account()
        ch = await make_cardholder("9999", name="Alice")
        await make_transaction(acct.id, cardholder_id=ch.id, description="Alice tx")
        await make_transaction(acct.id, description="No card tx")
        txq = TransactionQueries(db_session)
        conds = txq.build_conditions(cardholder="alice")
        items, _, _ = await txq.list(
            conds, sort_by="date", sort_dir="desc", limit=50, after_id=None
        )
        assert len(items) == 1
        assert items[0].description == "Alice tx"


# ---------------------------------------------------------------------------
# CardHolderQueries
# ---------------------------------------------------------------------------


class TestCardHolderQueries:
    async def test_find_or_create_new(self, db_session):
        chq = CardHolderQueries(db_session, user_id=1)
        cache: dict[str, int] = {}
        ch_id = await chq.find_or_create_for_enrichment("1234", cache)
        await db_session.commit()
        assert ch_id is not None
        assert cache["1234"] == ch_id

    async def test_find_or_create_existing(self, db_session, make_cardholder):
        ch = await make_cardholder("5678")
        chq = CardHolderQueries(db_session)
        cache: dict[str, int] = {}
        ch_id = await chq.find_or_create_for_enrichment("5678", cache)
        await db_session.commit()
        assert ch_id == ch.id

    async def test_find_or_create_uses_cache(self, db_session):
        chq = CardHolderQueries(db_session, user_id=1)
        cache: dict[str, int] = {}
        id1 = await chq.find_or_create_for_enrichment("9999", cache)
        await db_session.commit()
        id2 = await chq.find_or_create_for_enrichment("9999", cache)
        assert id1 == id2
        assert cache["9999"] == id1

    async def test_get_by_id_found(self, db_session, make_cardholder):
        ch = await make_cardholder("1234", name="Alice")
        chq = CardHolderQueries(db_session)
        result = await chq.get_by_id(ch.id)
        assert result is not None
        assert result.card_number == "1234"
        assert result.name == "Alice"

    async def test_get_by_id_not_found(self, db_session):
        chq = CardHolderQueries(db_session)
        result = await chq.get_by_id(99999)
        assert result is None

    async def test_update_name_and_card_number(self, db_session, make_cardholder):
        ch = await make_cardholder("1234", name="Old Name")
        chq = CardHolderQueries(db_session)
        chq.update(ch, name="New Name", card_number="5678")
        await db_session.commit()
        await db_session.refresh(ch)
        assert ch.name == "New Name"
        assert ch.card_number == "5678"

    async def test_paginate_empty(self, db_session):
        chq = CardHolderQueries(db_session)
        items, has_more, cursor = await chq.paginate(
            name=None,
            card_number=None,
            sort_by="card_number",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert items == []
        assert has_more is False
        assert cursor is None

    async def test_paginate_with_stats(
        self, db_session, make_account, make_cardholder, make_transaction
    ):
        acct = await make_account()
        ch = await make_cardholder("1234", name="Alice")
        await make_transaction(acct.id, cardholder_id=ch.id, amount=Decimal("-10.00"))
        await make_transaction(acct.id, cardholder_id=ch.id, amount=Decimal("-20.00"))
        chq = CardHolderQueries(db_session)
        items, has_more, cursor = await chq.paginate(
            name=None,
            card_number=None,
            sort_by="card_number",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert len(items) == 1
        assert items[0].card_number == "1234"
        assert items[0].name == "Alice"
        assert items[0].transaction_count == 2
        assert items[0].total_amount == Decimal("-30.00")

    async def test_paginate_filter_card_number(self, db_session, make_cardholder):
        await make_cardholder("1234")
        await make_cardholder("5678")
        chq = CardHolderQueries(db_session)
        items, _, _ = await chq.paginate(
            name=None,
            card_number="12",
            sort_by="card_number",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert len(items) == 1
        assert items[0].card_number == "1234"

    async def test_paginate_filter_name(self, db_session, make_cardholder):
        await make_cardholder("1234", name="Alice")
        await make_cardholder("5678", name="Bob")
        chq = CardHolderQueries(db_session)
        items, _, _ = await chq.paginate(
            name="alic",
            card_number=None,
            sort_by="name",
            sort_dir="asc",
            limit=50,
            after_id=None,
        )
        assert len(items) == 1
        assert items[0].name == "Alice"

    async def test_get_with_stats(
        self, db_session, make_account, make_cardholder, make_transaction
    ):
        acct = await make_account()
        ch = await make_cardholder("4321")
        await make_transaction(acct.id, cardholder_id=ch.id, amount=Decimal("-50.00"))
        chq = CardHolderQueries(db_session)
        row = await chq.get_with_stats(ch.id)
        assert row.id == ch.id
        assert row.transaction_count == 1
        assert row.total_amount == Decimal("-50.00")

    async def test_paginate_cursor_pagination(self, db_session, make_cardholder):
        for i in range(1, 6):
            await make_cardholder(f"{i:04d}")
        chq = CardHolderQueries(db_session)
        page1, has_more, cursor = await chq.paginate(
            name=None,
            card_number=None,
            sort_by="card_number",
            sort_dir="asc",
            limit=3,
            after_id=None,
        )
        assert len(page1) == 3
        assert has_more is True
        assert cursor is not None
        page2, has_more2, _ = await chq.paginate(
            name=None,
            card_number=None,
            sort_by="card_number",
            sort_dir="asc",
            limit=3,
            after_id=cursor,
        )
        assert len(page2) == 2
        assert has_more2 is False
        ids1 = {r.id for r in page1}
        ids2 = {r.id for r in page2}
        assert ids1.isdisjoint(ids2)


# ---------------------------------------------------------------------------
# AnalyticsQueries
# ---------------------------------------------------------------------------


class TestAnalyticsQueries:
    async def test_list_months(self, db_session, make_account, make_transaction):
        acct = await make_account()
        await make_transaction(acct.id, txn_date=date(2024, 3, 15))
        await make_transaction(acct.id, txn_date=date(2024, 1, 10))
        await make_transaction(acct.id, txn_date=date(2024, 3, 20))
        aq = AnalyticsQueries(db_session)
        months = await aq.list_months()
        assert months == ["2024-03", "2024-01"]  # desc order

    async def test_get_month_stats(self, db_session, make_account, make_transaction):
        acct = await make_account()
        await make_transaction(
            acct.id, amount=Decimal("1000.00"), txn_date=date(2024, 1, 5)
        )
        await make_transaction(
            acct.id, amount=Decimal("-200.00"), txn_date=date(2024, 1, 10)
        )
        await make_transaction(
            acct.id, amount=Decimal("-50.00"), txn_date=date(2024, 1, 20)
        )
        aq = AnalyticsQueries(db_session)
        stats = await aq.get_month_stats("2024-01")
        assert stats["transaction_count"] == 3
        assert stats["income"] == Decimal("1000.00")
        assert stats["expenses"] == Decimal("-250.00")

    async def test_get_overview_summary(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account()
        await make_transaction(
            acct.id, amount=Decimal("2000.00"), txn_date=date(2024, 1, 1)
        )
        await make_transaction(
            acct.id, amount=Decimal("-500.00"), txn_date=date(2024, 1, 2)
        )
        aq = AnalyticsQueries(db_session)
        summary = await aq.get_overview_summary()
        assert summary["transaction_count"] == 2
        assert summary["income"] == Decimal("2000.00")
        assert summary["expenses"] == Decimal("-500.00")
        assert summary["net"] == Decimal("1500.00")

    async def test_get_category_breakdown(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Restaurants")
        await make_transaction(
            acct.id,
            amount=Decimal("-50.00"),
            txn_date=date(2024, 1, 15),
            subcategory_id=sub.id,
        )
        await make_transaction(
            acct.id, amount=Decimal("1000.00"), txn_date=date(2024, 1, 5)
        )  # income, excluded
        aq = AnalyticsQueries(db_session)
        rows = await aq.get_category_breakdown("2024-01")
        assert len(rows) == 1
        assert rows[0].category == "Food & Drink"
        assert rows[0].subcategory == "Restaurants"
        assert rows[0].total == Decimal("-50.00")

    async def test_get_income_by_merchant(
        self, db_session, make_account, make_merchant, make_transaction
    ):
        acct = await make_account()
        m = await make_merchant("Employer Inc")
        await make_transaction(acct.id, amount=Decimal("3000.00"), merchant_id=m.id)
        await make_transaction(acct.id, amount=Decimal("-100.00"))  # expense, excluded
        aq = AnalyticsQueries(db_session)
        rows = await aq.get_income_by_merchant()
        assert len(rows) == 1
        assert rows[0].name == "Employer Inc"
        assert rows[0].total == Decimal("3000.00")

    async def test_get_expenses_by_category(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Restaurants")
        await make_transaction(acct.id, amount=Decimal("-75.00"), subcategory_id=sub.id)
        await make_transaction(acct.id, amount=Decimal("1000.00"))  # income, excluded
        aq = AnalyticsQueries(db_session)
        rows = await aq.get_expenses_by_category()
        assert len(rows) == 1
        assert rows[0].name == "Food & Drink"
        assert rows[0].total == Decimal("-75.00")

    async def test_get_recurring_transactions(
        self, db_session, make_account, make_merchant, make_transaction
    ):
        acct = await make_account()
        m = await make_merchant("Netflix")
        await make_transaction(acct.id, merchant_id=m.id, is_recurring=True)
        await make_transaction(acct.id, is_recurring=False)  # non-recurring, excluded
        aq = AnalyticsQueries(db_session)
        rows = await aq.get_recurring_transactions()
        assert len(rows) == 1
        assert rows[0].merchant_name == "Netflix"


# ---------------------------------------------------------------------------
# AnalyticsQueries — yearly
# ---------------------------------------------------------------------------


class TestAnalyticsQueriesYearly:
    async def test_list_years_empty(self, db_session):
        aq = AnalyticsQueries(db_session)
        years = await aq.list_years()
        assert years == []

    async def test_list_years(self, db_session, make_account, make_transaction):
        acct = await make_account()
        await make_transaction(acct.id, txn_date=date(2023, 5, 10))
        await make_transaction(acct.id, txn_date=date(2024, 11, 20))
        aq = AnalyticsQueries(db_session)
        years = await aq.list_years()
        assert "2023" in years
        assert "2024" in years
        assert years.index("2024") < years.index("2023")  # descending

    async def test_get_year_stats(self, db_session, make_account, make_transaction):
        acct = await make_account()
        await make_transaction(
            acct.id, amount=Decimal("6000.00"), txn_date=date(2024, 3, 1)
        )
        await make_transaction(
            acct.id, amount=Decimal("-900.00"), txn_date=date(2024, 7, 15)
        )
        aq = AnalyticsQueries(db_session)
        stats = await aq.get_year_stats("2024")
        assert stats["transaction_count"] == 2
        assert stats["income"] == Decimal("6000.00")
        assert stats["expenses"] == Decimal("-900.00")

    async def test_get_year_stats_empty(self, db_session):
        aq = AnalyticsQueries(db_session)
        stats = await aq.get_year_stats("2099")
        assert stats["transaction_count"] == 0
        assert stats["income"] == Decimal(0)
        assert stats["expenses"] == Decimal(0)

    async def test_get_year_category_breakdown(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Groceries")
        await make_transaction(
            acct.id,
            amount=Decimal("-150.00"),
            subcategory_id=sub.id,
            txn_date=date(2024, 4, 1),
        )
        await make_transaction(
            acct.id, amount=Decimal("2000.00"), txn_date=date(2024, 4, 1)
        )  # income, excluded
        aq = AnalyticsQueries(db_session)
        rows = await aq.get_year_category_breakdown("2024")
        assert len(rows) == 1
        assert rows[0].category == "Food & Drink"
        assert rows[0].subcategory == "Groceries"
        assert rows[0].total == Decimal("-150.00")


# ---------------------------------------------------------------------------
# BudgetQueries
# ---------------------------------------------------------------------------


class TestBudgetQueries:
    async def test_create_category_budget(self, db_session, make_category):
        cat, _sub = await make_category("Food & Drink", "Restaurants")
        bq = BudgetQueries(db_session, user_id=1)
        budget = await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("300.00")
        )
        await db_session.commit()
        assert budget.id is not None
        assert budget.category_id == cat.id
        assert budget.subcategory_id is None
        assert budget.amount_limit == Decimal("300.00")

    async def test_create_subcategory_budget(self, db_session, make_category):
        _cat, sub = await make_category("Transport", "Fuel")
        bq = BudgetQueries(db_session, user_id=1)
        budget = await bq.create(
            category_id=None, subcategory_id=sub.id, amount_limit=Decimal("100.00")
        )
        await db_session.commit()
        assert budget.subcategory_id == sub.id
        assert budget.category_id is None

    async def test_list_with_spending_zero_by_default(self, db_session, make_category):
        cat, _sub = await make_category()
        bq = BudgetQueries(db_session, user_id=1)
        await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("200.00")
        )
        await db_session.commit()
        rows = await bq.list_with_spending("2024-01")
        assert len(rows) == 1
        assert rows[0].spent == Decimal(0)

    async def test_list_with_spending_counts_transactions(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Restaurants")
        bq = BudgetQueries(db_session, user_id=1)
        await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("500.00")
        )
        await db_session.commit()
        await make_transaction(
            acct.id,
            amount=Decimal("-80.00"),
            subcategory_id=sub.id,
            txn_date=date(2024, 1, 10),
        )
        await make_transaction(
            acct.id,
            amount=Decimal("-120.00"),
            subcategory_id=sub.id,
            txn_date=date(2024, 1, 20),
        )
        rows = await bq.list_with_spending("2024-01")
        assert len(rows) == 1
        assert rows[0].spent == Decimal("200.00")

    async def test_list_with_spending_excludes_other_months(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category()
        bq = BudgetQueries(db_session, user_id=1)
        await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("200.00")
        )
        await db_session.commit()
        # Transaction in a different month
        await make_transaction(
            acct.id,
            amount=Decimal("-50.00"),
            subcategory_id=sub.id,
            txn_date=date(2024, 2, 5),
        )
        rows = await bq.list_with_spending("2024-01")
        assert rows[0].spent == Decimal(0)

    async def test_get_returns_budget(self, db_session, make_category):
        cat, _sub = await make_category()
        bq = BudgetQueries(db_session, user_id=1)
        created = await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("150.00")
        )
        await db_session.commit()
        fetched = await bq.get(created.id)
        assert fetched is not None
        assert fetched.id == created.id

    async def test_get_returns_none_for_missing(self, db_session):
        bq = BudgetQueries(db_session, user_id=1)
        assert await bq.get(99999) is None

    async def test_update_budget(self, db_session, make_category):
        cat, _sub = await make_category()
        bq = BudgetQueries(db_session, user_id=1)
        budget = await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("100.00")
        )
        await db_session.commit()
        bq.update(budget, Decimal("250.00"))
        await db_session.commit()
        refreshed = await bq.get(budget.id)
        assert refreshed is not None
        assert refreshed.amount_limit == Decimal("250.00")

    async def test_delete_budget(self, db_session, make_category):
        cat, _sub = await make_category()
        bq = BudgetQueries(db_session, user_id=1)
        budget = await bq.create(
            category_id=cat.id, subcategory_id=None, amount_limit=Decimal("100.00")
        )
        await db_session.commit()
        deleted = await bq.delete(budget.id)
        await db_session.commit()
        assert deleted is True
        assert await bq.get(budget.id) is None

    async def test_delete_missing_returns_false(self, db_session):
        bq = BudgetQueries(db_session, user_id=1)
        assert await bq.delete(99999) is False

    async def test_get_spending_averages_category(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        cat, sub = await make_category("Food & Drink", "Restaurants")
        # 2 months of spending: $300 total → avg $150/month
        for month in [1, 2]:
            await make_transaction(
                acct.id,
                amount=Decimal("-150.00"),
                subcategory_id=sub.id,
                txn_date=date(2024, month, 15),
            )
        bq = BudgetQueries(db_session, user_id=1)
        rows = await bq.get_spending_averages(["2024-01", "2024-02"], scope="category")
        assert len(rows) == 1
        assert rows[0].name == "Food & Drink"
        assert float(rows[0].avg_monthly) == pytest.approx(150.0)

    async def test_get_spending_averages_subcategory(
        self, db_session, make_account, make_category, make_transaction
    ):
        acct = await make_account()
        _cat, sub = await make_category("Food & Drink", "Groceries")
        await make_transaction(
            acct.id,
            amount=Decimal("-240.00"),
            subcategory_id=sub.id,
            txn_date=date(2024, 1, 10),
        )
        bq = BudgetQueries(db_session, user_id=1)
        rows = await bq.get_spending_averages(["2024-01"], scope="subcategory")
        assert len(rows) == 1
        assert rows[0].name == "Groceries"
        assert float(rows[0].avg_monthly) == pytest.approx(240.0)

    async def test_get_spending_averages_empty_months(self, db_session):
        bq = BudgetQueries(db_session, user_id=1)
        rows = await bq.get_spending_averages([], scope="category")
        assert rows == []


# ---------------------------------------------------------------------------
# TransactionQueries.match_transfers
# ---------------------------------------------------------------------------


class TestMatchTransfers:
    async def test_links_valid_pair(self, db_session, make_account, make_transaction):
        acct1 = await make_account("Checking")
        acct2 = await make_account("Savings")
        debit = await make_transaction(
            acct1.id,
            amount=Decimal("-500.00"),
            txn_date=date(2024, 3, 1),
            payment_channel="transfer",
        )
        credit = await make_transaction(
            acct2.id,
            amount=Decimal("500.00"),
            txn_date=date(2024, 3, 2),
            payment_channel="transfer",
        )
        tq = TransactionQueries(db_session, user_id=1)
        pairs = await tq.match_transfers()
        await db_session.commit()
        await db_session.refresh(debit)
        await db_session.refresh(credit)
        assert pairs == 1
        assert debit.linked_transaction_id == credit.id
        assert credit.linked_transaction_id == debit.id

    async def test_does_not_link_beyond_5_days(
        self, db_session, make_account, make_transaction
    ):
        acct1 = await make_account("Checking")
        acct2 = await make_account("Savings")
        debit = await make_transaction(
            acct1.id,
            amount=Decimal("-500.00"),
            txn_date=date(2024, 3, 1),
            payment_channel="transfer",
        )
        credit = await make_transaction(
            acct2.id,
            amount=Decimal("500.00"),
            txn_date=date(2024, 3, 8),  # 7 days later
            payment_channel="transfer",
        )
        tq = TransactionQueries(db_session, user_id=1)
        pairs = await tq.match_transfers()
        await db_session.commit()
        await db_session.refresh(debit)
        await db_session.refresh(credit)
        assert pairs == 0
        assert debit.linked_transaction_id is None
        assert credit.linked_transaction_id is None

    async def test_does_not_link_same_account(
        self, db_session, make_account, make_transaction
    ):
        acct = await make_account("Checking")
        debit = await make_transaction(
            acct.id,
            amount=Decimal("-500.00"),
            txn_date=date(2024, 3, 1),
            payment_channel="transfer",
        )
        credit = await make_transaction(
            acct.id,
            amount=Decimal("500.00"),
            txn_date=date(2024, 3, 1),
            payment_channel="transfer",
        )
        tq = TransactionQueries(db_session, user_id=1)
        pairs = await tq.match_transfers()
        await db_session.commit()
        await db_session.refresh(debit)
        await db_session.refresh(credit)
        assert pairs == 0
        assert debit.linked_transaction_id is None
        assert credit.linked_transaction_id is None

    async def test_is_idempotent(self, db_session, make_account, make_transaction):
        acct1 = await make_account("Checking")
        acct2 = await make_account("Savings")
        await make_transaction(
            acct1.id,
            amount=Decimal("-200.00"),
            txn_date=date(2024, 3, 1),
            payment_channel="transfer",
        )
        await make_transaction(
            acct2.id,
            amount=Decimal("200.00"),
            txn_date=date(2024, 3, 2),
            payment_channel="transfer",
        )
        tq = TransactionQueries(db_session, user_id=1)
        pairs1 = await tq.match_transfers()
        await db_session.commit()
        # Run again — should not create extra pairs
        pairs2 = await tq.match_transfers()
        await db_session.commit()
        assert pairs1 == 1
        assert pairs2 == 0


# ---------------------------------------------------------------------------
# SimplefinQueries
# ---------------------------------------------------------------------------


class TestSimplefinQueries:
    async def test_get_connection_none_when_empty(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        result = await sfq.get_connection()
        assert result is None

    async def test_upsert_connection_creates_new(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection(
            "https://user:pass@bridge.example.com/v1/TOKEN"
        )
        await db_session.commit()
        assert conn.id is not None
        assert conn.access_url == "https://user:pass@bridge.example.com/v1/TOKEN"
        assert conn.user_id == 1

    async def test_upsert_connection_updates_existing(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn1 = await sfq.upsert_connection("https://original.example.com/v1/OLD")
        await db_session.commit()
        conn2 = await sfq.upsert_connection("https://updated.example.com/v1/NEW")
        await db_session.commit()
        assert conn1.id == conn2.id
        assert conn2.access_url == "https://updated.example.com/v1/NEW"

    async def test_delete_connection_removes_it(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.commit()
        deleted = await sfq.delete_connection()
        await db_session.commit()
        assert deleted is True
        result = await sfq.get_connection()
        assert result is None

    async def test_delete_connection_returns_false_when_missing(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        result = await sfq.delete_connection()
        assert result is False

    async def test_create_sync_and_get_sync(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync = await sfq.create_sync(conn.id, row_count=42)
        await db_session.commit()
        fetched = await sfq.get_sync(sync.id)
        assert fetched is not None
        assert fetched.id == sync.id
        assert fetched.row_count == 42
        assert fetched.status == "in-progress"
        assert fetched.enriched_rows == 0
        assert fetched.skipped_duplicates == 0

    async def test_mark_sync_complete(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync = await sfq.create_sync(conn.id, row_count=5)
        await db_session.commit()
        await sfq.mark_sync_complete(sync.id)
        await db_session.commit()
        await db_session.refresh(sync)
        assert sync.status == "complete"

    async def test_mark_sync_failed(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync = await sfq.create_sync(conn.id, row_count=5)
        await db_session.commit()
        await sfq.mark_sync_failed(sync.id)
        await db_session.commit()
        await db_session.refresh(sync)
        assert sync.status == "failed"

    async def test_increment_sync_enriched(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync = await sfq.create_sync(conn.id, row_count=10)
        await db_session.commit()
        await sfq.increment_sync_enriched(sync.id, 3)
        await db_session.commit()
        await sfq.increment_sync_enriched(sync.id, 4)
        await db_session.commit()
        await db_session.refresh(sync)
        assert sync.enriched_rows == 7

    async def test_set_sync_skipped(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync = await sfq.create_sync(conn.id, row_count=10)
        await db_session.commit()
        await sfq.set_sync_skipped(sync.id, 6)
        await db_session.commit()
        await db_session.refresh(sync)
        assert sync.skipped_duplicates == 6

    async def test_update_connection_cursor(self, db_session):
        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.commit()
        cursor_ts = 1700000000
        await sfq.update_connection_cursor(conn.id, cursor_ts)
        await db_session.commit()
        await db_session.refresh(conn)
        assert conn.last_cursor == cursor_ts
        assert conn.last_synced_at is not None

    async def test_list_syncs_ordered_by_most_recent(self, db_session):
        from datetime import datetime

        sfq = SimplefinQueries(db_session, user_id=1)
        conn = await sfq.upsert_connection("https://example.com/v1/TOKEN")
        await db_session.flush()
        sync1 = SimplefinSync(
            user_id=1,
            connection_id=conn.id,
            synced_at=datetime(2024, 1, 1),
            row_count=1,
            status="complete",
        )
        sync2 = SimplefinSync(
            user_id=1,
            connection_id=conn.id,
            synced_at=datetime(2024, 3, 1),
            row_count=2,
            status="in-progress",
        )
        db_session.add(sync1)
        db_session.add(sync2)
        await db_session.commit()
        syncs = await sfq.list_syncs()
        assert len(syncs) == 2
        # Most recent first
        assert syncs[0].synced_at > syncs[1].synced_at


# ---------------------------------------------------------------------------
# AccountQueries — SimpleFIN helpers
# ---------------------------------------------------------------------------


class TestAccountQueriesSimplefin:
    async def test_find_or_create_for_simplefin_creates_new(self, db_session):
        aq = AccountQueries(db_session, user_id=1)
        acct = await aq.find_or_create_for_simplefin(
            "sfin-123", "My Checking", "Big Bank"
        )
        await db_session.commit()
        assert acct.id is not None
        assert acct.name == "My Checking"
        assert acct.simplefin_account_id == "sfin-123"
        assert acct.institution == "Big Bank"

    async def test_find_or_create_for_simplefin_finds_by_sfin_id(self, db_session):
        aq = AccountQueries(db_session, user_id=1)
        acct1 = await aq.find_or_create_for_simplefin("sfin-abc", "Savings", None)
        await db_session.commit()
        acct2 = await aq.find_or_create_for_simplefin("sfin-abc", "Savings", None)
        await db_session.commit()
        assert acct1.id == acct2.id

    async def test_find_or_create_for_simplefin_falls_back_to_name(self, db_session):
        from budget.models import Account

        # Create account with no simplefin_account_id
        existing = Account(name="Checking", user_id=1)
        db_session.add(existing)
        await db_session.commit()

        aq = AccountQueries(db_session, user_id=1)
        found = await aq.find_or_create_for_simplefin("sfin-new", "Checking", None)
        await db_session.commit()
        # Should match the existing account by name and set its sfin id
        assert found.id == existing.id
        assert found.simplefin_account_id == "sfin-new"

    async def test_find_or_create_for_simplefin_creates_when_no_match(self, db_session):
        from budget.models import Account

        # Existing account with a different name
        existing = Account(name="Other Account", user_id=1)
        db_session.add(existing)
        await db_session.commit()

        aq = AccountQueries(db_session, user_id=1)
        new_acct = await aq.find_or_create_for_simplefin(
            "sfin-xyz", "My New Account", "Some Bank"
        )
        await db_session.commit()
        assert new_acct.id != existing.id
        assert new_acct.name == "My New Account"
        assert new_acct.simplefin_account_id == "sfin-xyz"


# ---------------------------------------------------------------------------
# ForecastQueries
# ---------------------------------------------------------------------------


class TestForecastQueries:
    async def test_empty_database_returns_empty_projection(self, db_session):
        from budget.query import ForecastQueries

        fq = ForecastQueries(db_session, user_id=1)
        result = await fq.get_current_month_projection()
        assert result["fixed_categories"] == []
        assert result["variable_categories"] == []
        assert result["total_projected"] == "0.00"
        assert result["days_elapsed"] >= 1
        assert result["days_in_month"] >= 28

    async def test_empty_database_returns_empty_cash_flow(self, db_session):
        from budget.query import ForecastQueries

        fq = ForecastQueries(db_session, user_id=1)
        result = await fq.get_cash_flow_forecast()
        assert len(result) == 3
        for month in result:
            assert month["projected_income"] == "0.00"
            assert month["projected_expenses"] == "0.00"
            assert month["projected_net"] == "0.00"

    async def test_current_month_projection_linear_pace(
        self, db_session, make_account, make_category
    ):
        from datetime import date
        from decimal import Decimal

        from budget.query import ForecastQueries

        today = date.today()
        month_str = today.strftime("%Y-%m")
        acct = await make_account()
        cat, sub = await make_category("Dining", "Restaurants")

        from budget.models import Transaction

        tx = Transaction(
            user_id=1,
            account_id=acct.id,
            date=today,
            description="Dinner",
            amount=Decimal("-100.00"),
            subcategory_id=sub.id,
        )
        db_session.add(tx)
        await db_session.commit()

        fq = ForecastQueries(db_session, user_id=1)
        result = await fq.get_current_month_projection()
        assert result["month"] == month_str
        # Non-recurring transaction appears in variable_categories
        assert len(result["variable_categories"]) == 1
        row = result["variable_categories"][0]
        assert row["category"] == "Dining"
        assert Decimal(row["spent"]) == Decimal("-100.00")
        # Projected should be >= spent (month not yet over)
        assert Decimal(row["projected"]) <= Decimal("-100.00")

    async def test_over_budget_flag(self, db_session, make_account, make_category):
        from datetime import date
        from decimal import Decimal

        from budget.models import Budget, Transaction
        from budget.query import ForecastQueries

        today = date.today()
        acct = await make_account()
        cat, sub = await make_category("Dining", "Restaurants")

        # Add a transaction that will likely project over a very small budget
        tx = Transaction(
            user_id=1,
            account_id=acct.id,
            date=today,
            description="Big Dinner",
            amount=Decimal("-300.00"),
            subcategory_id=sub.id,
        )
        db_session.add(tx)
        budget = Budget(user_id=1, category_id=cat.id, amount_limit=Decimal("10.00"))
        db_session.add(budget)
        await db_session.commit()

        fq = ForecastQueries(db_session, user_id=1)
        result = await fq.get_current_month_projection()
        # Non-recurring transaction appears in variable_categories
        row = next(
            r for r in result["variable_categories"] if r["category"] == "Dining"
        )
        assert row["over_budget"] is True
        assert row["budget"] == "-10.00"

    async def test_cash_flow_forecast_has_three_months(self, db_session):
        from budget.query import ForecastQueries

        fq = ForecastQueries(db_session, user_id=1)
        result = await fq.get_cash_flow_forecast()
        assert len(result) == 3

    async def test_month_offset_helper(self):
        from budget.query import ForecastQueries

        assert ForecastQueries._month_offset("2024-01", -1) == "2023-12"
        assert ForecastQueries._month_offset("2024-01", 1) == "2024-02"
        assert ForecastQueries._month_offset("2024-12", 1) == "2025-01"
        assert ForecastQueries._month_offset("2024-03", -3) == "2023-12"
