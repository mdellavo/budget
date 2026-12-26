from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Row, and_, case, delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .dialect import format_date, upsert_insert
from .models import (
    Account,
    AiSummaryCache,
    Budget,
    CardHolder,
    Category,
    CsvImport,
    EnrichmentBatch,
    Merchant,
    SimplefinConnection,
    SimplefinSync,
    Subcategory,
    Tag,
    Transaction,
    TransactionAlert,
    transaction_tags,
)


def _paginate(rows: Sequence, limit: int) -> tuple[list, bool, int | None]:
    """Shared keyset-cursor pagination helper used by all paginated query methods."""
    has_more = len(rows) > limit
    items = list(rows[:limit])
    next_cursor = items[-1].id if has_more and items else None
    return items, has_more, next_cursor


def _as_date(value: date | str) -> date:
    """Accept ISO date strings from callers; PostgreSQL won't compare DATE to text."""
    return date.fromisoformat(value) if isinstance(value, str) else value


class AnalyticsQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    def _user_filter(self):
        base = [Transaction.is_excluded == False]  # noqa: E712
        if self.user_id is not None:
            base.append(Transaction.user_id == self.user_id)
        return base

    def _transfer_cat_subq(self):
        stmt = select(Category.id).where(Category.name == "Transfer")
        if self.user_id is not None:
            stmt = stmt.where(Category.user_id == self.user_id)
        return stmt.scalar_subquery()

    async def get_recurring_transactions(
        self,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> Sequence:
        stmt = (
            select(
                Transaction.date,
                Transaction.amount,
                Transaction.merchant_id,
                Transaction.description,
                Merchant.name.label("merchant_name"),
                Merchant.location.label("merchant_location"),
                Merchant.website.label("merchant_website"),
                Category.name.label("category_name"),
                Subcategory.name.label("subcategory_name"),
            )
            .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .outerjoin(Category, Subcategory.category_id == Category.id)
            .where(Transaction.is_recurring == True, *self._user_filter())  # noqa: E712
            .order_by(Transaction.date)
        )
        if date_from is not None:
            stmt = stmt.where(Transaction.date >= _as_date(date_from))
        if date_to is not None:
            stmt = stmt.where(Transaction.date <= _as_date(date_to))
        rows = (await self.db.execute(stmt)).all()
        return rows

    async def list_months(self) -> list[str]:
        stmt = (
            select(format_date("%Y-%m", Transaction.date).label("month"))
            .where(*self._user_filter())
            .group_by(format_date("%Y-%m", Transaction.date))
            .order_by(text("month DESC"))
        )
        rows = (await self.db.execute(stmt)).all()
        return [r.month for r in rows]

    async def _get_period_stats(self, period_filter: object) -> dict:
        user_filters = self._user_filter()
        transfer_filter = or_(
            Subcategory.category_id.is_(None),
            ~Subcategory.category_id.in_(self._transfer_cat_subq()),
        )
        transaction_count = (
            await self.db.scalar(
                select(func.count(Transaction.id)).where(period_filter, *user_filters)  # type: ignore[arg-type]
            )
            or 0
        )
        income = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .select_from(Transaction)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(period_filter, Transaction.amount > 0, *user_filters, transfer_filter)  # type: ignore[arg-type]
        ) or Decimal(0)
        expenses = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .select_from(Transaction)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(period_filter, Transaction.amount < 0, *user_filters, transfer_filter)  # type: ignore[arg-type]
        ) or Decimal(0)
        return {
            "transaction_count": transaction_count,
            "income": income,
            "expenses": expenses,
        }

    async def get_month_stats(self, month: str) -> dict:
        return await self._get_period_stats(
            format_date("%Y-%m", Transaction.date) == month
        )

    async def get_category_breakdown(self, month: str) -> Sequence:
        month_filter = format_date("%Y-%m", Transaction.date) == month
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("category"),
                    func.coalesce(Subcategory.name, "Uncategorized").label(
                        "subcategory"
                    ),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    month_filter,
                    Transaction.amount < 0,
                    *self._user_filter(),
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name, Subcategory.name)
                .order_by(func.sum(Transaction.amount).asc())
            )
        ).all()
        return rows

    async def list_years(self) -> list[str]:
        stmt = (
            select(format_date("%Y", Transaction.date).label("year"))
            .where(*self._user_filter())
            .group_by(format_date("%Y", Transaction.date))
            .order_by(text("year DESC"))
        )
        rows = (await self.db.execute(stmt)).all()
        return [r.year for r in rows]

    async def get_year_stats(self, year: str) -> dict:
        return await self._get_period_stats(format_date("%Y", Transaction.date) == year)

    async def get_year_category_breakdown(self, year: str) -> Sequence:
        year_filter = format_date("%Y", Transaction.date) == year
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("category"),
                    func.coalesce(Subcategory.name, "Uncategorized").label(
                        "subcategory"
                    ),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    year_filter,
                    Transaction.amount < 0,
                    *self._user_filter(),
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name, Subcategory.name)
                .order_by(func.sum(Transaction.amount).asc())
            )
        ).all()
        return rows

    async def get_category_trends(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> Sequence:
        month_col = format_date("%Y-%m", Transaction.date)
        stmt = (
            select(
                month_col.label("month"),
                func.coalesce(Category.name, "Uncategorized").label("category"),
                func.sum(Transaction.amount).label("total"),
            )
            .select_from(Transaction)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .outerjoin(Category, Subcategory.category_id == Category.id)
            .where(
                Transaction.amount < 0,
                *self._user_filter(),
                or_(
                    Subcategory.category_id.is_(None),
                    ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                ),
            )
            .group_by(month_col, Category.name)
            .order_by(month_col, Category.name)
        )
        if date_from:
            stmt = stmt.where(month_col >= date_from)
        if date_to:
            stmt = stmt.where(month_col <= date_to)
        return (await self.db.execute(stmt)).all()

    async def get_overview_summary(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict:
        user_filters = self._user_filter()
        date_filters = []
        if date_from:
            date_filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            date_filters.append(Transaction.date <= _as_date(date_to))
        transfer_filter = or_(
            Subcategory.category_id.is_(None),
            ~Subcategory.category_id.in_(self._transfer_cat_subq()),
        )
        transaction_count = (
            await self.db.scalar(
                select(func.count(Transaction.id)).where(*user_filters, *date_filters)
            )
            or 0
        )
        income = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .select_from(Transaction)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(
                Transaction.amount > 0, *user_filters, *date_filters, transfer_filter
            )
        ) or Decimal(0)
        expenses = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .select_from(Transaction)
            .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(
                Transaction.amount < 0, *user_filters, *date_filters, transfer_filter
            )
        ) or Decimal(0)
        net = income + expenses  # expenses is negative; net = income - |expenses|
        return {
            "transaction_count": transaction_count,
            "net": net,
            "income": income,
            "expenses": expenses,
        }

    async def get_income_by_merchant(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> Sequence:
        date_filters = []
        if date_from:
            date_filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            date_filters.append(Transaction.date <= _as_date(date_to))
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Merchant.name, "Other Income").label("name"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .where(
                    Transaction.amount > 0,
                    *self._user_filter(),
                    *date_filters,
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Merchant.name)
                .order_by(func.sum(Transaction.amount).desc())
            )
        ).all()
        return rows

    async def get_income_by_category(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> Sequence:
        date_filters = []
        if date_from:
            date_filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            date_filters.append(Transaction.date <= _as_date(date_to))
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("name"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    Transaction.amount > 0,
                    *self._user_filter(),
                    *date_filters,
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name)
                .order_by(func.sum(Transaction.amount).desc())
            )
        ).all()
        return rows

    async def get_expenses_by_merchant(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> Sequence:
        """Return merchants ranked by total expense (most negative first)."""
        date_filters = []
        if date_from:
            date_filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            date_filters.append(Transaction.date <= _as_date(date_to))
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Merchant.name, Transaction.description).label("name"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .where(
                    Transaction.amount < 0,
                    *self._user_filter(),
                    *date_filters,
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(func.coalesce(Merchant.name, Transaction.description))
                .order_by(func.sum(Transaction.amount).asc())
            )
        ).all()
        return rows

    async def get_expenses_by_category(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> Sequence:
        date_filters = []
        if date_from:
            date_filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            date_filters.append(Transaction.date <= _as_date(date_to))
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("name"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    Transaction.amount < 0,
                    *self._user_filter(),
                    *date_filters,
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name)
                .order_by(func.sum(Transaction.amount))
            )
        ).all()
        return rows


class CategoryQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def list_with_stats(
        self,
        date_from,
        date_to,
        category: str | None,
        subcategory: str | None,
        sort_by: str,
        sort_dir: str,
    ) -> Sequence:
        conditions = []
        if self.user_id is not None:
            conditions.append(Transaction.user_id == self.user_id)
        if date_from:
            conditions.append(Transaction.date >= _as_date(date_from))
        if date_to:
            conditions.append(Transaction.date <= _as_date(date_to))
        if category:
            conditions.append(Category.name.ilike(f"%{category}%"))
        if subcategory:
            conditions.append(Subcategory.name.ilike(f"%{subcategory}%"))

        cat_expr = func.coalesce(Category.name, "Uncategorized")
        sub_expr = func.coalesce(Subcategory.name, "Uncategorized")
        count_expr = func.count(Transaction.id)
        total_expr = func.coalesce(func.sum(Transaction.amount), 0)

        sort_map = {
            "category": cat_expr,
            "subcategory": sub_expr,
            "transaction_count": count_expr,
            "total_amount": total_expr,
        }
        order_expr = sort_map[sort_by]
        order_clause = order_expr.desc() if sort_dir == "desc" else order_expr.asc()  # type: ignore[attr-defined]

        rows = (
            await self.db.execute(
                select(
                    cat_expr.label("category"),
                    sub_expr.label("subcategory"),
                    count_expr.label("transaction_count"),
                    total_expr.label("total_amount"),
                    Category.id.label("category_id"),
                    Category.classification.label("classification"),
                    Subcategory.id.label("subcategory_id"),
                    Subcategory.classification.label("subcategory_classification"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(*conditions)
                .group_by(
                    Category.id,
                    Category.name,
                    Category.classification,
                    Subcategory.id,
                    Subcategory.name,
                    Subcategory.classification,
                )
                .order_by(order_clause)
            )
        ).all()
        return rows

    async def list_all(self) -> Sequence:
        rows = (
            await self.db.execute(
                select(Category.name.label("cat"), Subcategory.name.label("sub"))
                .join(Subcategory, Subcategory.category_id == Category.id)
                .order_by(Category.name, Subcategory.name)
            )
        ).all()
        return rows

    async def find_or_create_for_enrichment(
        self, name: str, cache: dict[str, int]
    ) -> int:
        if name not in cache:
            stmt = select(Category).where(Category.name == name)
            if self.user_id is not None:
                stmt = stmt.where(Category.user_id == self.user_id)
            res = await self.db.execute(stmt)
            c = res.scalar_one_or_none()
            if c is None:
                c = Category(name=name, user_id=self.user_id)
                self.db.add(c)
                await self.db.flush()
            cache[name] = c.id
        return cache[name]

    async def update_classification(
        self, category_id: int, classification: str | None
    ) -> bool:
        result = await self.db.execute(
            update(Category)
            .where(Category.id == category_id, Category.user_id == self.user_id)
            .values(classification=classification)
        )
        return result.rowcount > 0  # type: ignore[attr-defined]

    async def find_or_create_subcategory_for_enrichment(
        self,
        category_id: int,
        name: str,
        cache: dict[tuple, int],
        need_want: str | None = None,
    ) -> int:
        key = (category_id, name)
        if key not in cache:
            res = await self.db.execute(
                select(Subcategory).where(
                    Subcategory.category_id == category_id,
                    Subcategory.name == name,
                )
            )
            sc = res.scalar_one_or_none()
            if sc is None:
                sc = Subcategory(
                    category_id=category_id, name=name, classification=need_want
                )
                self.db.add(sc)
                await self.db.flush()
            elif sc.classification is None and need_want is not None:
                sc.classification = need_want
                await self.db.flush()
            cache[key] = sc.id
        return cache[key]

    async def update_subcategory_classification(
        self, subcategory_id: int, classification: str | None
    ) -> bool:
        result = await self.db.execute(
            update(Subcategory)
            .where(
                Subcategory.id == subcategory_id,
                Subcategory.category_id.in_(
                    select(Category.id).where(Category.user_id == self.user_id)
                ),
            )
            .values(classification=classification)
        )
        return result.rowcount > 0  # type: ignore[attr-defined]

    async def delete_subcategory(self, subcategory_id: int) -> bool:
        sub = await self.db.get(Subcategory, subcategory_id)
        if sub is None:
            return False
        if self.user_id is not None:
            cat = await self.db.get(Category, sub.category_id)
            if cat is None or cat.user_id != self.user_id:
                return False
        await self.db.execute(
            update(Transaction)
            .where(Transaction.subcategory_id == subcategory_id)
            .values(subcategory_id=None)
        )
        await self.db.delete(sub)
        return True

    async def delete_category(self, category_id: int) -> bool:
        cat = await self.db.get(Category, category_id)
        if cat is None:
            return False
        if self.user_id is not None and cat.user_id != self.user_id:
            return False
        sub_ids_result = await self.db.execute(
            select(Subcategory.id).where(Subcategory.category_id == category_id)
        )
        sub_ids = [r[0] for r in sub_ids_result.all()]
        if sub_ids:
            await self.db.execute(
                update(Transaction)
                .where(Transaction.subcategory_id.in_(sub_ids))
                .values(subcategory_id=None)
            )
            await self.db.execute(
                delete(Subcategory).where(Subcategory.category_id == category_id)
            )
        await self.db.delete(cat)
        return True


class CardHolderQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get_by_id(self, cardholder_id: int) -> CardHolder | None:
        return await self.db.get(CardHolder, cardholder_id)

    async def find_or_create_for_enrichment(
        self, card_number: str, cache: dict[str, int]
    ) -> int:
        if card_number in cache:
            return cache[card_number]
        stmt = select(CardHolder).where(CardHolder.card_number == card_number)
        if self.user_id is not None:
            stmt = stmt.where(CardHolder.user_id == self.user_id)
        existing = (await self.db.execute(stmt)).scalar_one_or_none()
        if existing:
            cache[card_number] = existing.id
            return existing.id
        ch = CardHolder(card_number=card_number, user_id=self.user_id)
        self.db.add(ch)
        await self.db.flush()
        cache[card_number] = ch.id
        return ch.id

    async def create(self, name: str | None, card_number: str | None) -> CardHolder:
        if card_number:
            stmt = select(CardHolder).where(
                CardHolder.user_id == self.user_id,
                CardHolder.card_number == card_number,
            )
            if (await self.db.execute(stmt)).scalar_one_or_none():
                raise ValueError(
                    f"A card holder with card number '{card_number}' already exists"
                )
        ch = CardHolder(card_number=card_number, name=name, user_id=self.user_id)
        self.db.add(ch)
        await self.db.flush()
        return ch

    async def get_with_stats(self, cardholder_id: int) -> Row | None:  # type: ignore[return]
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.cardholder_id == CardHolder.id)
            .correlate(CardHolder)
            .scalar_subquery()
        )
        txn_total_expr = (
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .where(Transaction.cardholder_id == CardHolder.id)
            .correlate(CardHolder)
            .scalar_subquery()
        )
        row = (
            await self.db.execute(
                select(
                    CardHolder.id,
                    CardHolder.name,
                    CardHolder.card_number,
                    txn_count_expr.label("transaction_count"),
                    txn_total_expr.label("total_amount"),
                ).where(CardHolder.id == cardholder_id)
            )
        ).one_or_none()
        return row

    def update(
        self, cardholder: CardHolder, name: str | None, card_number: str | None
    ) -> None:
        cardholder.name = name
        cardholder.card_number = card_number

    async def paginate(
        self,
        name: str | None,
        card_number: str | None,
        sort_by: str,
        sort_dir: str,
        limit: int,
        after_id: int | None,
    ) -> tuple[list, bool, int | None]:
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.cardholder_id == CardHolder.id)
            .correlate(CardHolder)
            .scalar_subquery()
        )
        txn_total_expr = (
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .where(Transaction.cardholder_id == CardHolder.id)
            .correlate(CardHolder)
            .scalar_subquery()
        )
        sort_expr = {
            "name": CardHolder.name,
            "card_number": CardHolder.card_number,
            "transaction_count": txn_count_expr,
            "total_amount": txn_total_expr,
        }[sort_by]

        if sort_dir == "desc":
            order_clauses = [sort_expr.desc().nulls_last(), CardHolder.id.desc()]
        else:
            order_clauses = [sort_expr.asc().nulls_last(), CardHolder.id.asc()]

        conditions = []
        if self.user_id is not None:
            conditions.append(CardHolder.user_id == self.user_id)
        if name:
            conditions.append(CardHolder.name.ilike(f"%{name}%"))
        if card_number:
            conditions.append(CardHolder.card_number.ilike(f"%{card_number}%"))

        if after_id is not None:
            cur = await self.db.get(CardHolder, after_id)
            if sort_by == "transaction_count":
                cursor_val = await self.db.scalar(
                    select(func.count(Transaction.id)).where(
                        Transaction.cardholder_id == after_id
                    )
                )
            elif sort_by == "total_amount":
                cursor_val = await self.db.scalar(
                    select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                        Transaction.cardholder_id == after_id
                    )
                )
            else:
                cursor_val = getattr(cur, sort_by)

            id_cmp = (
                (CardHolder.id < after_id)
                if sort_dir == "desc"
                else (CardHolder.id > after_id)
            )
            if cursor_val is None:
                conditions.append(and_(sort_expr.is_(None), id_cmp))
            else:
                beyond = (
                    (sort_expr < cursor_val)
                    if sort_dir == "desc"
                    else (sort_expr > cursor_val)
                )
                tied = and_(sort_expr == cursor_val, id_cmp)
                conditions.append(or_(beyond, tied, sort_expr.is_(None)))

        rows = (
            await self.db.execute(
                select(
                    CardHolder.id,
                    CardHolder.name,
                    CardHolder.card_number,
                    txn_count_expr.label("transaction_count"),
                    txn_total_expr.label("total_amount"),
                )
                .where(*conditions)
                .order_by(*order_clauses)
                .limit(limit + 1)
            )
        ).all()

        return _paginate(rows, limit)

    async def delete(self, cardholder_id: int) -> bool:
        ch = await self.get_by_id(cardholder_id)
        if ch is None:
            return False
        if self.user_id is not None and ch.user_id != self.user_id:
            return False
        await self.db.execute(
            update(Transaction)
            .where(Transaction.cardholder_id == cardholder_id)
            .values(cardholder_id=None)
        )
        await self.db.delete(ch)
        return True


class AccountQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get_by_id(self, account_id: int) -> Account | None:
        return await self.db.get(Account, account_id)

    async def update(
        self,
        account_id: int,
        name: str | None = None,
        institution: str | None = None,
        account_type: str | None = None,
        simplefin_sync_enabled: bool | None = None,
    ) -> Account | None:
        acct = await self.get_by_id(account_id)
        if acct is None:
            return None
        if self.user_id is not None and acct.user_id != self.user_id:
            return None
        if name is not None:
            acct.name = name
        if institution is not None:
            acct.institution = institution
        if account_type is not None:
            acct.account_type = account_type
        if simplefin_sync_enabled is not None:
            acct.simplefin_sync_enabled = simplefin_sync_enabled
        await self.db.flush()
        return acct

    async def delete(self, account_id: int) -> bool:
        acct = await self.get_by_id(account_id)
        if acct is None:
            return False
        if self.user_id is not None and acct.user_id != self.user_id:
            return False

        txn_ids_result = await self.db.execute(
            select(Transaction.id).where(Transaction.account_id == account_id)
        )
        txn_ids = [r[0] for r in txn_ids_result.all()]

        if txn_ids:
            await self.db.execute(
                update(Transaction)
                .where(Transaction.linked_transaction_id.in_(txn_ids))
                .values(linked_transaction_id=None)
            )
            await self.db.execute(
                delete(Transaction).where(Transaction.id.in_(txn_ids))
            )

        import_ids_result = await self.db.execute(
            select(CsvImport.id).where(CsvImport.account_id == account_id)
        )
        import_ids = [r[0] for r in import_ids_result.all()]

        if import_ids:
            await self.db.execute(
                delete(EnrichmentBatch).where(
                    EnrichmentBatch.csv_import_id.in_(import_ids)
                )
            )
            await self.db.execute(
                delete(CsvImport).where(CsvImport.account_id == account_id)
            )

        await self.db.delete(acct)
        await self.db.flush()
        return True

    async def get_stats(self, account_id: int) -> tuple[int, Decimal]:
        count = (
            await self.db.scalar(
                select(func.count(Transaction.id)).where(
                    Transaction.account_id == account_id
                )
            )
            or 0
        )
        total = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                Transaction.account_id == account_id
            )
        ) or Decimal(0)
        return count, total

    async def find_by_name(self, name: str) -> Account | None:
        stmt = select(Account).where(Account.name == name)
        if self.user_id is not None:
            stmt = stmt.where(Account.user_id == self.user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def find_or_create(self, name: str) -> Account:
        account = await self.find_by_name(name)
        if account is None:
            account = Account(name=name, user_id=self.user_id)
            self.db.add(account)
            await self.db.flush()
        return account

    async def find_or_create_for_simplefin(
        self,
        sfin_account_id: str,
        name: str,
        institution: str | None,
        raw_json: str | None = None,
    ) -> Account:
        """Lookup by simplefin_account_id first, then by name, then create."""
        stmt = select(Account).where(Account.simplefin_account_id == sfin_account_id)
        if self.user_id is not None:
            stmt = stmt.where(Account.user_id == self.user_id)
        account = (await self.db.execute(stmt)).scalar_one_or_none()
        if account is not None:
            account.name = name
            account.institution = institution
            account.simplefin_raw_json = raw_json
            return account
        # Fallback: look up by name
        account = await self.find_by_name(name)
        if account is not None:
            account.simplefin_account_id = sfin_account_id
            account.institution = institution
            account.simplefin_raw_json = raw_json
            return account
        # Create new
        account = Account(
            name=name,
            institution=institution,
            simplefin_account_id=sfin_account_id,
            simplefin_raw_json=raw_json,
            user_id=self.user_id,
        )
        self.db.add(account)
        await self.db.flush()
        return account

    async def list(
        self,
        name: str | None,
        institution: str | None,
        account_type: str | None,
        sort_by: str,
        sort_dir: str,
        limit: int,
        after_id: int | None,
    ) -> tuple[list, bool, int | None]:
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.account_id == Account.id)
            .correlate(Account)
            .scalar_subquery()
        )
        txn_total_expr = (
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .where(Transaction.account_id == Account.id)
            .correlate(Account)
            .scalar_subquery()
        )
        sort_expr = {
            "name": Account.name,
            "institution": Account.institution,
            "account_type": Account.account_type,
            "created_at": Account.created_at,
            "transaction_count": txn_count_expr,
            "total_amount": txn_total_expr,
        }[sort_by]

        if sort_dir == "desc":
            order_clauses = [sort_expr.desc().nulls_last(), Account.id.desc()]
        else:
            order_clauses = [sort_expr.asc().nulls_last(), Account.id.asc()]

        conditions = []
        if self.user_id is not None:
            conditions.append(Account.user_id == self.user_id)
        if name:
            conditions.append(Account.name.ilike(f"%{name}%"))
        if institution:
            conditions.append(Account.institution.ilike(f"%{institution}%"))
        if account_type:
            conditions.append(Account.account_type.ilike(f"%{account_type}%"))

        if after_id is not None:
            cur = await self.db.get(Account, after_id)
            if sort_by == "transaction_count":
                cursor_val = await self.db.scalar(
                    select(func.count(Transaction.id)).where(
                        Transaction.account_id == after_id
                    )
                )
            elif sort_by == "total_amount":
                cursor_val = await self.db.scalar(
                    select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                        Transaction.account_id == after_id
                    )
                )
            else:
                cursor_val = getattr(cur, sort_by)

            id_cmp = (
                (Account.id < after_id)
                if sort_dir == "desc"
                else (Account.id > after_id)
            )
            if cursor_val is None:
                conditions.append(and_(sort_expr.is_(None), id_cmp))
            else:
                beyond = (
                    (sort_expr < cursor_val)
                    if sort_dir == "desc"
                    else (sort_expr > cursor_val)
                )
                tied = and_(sort_expr == cursor_val, id_cmp)
                conditions.append(or_(beyond, tied, sort_expr.is_(None)))

        rows = (
            await self.db.execute(
                select(
                    Account.id,
                    Account.name,
                    Account.institution,
                    Account.account_type,
                    Account.created_at,
                    Account.simplefin_raw_json,
                    txn_count_expr.label("transaction_count"),
                    txn_total_expr.label("total_amount"),
                )
                .where(*conditions)
                .order_by(*order_clauses)
                .limit(limit + 1)
            )
        ).all()

        return _paginate(rows, limit)


class CsvImportQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get_by_id(self, import_id: int) -> CsvImport | None:
        return await self.db.get(CsvImport, import_id)

    async def set_skipped_duplicates(self, csv_import_id: int, count: int) -> None:
        await self.db.execute(
            update(CsvImport)
            .where(CsvImport.id == csv_import_id)
            .values(skipped_duplicates=count)
        )

    async def find_by_filename(self, filename: str) -> CsvImport | None:
        stmt = select(CsvImport).where(CsvImport.filename == filename)
        if self.user_id is not None:
            stmt = stmt.where(CsvImport.user_id == self.user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list(
        self,
        filename: str | None,
        account: str | None,
        sort_by: str,
        sort_dir: str,
        limit: int,
        after_id: int | None,
    ) -> tuple[list, bool, int | None]:
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.csv_import_id == CsvImport.id)
            .correlate(CsvImport)
            .scalar_subquery()
        )
        account_name_expr = (
            select(Account.name)
            .where(Account.id == CsvImport.account_id)
            .correlate(CsvImport)
            .scalar_subquery()
        )
        sort_expr = {
            "filename": CsvImport.filename,
            "account": account_name_expr,
            "imported_at": CsvImport.imported_at,
            "row_count": CsvImport.row_count,
            "transaction_count": txn_count_expr,
        }[sort_by]

        if sort_dir == "desc":
            order_clauses = [sort_expr.desc().nulls_last(), CsvImport.id.desc()]
        else:
            order_clauses = [sort_expr.asc().nulls_last(), CsvImport.id.asc()]

        conditions = []
        if self.user_id is not None:
            conditions.append(CsvImport.user_id == self.user_id)
        if filename:
            conditions.append(CsvImport.filename.ilike(f"%{filename}%"))
        if account:
            conditions.append(account_name_expr.ilike(f"%{account}%"))

        if after_id is not None:
            cur = await self.db.get(CsvImport, after_id)
            assert cur is not None
            if sort_by == "transaction_count":
                cursor_val = await self.db.scalar(
                    select(func.count(Transaction.id)).where(
                        Transaction.csv_import_id == after_id
                    )
                )
            elif sort_by == "account":
                cursor_val = await self.db.scalar(
                    select(Account.name).where(Account.id == cur.account_id)  # type: ignore[arg-type]
                )
            else:
                cursor_val = getattr(cur, sort_by)

            id_cmp = (
                (CsvImport.id < after_id)
                if sort_dir == "desc"
                else (CsvImport.id > after_id)
            )
            if cursor_val is None:
                conditions.append(and_(sort_expr.is_(None), id_cmp))
            else:
                beyond = (
                    (sort_expr < cursor_val)
                    if sort_dir == "desc"
                    else (sort_expr > cursor_val)
                )
                tied = and_(sort_expr == cursor_val, id_cmp)
                conditions.append(or_(beyond, tied, sort_expr.is_(None)))

        rows = (
            await self.db.execute(
                select(
                    CsvImport.id,
                    CsvImport.filename,
                    CsvImport.imported_at,
                    CsvImport.row_count,
                    CsvImport.enriched_rows,
                    CsvImport.skipped_duplicates,
                    CsvImport.status,
                    account_name_expr.label("account"),
                    txn_count_expr.label("transaction_count"),
                )
                .where(*conditions)
                .order_by(*order_clauses)
                .limit(limit + 1)
            )
        ).all()

        return _paginate(rows, limit)

    async def upsert(
        self,
        account_id: int,
        filename: str,
        row_count: int,
        column_mapping: dict,
        existing: CsvImport | None,
    ) -> CsvImport:
        if existing:
            await self.db.execute(
                delete(EnrichmentBatch).where(
                    EnrichmentBatch.csv_import_id == existing.id
                )
            )
            existing.account_id = account_id
            existing.imported_at = datetime.utcnow()
            existing.row_count = row_count
            existing.enriched_rows = 0
            existing.status = "in-progress"
            existing.column_mapping = json.dumps(column_mapping)
            csv_import = existing
        else:
            csv_import = CsvImport(
                account_id=account_id,
                filename=filename,
                row_count=row_count,
                column_mapping=json.dumps(column_mapping),
                status="in-progress",
                user_id=self.user_id,
            )
            self.db.add(csv_import)
        await self.db.flush()
        return csv_import

    async def mark_complete(self, import_id: int) -> None:
        await self.db.execute(
            update(CsvImport).where(CsvImport.id == import_id).values(status="complete")
        )

    async def mark_aborted(self, import_id: int) -> None:
        await self.db.execute(
            update(CsvImport).where(CsvImport.id == import_id).values(status="aborted")
        )
        await self.db.commit()

    async def increment_enriched(self, import_id: int, count: int) -> None:
        await self.db.execute(
            update(CsvImport)
            .where(CsvImport.id == import_id)
            .values(enriched_rows=CsvImport.enriched_rows + count)
        )

    async def reset_for_reenrichment(self, import_id: int) -> None:
        await self.db.execute(
            delete(EnrichmentBatch).where(EnrichmentBatch.csv_import_id == import_id)
        )
        await self.db.execute(
            update(CsvImport)
            .where(CsvImport.id == import_id)
            .values(status="in-progress", enriched_rows=0)
        )

    async def get_details(self, import_id: int) -> dict | None:
        imp = await self.get_by_id(import_id)
        if imp is None:
            return None
        if self.user_id is not None and imp.user_id != self.user_id:
            return None

        user_filter: list = []
        if self.user_id is not None:
            user_filter = [Transaction.user_id == self.user_id]

        stats = await self.db.execute(
            select(
                func.count(Transaction.id).label("transaction_count"),
                func.coalesce(func.sum(Transaction.amount), 0).label("total_amount"),
                func.min(Transaction.date).label("min_date"),
                func.max(Transaction.date).label("max_date"),
                func.sum(
                    case(
                        (
                            and_(
                                Transaction.confidence_score.isnot(None),
                                Transaction.confidence_score < 60,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("low_confidence_count"),
                func.sum(
                    case(
                        (
                            and_(
                                Transaction.suspicious_score.isnot(None),
                                Transaction.suspicious_score >= 50,
                                Transaction.suspicious_override == False,  # noqa: E712
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ).label("suspicious_count"),
            ).where(Transaction.csv_import_id == import_id, *user_filter)
        )
        row = stats.one()

        monthly = await self.db.execute(
            select(
                format_date("%Y-%m", Transaction.date).label("month"),
                func.count(Transaction.id).label("count"),
            )
            .where(Transaction.csv_import_id == import_id, *user_filter)
            .group_by(format_date("%Y-%m", Transaction.date))
            .order_by(text("month"))
        )

        account = await self.db.get(Account, imp.account_id)
        account_name = account.name if account else None

        return {
            "id": imp.id,
            "filename": imp.filename,
            "imported_at": imp.imported_at,
            "status": imp.status,
            "row_count": imp.row_count,
            "enriched_rows": imp.enriched_rows,
            "skipped_duplicates": imp.skipped_duplicates,
            "account_name": account_name,
            "transaction_count": row.transaction_count,
            "total_amount": str(row.total_amount),
            "min_date": str(row.min_date) if row.min_date else None,
            "max_date": str(row.max_date) if row.max_date else None,
            "by_month": [{"month": r.month, "count": r.count} for r in monthly],
            "low_confidence_count": row.low_confidence_count,
            "suspicious_count": row.suspicious_count,
        }

    async def delete(self, import_id: int) -> bool:
        csv_import = await self.db.get(CsvImport, import_id)
        if csv_import is None:
            return False
        if self.user_id is not None and csv_import.user_id != self.user_id:
            return False

        txn_ids_result = await self.db.execute(
            select(Transaction.id).where(Transaction.csv_import_id == import_id)
        )
        txn_ids = [r[0] for r in txn_ids_result.all()]

        if txn_ids:
            await self.db.execute(
                update(Transaction)
                .where(Transaction.linked_transaction_id.in_(txn_ids))
                .values(linked_transaction_id=None)
            )
            await self.db.execute(
                delete(Transaction).where(Transaction.id.in_(txn_ids))
            )

        await self.db.execute(
            delete(EnrichmentBatch).where(EnrichmentBatch.csv_import_id == import_id)
        )
        await self.db.delete(csv_import)
        return True


class MerchantQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get_by_id(self, merchant_id: int) -> Merchant | None:
        stmt = select(Merchant).where(Merchant.id == merchant_id)
        if self.user_id is not None:
            stmt = stmt.where(Merchant.user_id == self.user_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_stats(self, merchant_id: int) -> tuple[int, Decimal]:
        count = (
            await self.db.scalar(
                select(func.count(Transaction.id)).where(
                    Transaction.merchant_id == merchant_id
                )
            )
            or 0
        )
        total = await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                Transaction.merchant_id == merchant_id
            )
        ) or Decimal(0)
        return count, total

    async def paginate(
        self,
        name: str | None,
        location: str | None,
        sort_by: str,
        sort_dir: str,
        limit: int,
        after_id: int | None,
    ) -> tuple[list, bool, int | None]:
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.merchant_id == Merchant.id)
            .correlate(Merchant)
            .scalar_subquery()
        )
        txn_total_expr = (
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .where(Transaction.merchant_id == Merchant.id)
            .correlate(Merchant)
            .scalar_subquery()
        )
        sort_expr = {
            "name": Merchant.name,
            "transaction_count": txn_count_expr,
            "total_amount": txn_total_expr,
        }[sort_by]

        if sort_dir == "desc":
            order_clauses = [sort_expr.desc().nulls_last(), Merchant.id.desc()]
        else:
            order_clauses = [sort_expr.asc().nulls_last(), Merchant.id.asc()]

        conditions = []
        if self.user_id is not None:
            conditions.append(Merchant.user_id == self.user_id)
        if name:
            conditions.append(Merchant.name.ilike(f"%{name}%"))
        if location:
            conditions.append(Merchant.location.ilike(f"%{location}%"))

        if after_id is not None:
            cur = await self.db.get(Merchant, after_id)
            assert cur is not None
            if sort_by == "transaction_count":
                cursor_val = await self.db.scalar(
                    select(func.count(Transaction.id)).where(
                        Transaction.merchant_id == after_id
                    )
                )
            elif sort_by == "total_amount":
                cursor_val = await self.db.scalar(
                    select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                        Transaction.merchant_id == after_id
                    )
                )
            else:
                cursor_val = cur.name  # type: ignore[assignment]

            id_cmp = (
                (Merchant.id < after_id)
                if sort_dir == "desc"
                else (Merchant.id > after_id)
            )
            if cursor_val is None:
                conditions.append(and_(sort_expr.is_(None), id_cmp))
            else:
                beyond = (
                    (sort_expr < cursor_val)
                    if sort_dir == "desc"
                    else (sort_expr > cursor_val)
                )
                tied = and_(sort_expr == cursor_val, id_cmp)
                conditions.append(or_(beyond, tied, sort_expr.is_(None)))

        rows = (
            await self.db.execute(
                select(
                    Merchant.id,
                    Merchant.name,
                    Merchant.location,
                    Merchant.website,
                    txn_count_expr.label("transaction_count"),
                    txn_total_expr.label("total_amount"),
                )
                .where(*conditions)
                .order_by(*order_clauses)
                .limit(limit + 1)
            )
        ).all()

        return _paginate(rows, limit)

    def update(
        self,
        merchant: Merchant,
        name: str,
        location: str | None,
        website: str | None = None,
    ) -> None:
        merchant.name = name
        merchant.location = location
        merchant.website = website

    async def list_for_duplicate_detection(self) -> Sequence:
        txn_count_expr = (
            select(func.count(Transaction.id))
            .where(Transaction.merchant_id == Merchant.id)
            .correlate(Merchant)
            .scalar_subquery()
        )
        conditions = []
        if self.user_id is not None:
            conditions.append(Merchant.user_id == self.user_id)
        rows = (
            await self.db.execute(
                select(
                    Merchant.id,
                    Merchant.name,
                    Merchant.location,
                    txn_count_expr.label("transaction_count"),
                )
                .where(*conditions)
                .order_by(Merchant.id)
            )
        ).all()
        return rows

    async def get_by_ids(self, ids: list[int]) -> list[Merchant]:
        rows = (
            (await self.db.execute(select(Merchant).where(Merchant.id.in_(ids))))
            .scalars()
            .all()
        )
        return list(rows)

    async def merge(
        self,
        winner: Merchant,
        loser_ids: list[int],
        canonical_name: str,
        canonical_location: str | None,
    ) -> None:
        await self.db.execute(
            update(Transaction)
            .where(Transaction.merchant_id.in_(loser_ids))
            .values(merchant_id=winner.id)
        )
        await self.db.execute(delete(Merchant).where(Merchant.id.in_(loser_ids)))
        winner.name = canonical_name
        winner.location = canonical_location
        await self.db.flush()

    async def find_or_create_for_enrichment(
        self,
        name: str,
        location: str | None,
        cache: dict[str, tuple[int, bool]],
        website: str | None = None,
    ) -> tuple[int, bool]:
        """Return (merchant_id, is_new). is_new=True when the merchant was just created."""
        # Cache key includes location so same-name + different-location → different merchant
        cache_key = f"{name}|||{location or ''}"
        if cache_key not in cache:
            stmt = select(Merchant).where(Merchant.name == name)
            if location:
                stmt = stmt.where(Merchant.location == location)
            else:
                stmt = stmt.where(Merchant.location.is_(None))
            if self.user_id is not None:
                stmt = stmt.where(Merchant.user_id == self.user_id)
            m = (await self.db.execute(stmt)).scalar_one_or_none()
            is_new = m is None
            if m is None:
                try:
                    async with self.db.begin_nested():
                        m = Merchant(
                            name=name,
                            location=location,
                            website=website,
                            user_id=self.user_id,
                        )
                        self.db.add(m)
                        await self.db.flush()
                except IntegrityError:
                    # Concurrent batch already inserted this merchant — re-fetch by
                    # name only (location may differ between batches).
                    refetch = select(Merchant).where(Merchant.name == name)
                    if self.user_id is not None:
                        refetch = refetch.where(Merchant.user_id == self.user_id)
                    m = (await self.db.execute(refetch)).scalar_one()
                    is_new = False
            else:
                # Location is now part of identity — only fill in missing website
                if m.website is None and website is not None:
                    m.website = website
                    await self.db.flush()
            cache[cache_key] = (m.id, is_new)
        return cache[cache_key]

    async def find_mixed_category_merchants(self) -> list[dict]:
        cond = [
            Transaction.merchant_id.is_not(None),
            Transaction.subcategory_id.is_not(None),
            Transaction.is_excluded.is_(False),
        ]
        if self.user_id is not None:
            cond.append(Transaction.user_id == self.user_id)  # type: ignore[arg-type]

        mixed_ids_stmt = (
            select(Transaction.merchant_id)
            .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(*cond)
            .group_by(Transaction.merchant_id)
            .having(func.count(func.distinct(Subcategory.category_id)) > 1)
        )
        result = await self.db.execute(mixed_ids_stmt)
        merchant_ids = [r[0] for r in result.all()]
        if not merchant_ids:
            return []

        txn_stmt = (
            select(Transaction)
            .options(
                selectinload(Transaction.merchant),
                selectinload(Transaction.subcategory).selectinload(
                    Subcategory.category
                ),
                selectinload(Transaction.account),
            )
            .where(
                Transaction.merchant_id.in_(merchant_ids),
                Transaction.is_excluded.is_(False),
            )
            .order_by(Transaction.merchant_id, Transaction.date.desc())
        )
        if self.user_id is not None:
            txn_stmt = txn_stmt.where(Transaction.user_id == self.user_id)

        txn_result = await self.db.execute(txn_stmt)
        transactions = txn_result.unique().scalars().all()

        groups: dict[int, dict] = {}
        for txn in transactions:
            mid: int = txn.merchant_id  # type: ignore[assignment]
            if mid not in groups:
                groups[mid] = {
                    "merchant_id": mid,
                    "merchant_name": txn.merchant.name if txn.merchant else None,
                    "categories": set(),
                    "transactions": [],
                }
            if txn.subcategory:
                groups[mid]["categories"].add(txn.subcategory.category.name)
            groups[mid]["transactions"].append(
                {
                    "id": txn.id,
                    "date": txn.date.isoformat(),
                    "description": txn.description,
                    "amount": str(txn.amount),
                    "category": (
                        txn.subcategory.category.name if txn.subcategory else None
                    ),
                    "subcategory": txn.subcategory.name if txn.subcategory else None,
                    "account": txn.account.name if txn.account else "",
                }
            )

        return [
            {**g, "categories": sorted(g["categories"])}
            for g in groups.values()
            if len(g["categories"]) > 1
        ]

    async def delete(self, merchant_id: int) -> bool:
        m = await self.get_by_id(merchant_id)
        if m is None:
            return False
        await self.db.execute(
            update(Transaction)
            .where(Transaction.merchant_id == merchant_id)
            .values(merchant_id=None)
        )
        await self.db.delete(m)
        return True


class TransactionQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    def build_conditions(
        self,
        *,
        date_from=None,
        date_to=None,
        description=None,
        amount_min=None,
        amount_max=None,
        merchant=None,
        category=None,
        subcategory=None,
        account: list[str] | None = None,
        import_id=None,
        simplefin_sync_id=None,
        is_recurring=None,
        is_refund=None,
        is_international=None,
        payment_channel=None,
        uncategorized=None,
        cardholder=None,
        tag=None,
        low_confidence=None,
        suspicious=None,
        pending=None,
    ) -> list:
        conditions = []
        if self.user_id is not None:
            conditions.append(Transaction.user_id == self.user_id)
        if date_from:
            conditions.append(Transaction.date >= _as_date(date_from))
        if date_to:
            conditions.append(Transaction.date <= _as_date(date_to))
        if description:
            conditions.append(Transaction.description.ilike(f"%{description}%"))
        if amount_min is not None:
            conditions.append(Transaction.amount >= amount_min)
        if amount_max is not None:
            conditions.append(Transaction.amount <= amount_max)
        if merchant:
            merchant_ids = select(Merchant.id).where(
                Merchant.name.ilike(f"%{merchant}%")
            )
            conditions.append(Transaction.merchant_id.in_(merchant_ids))
        if category:
            cat_sub_ids = (
                select(Subcategory.id)
                .join(Category, Subcategory.category_id == Category.id)
                .where(Category.name.ilike(f"%{category}%"))
            )
            conditions.append(Transaction.subcategory_id.in_(cat_sub_ids))
        if subcategory:
            sub_ids = select(Subcategory.id).where(
                Subcategory.name.ilike(f"%{subcategory}%")
            )
            conditions.append(Transaction.subcategory_id.in_(sub_ids))
        if account:  # account is list[str]
            account_ids = select(Account.id).where(Account.name.in_(account))
            if self.user_id is not None:
                account_ids = account_ids.where(Account.user_id == self.user_id)
            conditions.append(Transaction.account_id.in_(account_ids))
        if import_id is not None:
            conditions.append(Transaction.csv_import_id == import_id)
        if simplefin_sync_id is not None:
            conditions.append(Transaction.simplefin_sync_id == simplefin_sync_id)
        if is_recurring is not None:
            conditions.append(Transaction.is_recurring == is_recurring)
        if is_refund is not None:
            conditions.append(Transaction.is_refund == is_refund)
        if is_international is not None:
            conditions.append(Transaction.is_international == is_international)
        if payment_channel is not None:
            conditions.append(Transaction.payment_channel == payment_channel)
        if uncategorized:
            conditions.append(Transaction.subcategory_id.is_(None))
        if low_confidence:
            conditions.append(Transaction.confidence_score.isnot(None))
            conditions.append(Transaction.confidence_score < 60)
            conditions.append(
                Transaction.low_confidence_override == False  # noqa: E712
            )
        if suspicious:
            conditions.append(Transaction.suspicious_score.isnot(None))
            conditions.append(Transaction.suspicious_score >= 50)
            conditions.append(Transaction.suspicious_override == False)  # noqa: E712
            conditions.append(
                or_(
                    Transaction.merchant_id.is_(None),
                    ~Transaction.merchant.has(
                        Merchant.not_suspicious == True  # noqa: E712
                    ),
                )
            )
        if pending is True:
            conditions.append(Transaction.is_pending == True)  # noqa: E712
        elif pending is False:
            conditions.append(Transaction.is_pending == False)  # noqa: E712
        if cardholder:
            ch_ids = select(CardHolder.id).where(
                or_(
                    CardHolder.card_number.ilike(f"%{cardholder}%"),
                    CardHolder.name.ilike(f"%{cardholder}%"),
                )
            )
            conditions.append(Transaction.cardholder_id.in_(ch_ids))
        if tag:
            tag_ids = select(Tag.id).where(Tag.name.ilike(tag))
            if self.user_id is not None:
                tag_ids = tag_ids.where(Tag.user_id == self.user_id)
            conditions.append(
                Transaction.id.in_(
                    select(transaction_tags.c.transaction_id).where(
                        transaction_tags.c.tag_id.in_(tag_ids)
                    )
                )
            )
        return conditions

    async def count(self, conditions: list) -> int:
        return (
            await self.db.scalar(select(func.count(Transaction.id)).where(*conditions))
            or 0
        )

    async def sum(self, conditions: list) -> Decimal:
        return await self.db.scalar(
            select(func.coalesce(func.sum(Transaction.amount), 0)).where(*conditions)
        ) or Decimal(0)

    async def histogram(
        self,
        conditions: list,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        if date_from and date_to:
            days = (date_to - date_from).days
            fmt = "%Y-%m-%d" if days <= 90 else "%Y-%m"
            granularity = "day" if days <= 90 else "month"
        else:
            fmt = "%Y-%m"
            granularity = "month"

        result = await self.db.execute(
            select(
                format_date(fmt, Transaction.date).label("bucket"),
                func.count(Transaction.id).label("count"),
            )
            .where(*conditions)
            .group_by(format_date(fmt, Transaction.date))
            .order_by(text("bucket"))
        )
        return {
            "granularity": granularity,
            "buckets": [{"date": r.bucket, "count": r.count} for r in result],
        }

    async def list(
        self,
        conditions: list,
        sort_by: str,
        sort_dir: str,
        limit: int,
        after_id: int | None,
    ) -> tuple[list, bool, int | None]:
        sort_expr = {
            "date": Transaction.date,
            "amount": Transaction.amount,
            "description": Transaction.description,
            "merchant": select(Merchant.name)
            .where(Merchant.id == Transaction.merchant_id)
            .correlate(Transaction)
            .scalar_subquery(),
            "category": select(Category.name)
            .where(
                Category.id
                == select(Subcategory.category_id)
                .where(Subcategory.id == Transaction.subcategory_id)
                .correlate(Transaction)
                .scalar_subquery()
            )
            .correlate(Transaction)
            .scalar_subquery(),
            "account": select(Account.name)
            .where(Account.id == Transaction.account_id)
            .correlate(Transaction)
            .scalar_subquery(),
        }[sort_by]

        if sort_dir == "desc":
            order_clauses = [sort_expr.desc().nulls_last(), Transaction.id.desc()]
        else:
            order_clauses = [sort_expr.asc().nulls_last(), Transaction.id.asc()]

        # Copy conditions to avoid mutating the caller's list
        conds = list(conditions)

        if after_id is not None:
            cur = await self.get_by_id(after_id)
            assert cur is not None, f"Transaction {after_id} not found"
            cursor_val = {
                "date": cur.date,
                "amount": cur.amount,
                "description": cur.description,
                "merchant": cur.merchant.name if cur.merchant else None,
                "category": cur.subcategory.category.name if cur.subcategory else None,
                "account": cur.account.name,
            }[sort_by]

            id_cmp = (
                (Transaction.id < after_id)
                if sort_dir == "desc"
                else (Transaction.id > after_id)
            )
            if cursor_val is None:
                conds.append(and_(sort_expr.is_(None), id_cmp))
            else:
                beyond = (
                    (sort_expr < cursor_val)
                    if sort_dir == "desc"
                    else (sort_expr > cursor_val)
                )
                tied = and_(sort_expr == cursor_val, id_cmp)
                conds.append(or_(beyond, tied, sort_expr.is_(None)))

        result = await self.db.execute(
            select(Transaction)
            .where(*conds)
            .options(
                selectinload(Transaction.account),
                selectinload(Transaction.merchant),
                selectinload(Transaction.subcategory).selectinload(
                    Subcategory.category
                ),
                selectinload(Transaction.cardholder),
                selectinload(Transaction.tags),
            )
            .order_by(*order_clauses)
            .limit(limit + 1)
        )
        rows = list(result.scalars().all())

        return _paginate(rows, limit)

    async def get_by_id(self, transaction_id: int) -> Transaction | None:
        stmt = select(Transaction).where(Transaction.id == transaction_id)
        if self.user_id is not None:
            stmt = stmt.where(Transaction.user_id == self.user_id)
        return (
            await self.db.execute(
                stmt.options(
                    selectinload(Transaction.account),
                    selectinload(Transaction.merchant),
                    selectinload(Transaction.subcategory).selectinload(
                        Subcategory.category
                    ),
                    selectinload(Transaction.cardholder),
                    selectinload(Transaction.tags),
                )
            )
        ).scalar_one_or_none()

    async def get_by_ids(self, ids: Sequence[int]) -> Sequence[Transaction]:
        stmt = select(Transaction).where(Transaction.id.in_(ids))
        if self.user_id is not None:
            stmt = stmt.where(Transaction.user_id == self.user_id)
        result = await self.db.execute(
            stmt.options(
                selectinload(Transaction.account),
                selectinload(Transaction.merchant),
                selectinload(Transaction.subcategory).selectinload(
                    Subcategory.category
                ),
                selectinload(Transaction.cardholder),
                selectinload(Transaction.tags),
            )
        )
        return list(result.scalars().all())

    async def find_or_create_merchant(self, name: str) -> Merchant:
        stmt = select(Merchant).where(Merchant.name.ilike(name))
        if self.user_id is not None:
            stmt = stmt.where(Merchant.user_id == self.user_id)
        merchant = (await self.db.execute(stmt)).scalar_one_or_none()
        if merchant is None:
            merchant = Merchant(name=name, user_id=self.user_id)
            self.db.add(merchant)
            await self.db.flush()
        return merchant

    async def find_or_create_category(self, name: str) -> Category:
        stmt = select(Category).where(Category.name.ilike(name))
        if self.user_id is not None:
            stmt = stmt.where(Category.user_id == self.user_id)
        category = (await self.db.execute(stmt)).scalar_one_or_none()
        if category is None:
            category = Category(name=name, user_id=self.user_id)
            self.db.add(category)
            await self.db.flush()
        return category

    async def find_or_create_subcategory(
        self, category_id: int, name: str
    ) -> Subcategory:
        subcategory = (
            await self.db.execute(
                select(Subcategory).where(
                    Subcategory.category_id == category_id,
                    Subcategory.name.ilike(name),
                )
            )
        ).scalar_one_or_none()
        if subcategory is None:
            subcategory = Subcategory(category_id=category_id, name=name)
            self.db.add(subcategory)
            await self.db.flush()
        return subcategory

    async def find_or_create_tag(self, name: str) -> Tag:
        stmt = select(Tag).where(Tag.name.ilike(name))
        if self.user_id is not None:
            stmt = stmt.where(Tag.user_id == self.user_id)
        tag = (await self.db.execute(stmt)).scalar_one_or_none()
        if tag is None:
            tag = Tag(name=name.lower(), user_id=self.user_id)
            self.db.add(tag)
            await self.db.flush()
        return tag

    async def set_transaction_tags(
        self, tx: Transaction, tag_names: Sequence[str]
    ) -> None:
        tx.tags.clear()
        await self.db.flush()
        for name in tag_names:
            tag = await self.find_or_create_tag(name)
            tx.tags.append(tag)

    async def list_all_tags(self) -> Sequence[Tag]:
        stmt = select(Tag).order_by(Tag.name)
        if self.user_id is not None:
            stmt = stmt.where(Tag.user_id == self.user_id)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def list_tags_with_stats(
        self,
        name: str | None = None,
        sort_by: str = "name",
        sort_dir: str = "asc",
    ) -> Sequence[Row]:
        stmt = (
            select(
                Tag.name,
                func.count(transaction_tags.c.transaction_id).label(
                    "transaction_count"
                ),
                func.coalesce(func.sum(Transaction.amount), 0).label("total_amount"),
            )
            .outerjoin(transaction_tags, Tag.id == transaction_tags.c.tag_id)
            .outerjoin(Transaction, transaction_tags.c.transaction_id == Transaction.id)
            .group_by(Tag.id, Tag.name)
        )
        if self.user_id is not None:
            stmt = stmt.where(Tag.user_id == self.user_id)
        if name:
            stmt = stmt.where(Tag.name.ilike(f"%{name}%"))
        col_map = {
            "name": Tag.name,
            "transaction_count": func.count(transaction_tags.c.transaction_id),
            "total_amount": func.sum(Transaction.amount),
        }
        order_col = col_map.get(sort_by, Tag.name)
        stmt = stmt.order_by(
            order_col.desc() if sort_dir == "desc" else order_col.asc()
        )
        return (await self.db.execute(stmt)).all()

    async def delete_tag(self, name: str) -> bool:
        stmt = select(Tag).where(Tag.name.ilike(name))
        if self.user_id is not None:
            stmt = stmt.where(Tag.user_id == self.user_id)
        tag = (await self.db.execute(stmt)).scalar_one_or_none()
        if tag is None:
            return False
        await self.db.delete(tag)
        return True

    async def rename_tag(self, old_name: str, new_name: str) -> bool:
        stmt = select(Tag).where(Tag.name.ilike(old_name))
        if self.user_id is not None:
            stmt = stmt.where(Tag.user_id == self.user_id)
        tag = (await self.db.execute(stmt)).scalar_one_or_none()
        if tag is None:
            return False
        existing = (
            await self.db.execute(
                select(Tag).where(Tag.name == new_name.lower()).where(Tag.id != tag.id)
            )
        ).scalar_one_or_none()
        if existing:
            return False
        tag.name = new_name.lower()
        return True

    async def find_duplicates(self) -> Sequence[Sequence[Transaction]]:
        """Return groups of non-excluded transactions sharing (account, date, amount, raw_description)."""
        # Subquery: (account_id, date, amount, raw_description) combos with more than one row
        dup_sel = select(
            Transaction.account_id,
            Transaction.date,
            Transaction.amount,
            Transaction.raw_description,
        ).where(
            Transaction.is_excluded == False,  # noqa: E712
        )
        if self.user_id is not None:
            dup_sel = dup_sel.where(Transaction.user_id == self.user_id)
        dup_subq = (
            dup_sel.group_by(
                Transaction.account_id,
                Transaction.date,
                Transaction.amount,
                Transaction.raw_description,
            )
            .having(func.count(Transaction.id) > 1)
            .subquery()
        )

        stmt = (
            select(Transaction)
            .join(
                dup_subq,
                and_(
                    Transaction.account_id == dup_subq.c.account_id,
                    Transaction.date == dup_subq.c.date,
                    Transaction.amount == dup_subq.c.amount,
                    or_(
                        Transaction.raw_description == dup_subq.c.raw_description,
                        and_(
                            Transaction.raw_description.is_(None),
                            dup_subq.c.raw_description.is_(None),
                        ),
                    ),
                ),
            )
            .where(Transaction.is_excluded == False)  # noqa: E712
            .options(
                selectinload(Transaction.account),
                selectinload(Transaction.merchant),
                selectinload(Transaction.subcategory).selectinload(
                    Subcategory.category
                ),
                selectinload(Transaction.cardholder),
                selectinload(Transaction.tags),
            )
            .order_by(Transaction.date.desc(), Transaction.account_id, Transaction.id)
        )
        if self.user_id is not None:
            stmt = stmt.where(Transaction.user_id == self.user_id)

        rows = (await self.db.execute(stmt)).scalars().all()

        # Group by (account_id, date, amount, raw_description)
        groups: dict[tuple, list[Transaction]] = {}
        for tx in rows:
            key = (tx.account_id, tx.date, tx.amount, tx.raw_description)
            groups.setdefault(key, []).append(tx)

        return list(groups.values())

    async def match_transfers(self) -> int:
        """Auto-link paired transfer transactions. Returns number of pairs linked."""
        # Fetch all unlinked transfer-channel transactions for the user
        stmt = select(Transaction).where(
            Transaction.payment_channel == "transfer",
            Transaction.linked_transaction_id.is_(None),
        )
        if self.user_id is not None:
            stmt = stmt.where(Transaction.user_id == self.user_id)
        stmt = stmt.order_by(Transaction.date.asc(), Transaction.id.asc())
        rows = (await self.db.execute(stmt)).scalars().all()

        # Group by absolute amount
        by_amount: dict[str, list[Transaction]] = {}
        for tx in rows:
            key = str(abs(tx.amount))
            by_amount.setdefault(key, []).append(tx)

        pairs_linked = 0
        for txs in by_amount.values():
            debits = [t for t in txs if t.amount < 0]
            credits = [t for t in txs if t.amount > 0]
            used_credits: set[int] = set()

            for debit in debits:
                if debit.linked_transaction_id is not None:
                    continue
                best: Transaction | None = None
                best_delta = timedelta(days=999)
                for credit in credits:
                    if credit.id in used_credits:
                        continue
                    if credit.linked_transaction_id is not None:
                        continue
                    if credit.account_id == debit.account_id:
                        continue
                    delta = abs(credit.date - debit.date)
                    if delta <= timedelta(days=5) and delta < best_delta:
                        best = credit
                        best_delta = delta

                if best is not None:
                    debit.linked_transaction_id = best.id
                    best.linked_transaction_id = debit.id
                    used_credits.add(best.id)
                    pairs_linked += 1

        return pairs_linked


class AtmReportQueries:
    """Report: ATM transactions that contain a surcharge (non-round amounts)."""

    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    def _user_filter(self) -> list:
        base: list = [Transaction.is_excluded == False]  # noqa: E712
        if self.user_id is not None:
            base.append(Transaction.user_id == self.user_id)
        return base

    async def get_report(
        self,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        """Return fee-bearing ATM transactions and totals for the given period.

        A transaction is considered to have a fee when its absolute amount is
        not a round multiple of $10 (e.g. $23.50 = $20 withdrawal + $3.50 fee).
        The fee portion is abs(amount) % 10.
        """
        filters: list = [
            *self._user_filter(),
            Transaction.payment_channel == "atm",
        ]
        if date_from:
            filters.append(Transaction.date >= _as_date(date_from))
        if date_to:
            filters.append(Transaction.date <= _as_date(date_to))

        stmt = select(Transaction).where(*filters).order_by(Transaction.date.desc())
        rows = (await self.db.execute(stmt)).scalars().all()

        fee_txns = []
        total_fees = Decimal(0)
        total_charged = Decimal(0)
        five = Decimal("5")

        for tx in rows:
            abs_amount = abs(tx.amount)
            remainder = abs_amount % five
            if remainder != 0:
                withdrawal = abs_amount - remainder
                fee_txns.append(
                    {
                        "id": tx.id,
                        "date": str(tx.date),
                        "description": tx.description,
                        "amount": str(tx.amount),
                        "withdrawal": str(-withdrawal),
                        "fee": str(remainder),
                    }
                )
                total_fees += remainder
                total_charged += abs_amount

        return {
            "transaction_count": len(fee_txns),
            "total_charged": str(total_charged),
            "total_fees": str(total_fees),
            "transactions": fee_txns,
        }


class BudgetQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    def _user_filter(self) -> list:
        if self.user_id is not None:
            return [Budget.user_id == self.user_id]
        return []

    async def list_with_spending(self, month: str) -> Sequence:
        """Return all budgets with their spending for the given YYYY-MM month."""
        month_filter = format_date("%Y-%m", Transaction.date) == month

        cat_spent = (
            select(func.coalesce(func.sum(-Transaction.amount), 0))
            .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
            .where(
                Subcategory.category_id == Budget.category_id,
                Transaction.amount < 0,
                month_filter,
            )
            .correlate(Budget)
            .scalar_subquery()
        )
        sub_spent = (
            select(func.coalesce(func.sum(-Transaction.amount), 0))
            .where(
                Transaction.subcategory_id == Budget.subcategory_id,
                Transaction.amount < 0,
                month_filter,
            )
            .correlate(Budget)
            .scalar_subquery()
        )
        spent_expr = case((Budget.category_id.isnot(None), cat_spent), else_=sub_spent)

        rows = (
            await self.db.execute(
                select(
                    Budget.id,
                    Budget.category_id,
                    Budget.subcategory_id,
                    Budget.amount_limit,
                    Category.name.label("category_name"),
                    Subcategory.name.label("subcategory_name"),
                    spent_expr.label("spent"),
                )
                .outerjoin(Category, Budget.category_id == Category.id)
                .outerjoin(Subcategory, Budget.subcategory_id == Subcategory.id)
                .where(*self._user_filter())
                .order_by(
                    Category.name.asc().nulls_last(),
                    Subcategory.name.asc().nulls_last(),
                )
            )
        ).all()
        return rows

    async def get(self, budget_id: int) -> Budget | None:
        return (
            await self.db.execute(
                select(Budget).where(Budget.id == budget_id, *self._user_filter())
            )
        ).scalar_one_or_none()

    async def create(
        self,
        category_id: int | None,
        subcategory_id: int | None,
        amount_limit: Decimal,
    ) -> Budget:
        b = Budget(
            user_id=self.user_id,
            category_id=category_id,
            subcategory_id=subcategory_id,
            amount_limit=amount_limit,
        )
        self.db.add(b)
        await self.db.flush()
        return b

    def update(self, budget: Budget, amount_limit: Decimal) -> None:
        budget.amount_limit = amount_limit

    async def delete(self, budget_id: int) -> bool:
        budget = await self.get(budget_id)
        if budget is None:
            return False
        await self.db.delete(budget)
        return True

    async def get_spending_averages(self, months: list, scope: str) -> Sequence:
        """
        Average monthly spending per category or subcategory over the given months.
        scope: "category" | "subcategory"
        Returns rows with (id, name, avg_monthly).
        """
        if not months:
            return []
        month_count = len(months)
        month_filter = format_date("%Y-%m", Transaction.date).in_(months)
        user_filter = (
            [Transaction.user_id == self.user_id] if self.user_id is not None else []
        )

        if scope == "category":
            stmt = (
                select(
                    Category.id.label("id"),
                    Category.name.label("name"),
                    (func.sum(-Transaction.amount) / month_count).label("avg_monthly"),
                )
                .select_from(Transaction)
                .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .join(Category, Subcategory.category_id == Category.id)
                .where(Transaction.amount < 0, month_filter, *user_filter)
                .group_by(Category.id, Category.name)
                .order_by(func.sum(Transaction.amount).asc())
            )
        else:
            stmt = (
                select(
                    Subcategory.id.label("id"),
                    Subcategory.name.label("name"),
                    (func.sum(-Transaction.amount) / month_count).label("avg_monthly"),
                )
                .select_from(Transaction)
                .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .where(Transaction.amount < 0, month_filter, *user_filter)
                .group_by(Subcategory.id, Subcategory.name)
                .order_by(func.sum(Transaction.amount).asc())
            )
        return (await self.db.execute(stmt)).all()


class AiSummaryCacheQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get(self, period_type: str, period_key: str) -> dict | None:
        if self.user_id is None:
            return None
        row = await self.db.scalar(
            select(AiSummaryCache).where(
                AiSummaryCache.user_id == self.user_id,
                AiSummaryCache.period_type == period_type,
                AiSummaryCache.period_key == period_key,
            )
        )
        return json.loads(row.summary_json) if row else None

    async def set(
        self,
        period_type: str,
        period_key: str,
        summary: dict,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        if self.user_id is None:
            return
        await self.db.execute(
            upsert_insert(self.db, AiSummaryCache)
            .values(
                user_id=self.user_id,
                period_type=period_type,
                period_key=period_key,
                summary_json=json.dumps(summary),
                generated_at=datetime.utcnow(),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            .on_conflict_do_update(
                index_elements=["user_id", "period_type", "period_key"],
                set_={
                    "summary_json": json.dumps(summary),
                    "generated_at": datetime.utcnow(),
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                },
            )
        )

    async def invalidate_all(self) -> None:
        if self.user_id is None:
            return
        await self.db.execute(
            delete(AiSummaryCache).where(AiSummaryCache.user_id == self.user_id)
        )

    async def invalidate_period(self, period_type: str, period_key: str) -> None:
        if self.user_id is None:
            return
        await self.db.execute(
            delete(AiSummaryCache).where(
                AiSummaryCache.user_id == self.user_id,
                AiSummaryCache.period_type == period_type,
                AiSummaryCache.period_key == period_key,
            )
        )

    async def debug_summary(self) -> dict:
        if self.user_id is None:
            return {
                "by_type": [],
                "total_input_tokens": 0,
                "total_output_tokens": 0,
                "total_count": 0,
            }
        rows = (
            await self.db.execute(
                select(
                    AiSummaryCache.period_type,
                    func.count(AiSummaryCache.id).label("count"),
                    func.sum(AiSummaryCache.input_tokens).label("total_input"),
                    func.sum(AiSummaryCache.output_tokens).label("total_output"),
                    func.avg(AiSummaryCache.input_tokens).label("avg_input"),
                    func.avg(AiSummaryCache.output_tokens).label("avg_output"),
                )
                .where(AiSummaryCache.user_id == self.user_id)
                .group_by(AiSummaryCache.period_type)
                .order_by(AiSummaryCache.period_type)
            )
        ).all()
        by_type = [
            {
                "period_type": r.period_type,
                "count": r.count,
                "total_input_tokens": r.total_input or 0,
                "total_output_tokens": r.total_output or 0,
                "avg_input_tokens": round(r.avg_input or 0, 1),
                "avg_output_tokens": round(r.avg_output or 0, 1),
            }
            for r in rows
        ]
        total_in = sum(r["total_input_tokens"] for r in by_type)
        total_out = sum(r["total_output_tokens"] for r in by_type)
        total_count = sum(r["count"] for r in by_type)
        return {
            "by_type": by_type,
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_count": total_count,
        }


class EnrichmentBatchQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def create(
        self,
        batch_num: int,
        row_count: int,
        *,
        csv_import_id: int | None = None,
        simplefin_sync_id: int | None = None,
    ) -> EnrichmentBatch:
        batch = EnrichmentBatch(
            csv_import_id=csv_import_id,
            simplefin_sync_id=simplefin_sync_id,
            batch_num=batch_num,
            row_count=row_count,
            started_at=datetime.utcnow(),
        )
        self.db.add(batch)
        await self.db.flush()
        return batch

    async def complete(
        self, batch_id: int, input_tokens: int, output_tokens: int
    ) -> None:
        await self.db.execute(
            update(EnrichmentBatch)
            .where(EnrichmentBatch.id == batch_id)
            .values(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                status="success",
                completed_at=datetime.utcnow(),
            )
        )

    async def fail(self, batch_id: int) -> None:
        await self.db.execute(
            update(EnrichmentBatch)
            .where(EnrichmentBatch.id == batch_id)
            .values(status="failed", completed_at=datetime.utcnow())
        )

    async def summary(self) -> dict:
        """Return all imports and SimpleFIN syncs with batch details, filtered by user_id."""
        conditions = []
        if self.user_id is not None:
            conditions.append(CsvImport.user_id == self.user_id)

        imports_result = await self.db.execute(
            select(CsvImport).where(*conditions).order_by(CsvImport.imported_at.desc())
        )
        imports = imports_result.scalars().all()

        import_ids = [imp.id for imp in imports]
        batches_result = await self.db.execute(
            select(EnrichmentBatch)
            .where(EnrichmentBatch.csv_import_id.in_(import_ids))
            .order_by(EnrichmentBatch.csv_import_id, EnrichmentBatch.batch_num)
        )
        batches = batches_result.scalars().all()

        batches_by_import: dict[int, list[EnrichmentBatch]] = {}
        for b in batches:
            if b.csv_import_id is not None:
                batches_by_import.setdefault(b.csv_import_id, []).append(b)

        total_input = 0
        total_output = 0
        imports_out = []
        for imp in imports:
            imp_batches = batches_by_import.get(imp.id, [])
            imp_input = sum(b.input_tokens for b in imp_batches)
            imp_output = sum(b.output_tokens for b in imp_batches)
            total_input += imp_input
            total_output += imp_output
            imports_out.append(
                {
                    "id": imp.id,
                    "filename": imp.filename,
                    "imported_at": imp.imported_at.isoformat(),
                    "row_count": imp.row_count,
                    "status": imp.status,
                    "batch_count": len(imp_batches),
                    "total_input_tokens": imp_input,
                    "total_output_tokens": imp_output,
                    "batches": [
                        {
                            "id": b.id,
                            "batch_num": b.batch_num,
                            "row_count": b.row_count,
                            "input_tokens": b.input_tokens,
                            "output_tokens": b.output_tokens,
                            "status": b.status,
                            "started_at": (
                                b.started_at.isoformat() if b.started_at else None
                            ),
                            "completed_at": (
                                b.completed_at.isoformat() if b.completed_at else None
                            ),
                        }
                        for b in imp_batches
                    ],
                }
            )

        # SimpleFIN syncs section
        sfin_conditions = []
        if self.user_id is not None:
            sfin_conditions.append(SimplefinSync.user_id == self.user_id)

        syncs_result = await self.db.execute(
            select(SimplefinSync)
            .where(*sfin_conditions)
            .order_by(SimplefinSync.synced_at.desc())
        )
        syncs = syncs_result.scalars().all()

        sync_ids = [s.id for s in syncs]
        sfin_batches_result = await self.db.execute(
            select(EnrichmentBatch)
            .where(EnrichmentBatch.simplefin_sync_id.in_(sync_ids))
            .order_by(EnrichmentBatch.simplefin_sync_id, EnrichmentBatch.batch_num)
        )
        sfin_batches = sfin_batches_result.scalars().all()

        batches_by_sync: dict[int, list[EnrichmentBatch]] = {}
        for b in sfin_batches:
            if b.simplefin_sync_id is not None:
                batches_by_sync.setdefault(b.simplefin_sync_id, []).append(b)

        syncs_out = []
        for sync in syncs:
            sync_batches = batches_by_sync.get(sync.id, [])
            sync_input = sum(b.input_tokens for b in sync_batches)
            sync_output = sum(b.output_tokens for b in sync_batches)
            total_input += sync_input
            total_output += sync_output
            syncs_out.append(
                {
                    "id": sync.id,
                    "synced_at": sync.synced_at.isoformat(),
                    "status": sync.status,
                    "row_count": sync.row_count,
                    "batch_count": len(sync_batches),
                    "total_input_tokens": sync_input,
                    "total_output_tokens": sync_output,
                    "batches": [
                        {
                            "id": b.id,
                            "batch_num": b.batch_num,
                            "row_count": b.row_count,
                            "input_tokens": b.input_tokens,
                            "output_tokens": b.output_tokens,
                            "status": b.status,
                            "started_at": (
                                b.started_at.isoformat() if b.started_at else None
                            ),
                            "completed_at": (
                                b.completed_at.isoformat() if b.completed_at else None
                            ),
                        }
                        for b in sync_batches
                    ],
                }
            )

        return {
            "imports": imports_out,
            "simplefin_syncs": syncs_out,
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
        }


class SimplefinQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def get_connection(self) -> SimplefinConnection | None:
        if self.user_id is None:
            return None
        return (
            await self.db.execute(
                select(SimplefinConnection).where(
                    SimplefinConnection.user_id == self.user_id
                )
            )
        ).scalar_one_or_none()

    async def upsert_connection(self, access_url: str) -> SimplefinConnection:
        conn = await self.get_connection()
        if conn is not None:
            conn.access_url = access_url
            return conn
        conn = SimplefinConnection(
            user_id=self.user_id,
            access_url=access_url,
            created_at=datetime.utcnow(),
        )
        self.db.add(conn)
        await self.db.flush()
        return conn

    async def delete_connection(self) -> bool:
        conn = await self.get_connection()
        if conn is None:
            return False
        await self.db.delete(conn)
        return True

    async def create_sync(self, connection_id: int, row_count: int) -> SimplefinSync:
        sync = SimplefinSync(
            user_id=self.user_id,
            connection_id=connection_id,
            synced_at=datetime.utcnow(),
            row_count=row_count,
            status="in-progress",
        )
        self.db.add(sync)
        await self.db.flush()
        return sync

    async def get_sync(self, sync_id: int) -> SimplefinSync | None:
        return await self.db.get(SimplefinSync, sync_id)

    async def mark_sync_complete(
        self, sync_id: int, error_message: str | None = None
    ) -> None:
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(status="complete", error_message=error_message)
        )

    async def mark_sync_failed(
        self, sync_id: int, error_message: str | None = None
    ) -> None:
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(status="failed", error_message=error_message)
        )

    async def mark_sync_aborted(self, sync_id: int) -> None:
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(status="aborted")
        )

    async def increment_sync_enriched(self, sync_id: int, count: int) -> None:
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(enriched_rows=SimplefinSync.enriched_rows + count)
        )

    async def set_sync_skipped(self, sync_id: int, count: int) -> None:
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(skipped_duplicates=count)
        )

    async def update_connection_cursor(
        self, connection_id: int, cursor_ts: int
    ) -> None:
        await self.db.execute(
            update(SimplefinConnection)
            .where(SimplefinConnection.id == connection_id)
            .values(last_cursor=cursor_ts, last_synced_at=datetime.utcnow())
        )

    async def reset_cursor(self) -> bool:
        """Clear last_cursor and last_synced_at so next sync fetches last 6 months."""
        conn = await self.get_connection()
        if conn is None:
            return False
        conn.last_cursor = None
        conn.last_synced_at = None
        return True

    async def reset_for_reenrichment(self, sync_id: int) -> None:
        await self.db.execute(
            delete(EnrichmentBatch).where(EnrichmentBatch.simplefin_sync_id == sync_id)
        )
        await self.db.execute(
            update(SimplefinSync)
            .where(SimplefinSync.id == sync_id)
            .values(status="in-progress", enriched_rows=0)
        )

    async def list_syncs(self, limit: int = 20) -> Sequence[SimplefinSync]:
        stmt = (
            select(SimplefinSync).order_by(SimplefinSync.synced_at.desc()).limit(limit)
        )
        if self.user_id is not None:
            stmt = stmt.where(SimplefinSync.user_id == self.user_id)
        return (await self.db.execute(stmt)).scalars().all()


class AlertQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    async def detect_for_transactions(self, transaction_ids: Sequence[int]) -> None:
        """Recompute anomaly alerts for the given transaction IDs.

        Deletes existing alerts for these transactions, then inserts fresh ones
        based on four pattern-based rules:
          - unusual_amount: charge > 2× median of the merchant's prior amounts
          - new_merchant: first-ever transaction for this merchant
          - bill_increase: recurring merchant charge ≥ 10% above prior charge
          - possible_duplicate: same account+merchant+amount within 3 days
        """
        if not transaction_ids:
            return

        # Delete stale alerts for these transactions
        await self.db.execute(
            delete(TransactionAlert).where(
                TransactionAlert.transaction_id.in_(transaction_ids)
            )
        )

        # Load the transactions with their relationships
        stmt = (
            select(Transaction)
            .where(Transaction.id.in_(transaction_ids))
            .options(
                selectinload(Transaction.account),
                selectinload(Transaction.merchant),
            )
        )
        if self.user_id is not None:
            stmt = stmt.where(Transaction.user_id == self.user_id)
        txns = (await self.db.execute(stmt)).scalars().all()

        new_alerts: list[TransactionAlert] = []

        for tx in txns:
            if tx.merchant_id is None:
                continue  # skip unidentified merchants for pattern alerts
            uid = tx.user_id

            # ── new_merchant ─────────────────────────────────────────────────
            prior_count: int = (
                await self.db.scalar(
                    select(func.count(Transaction.id)).where(
                        Transaction.user_id == uid,
                        Transaction.merchant_id == tx.merchant_id,
                        Transaction.id != tx.id,
                    )
                )
                or 0
            )
            if prior_count == 0:
                mname = tx.merchant.name if tx.merchant else "Unknown"
                new_alerts.append(
                    TransactionAlert(
                        user_id=uid,
                        transaction_id=tx.id,
                        alert_type="new_merchant",
                        detail=f"First transaction ever seen for {mname}.",
                        created_at=datetime.utcnow(),
                    )
                )
                # No further checks for brand-new merchants (no history to compare)
                continue

            # ── unusual_amount ───────────────────────────────────────────────
            if prior_count >= 5:
                prior_amounts_result = await self.db.execute(
                    select(Transaction.amount).where(
                        Transaction.user_id == uid,
                        Transaction.merchant_id == tx.merchant_id,
                        Transaction.id != tx.id,
                        Transaction.amount < 0,
                    )
                )
                prior_amounts = [abs(r[0]) for r in prior_amounts_result.all()]
                if prior_amounts:
                    from statistics import median as _med

                    med = _med(prior_amounts)
                    this_amt = abs(tx.amount)
                    if med > 0 and this_amt > med * 2:
                        mname = tx.merchant.name if tx.merchant else "Unknown"
                        new_alerts.append(
                            TransactionAlert(
                                user_id=uid,
                                transaction_id=tx.id,
                                alert_type="unusual_amount",
                                detail=(
                                    f"Median charge at {mname} is "
                                    f"${med:.2f}; this charge is ${this_amt:.2f}."
                                ),
                                created_at=datetime.utcnow(),
                            )
                        )

            # ── bill_increase ────────────────────────────────────────────────
            if tx.is_recurring and tx.amount < 0:
                prev_result = await self.db.execute(
                    select(Transaction.amount)
                    .where(
                        Transaction.user_id == uid,
                        Transaction.merchant_id == tx.merchant_id,
                        Transaction.amount < 0,
                        Transaction.date < tx.date,
                        Transaction.id != tx.id,
                    )
                    .order_by(Transaction.date.desc(), Transaction.id.desc())
                    .limit(1)
                )
                prev_row = prev_result.scalar_one_or_none()
                if prev_row is not None:
                    prev_amt = abs(prev_row)
                    this_amt = abs(tx.amount)
                    if prev_amt > 0 and this_amt >= prev_amt * Decimal("1.1"):
                        mname = tx.merchant.name if tx.merchant else "Unknown"
                        pct = int(((this_amt / prev_amt) - 1) * 100)
                        new_alerts.append(
                            TransactionAlert(
                                user_id=uid,
                                transaction_id=tx.id,
                                alert_type="bill_increase",
                                detail=(
                                    f"{mname} charge increased by {pct}%: "
                                    f"${prev_amt:.2f} → ${this_amt:.2f}."
                                ),
                                created_at=datetime.utcnow(),
                            )
                        )

            # ── possible_duplicate ───────────────────────────────────────────
            window = timedelta(days=3)
            dup_result = await self.db.scalar(
                select(func.count(Transaction.id)).where(
                    Transaction.user_id == uid,
                    Transaction.account_id == tx.account_id,
                    Transaction.merchant_id == tx.merchant_id,
                    Transaction.amount == tx.amount,
                    Transaction.date >= tx.date - window,
                    Transaction.date <= tx.date + window,
                    Transaction.id != tx.id,
                )
            )
            if (dup_result or 0) > 0:
                mname = tx.merchant.name if tx.merchant else "Unknown"
                new_alerts.append(
                    TransactionAlert(
                        user_id=uid,
                        transaction_id=tx.id,
                        alert_type="possible_duplicate",
                        detail=(
                            f"Another {mname} charge of "
                            f"${abs(tx.amount):.2f} exists within 3 days."
                        ),
                        created_at=datetime.utcnow(),
                    )
                )

        for alert in new_alerts:
            self.db.add(alert)

    async def dismiss(self, alert_id: int) -> TransactionAlert | None:
        alert = await self.db.scalar(
            select(TransactionAlert).where(TransactionAlert.id == alert_id)
        )
        if alert is None:
            return None
        if self.user_id is not None and alert.user_id != self.user_id:
            return None
        alert.dismissed = True
        return alert

    async def list_for_transaction(
        self, transaction_id: int
    ) -> Sequence[TransactionAlert]:
        stmt = select(TransactionAlert).where(
            TransactionAlert.transaction_id == transaction_id,
            TransactionAlert.dismissed == False,  # noqa: E712
        )
        if self.user_id is not None:
            stmt = stmt.where(TransactionAlert.user_id == self.user_id)
        return (await self.db.execute(stmt)).scalars().all()

    async def list_unified(
        self,
        alert_type: str | None,
        date_from: date | None,
        date_to: date | None,
        limit: int,
        after_id: str | None,
    ) -> tuple[list[dict], bool, str | None]:
        """Return a unified feed of suspicious transactions and anomaly alerts.

        Items are sorted by transaction date descending, then by transaction id
        descending.  Cursor is a string in the form 'date:tx_id' so both sources
        can be paged consistently.
        """
        uid_filter = self.user_id

        # ── parse cursor ─────────────────────────────────────────────────────
        cursor_date: date | None = None
        cursor_tx_id: int | None = None
        if after_id:
            try:
                parts = after_id.split(":")
                cursor_date = date.fromisoformat(parts[0])
                cursor_tx_id = int(parts[1])
            except (ValueError, IndexError):
                pass

        def _date_cursor_cond(date_col, id_col):
            if cursor_date is None or cursor_tx_id is None:
                return None
            return or_(
                date_col < cursor_date,
                and_(date_col == cursor_date, id_col < cursor_tx_id),
            )

        items: list[dict] = []

        # ── anomaly alerts ───────────────────────────────────────────────────
        if alert_type is None or alert_type != "suspicious":
            a_stmt = (
                select(TransactionAlert)
                .join(Transaction, TransactionAlert.transaction_id == Transaction.id)
                .where(TransactionAlert.dismissed == False)  # noqa: E712
                .options(
                    selectinload(TransactionAlert.transaction).options(
                        selectinload(Transaction.account),
                        selectinload(Transaction.merchant),
                        selectinload(Transaction.subcategory).selectinload(
                            Subcategory.category
                        ),
                        selectinload(Transaction.cardholder),
                        selectinload(Transaction.tags),
                    )
                )
            )
            if uid_filter is not None:
                a_stmt = a_stmt.where(TransactionAlert.user_id == uid_filter)
            if alert_type:
                a_stmt = a_stmt.where(TransactionAlert.alert_type == alert_type)
            if date_from:
                a_stmt = a_stmt.where(Transaction.date >= _as_date(date_from))
            if date_to:
                a_stmt = a_stmt.where(Transaction.date <= _as_date(date_to))
            cond = _date_cursor_cond(Transaction.date, Transaction.id)
            if cond is not None:
                a_stmt = a_stmt.where(cond)
            a_stmt = a_stmt.order_by(
                Transaction.date.desc(), Transaction.id.desc()
            ).limit(limit + 1)
            for alert in (await self.db.execute(a_stmt)).scalars().all():
                tx = alert.transaction
                items.append(
                    {
                        "id": f"a-{alert.id}",
                        "alert_type": alert.alert_type,
                        "detail": alert.detail,
                        "dismissed": alert.dismissed,
                        "transaction": tx,
                        "_sort_date": tx.date,
                        "_sort_tx_id": tx.id,
                    }
                )

        # ── suspicious transactions ──────────────────────────────────────────
        if alert_type is None or alert_type == "suspicious":
            s_stmt = select(Transaction).where(
                Transaction.suspicious_score.isnot(None),
                Transaction.suspicious_score >= 50,
                Transaction.suspicious_override == False,  # noqa: E712
                or_(
                    Transaction.merchant_id.is_(None),
                    ~Transaction.merchant.has(
                        Merchant.not_suspicious == True  # noqa: E712
                    ),
                ),
            )
            if uid_filter is not None:
                s_stmt = s_stmt.where(Transaction.user_id == uid_filter)
            if date_from:
                s_stmt = s_stmt.where(Transaction.date >= _as_date(date_from))
            if date_to:
                s_stmt = s_stmt.where(Transaction.date <= _as_date(date_to))
            cond = _date_cursor_cond(Transaction.date, Transaction.id)
            if cond is not None:
                s_stmt = s_stmt.where(cond)
            s_stmt = (
                s_stmt.options(
                    selectinload(Transaction.account),
                    selectinload(Transaction.merchant),
                    selectinload(Transaction.subcategory).selectinload(
                        Subcategory.category
                    ),
                    selectinload(Transaction.cardholder),
                    selectinload(Transaction.tags),
                )
                .order_by(Transaction.date.desc(), Transaction.id.desc())
                .limit(limit + 1)
            )
            for tx in (await self.db.execute(s_stmt)).scalars().all():
                items.append(
                    {
                        "id": f"s-{tx.id}",
                        "alert_type": "suspicious",
                        "detail": tx.suspicious_reason or "Flagged as suspicious.",
                        "dismissed": False,
                        "transaction": tx,
                        "_sort_date": tx.date,
                        "_sort_tx_id": tx.id,
                    }
                )

        # ── merge & sort ─────────────────────────────────────────────────────
        # Deduplicate by transaction id (a tx can appear as both suspicious and
        # anomaly; suspicious takes precedence for display)
        seen_tx: dict[int, dict] = {}
        for item in items:
            tid = item["_sort_tx_id"]
            if tid not in seen_tx or item["alert_type"] == "suspicious":
                seen_tx[tid] = item
        merged = sorted(
            seen_tx.values(),
            key=lambda x: (x["_sort_date"], x["_sort_tx_id"]),
            reverse=True,
        )

        has_more = len(merged) > limit
        page = merged[:limit]

        next_cursor: str | None = None
        if has_more and page:
            last = page[-1]
            next_cursor = f"{last['_sort_date'].isoformat()}:{last['_sort_tx_id']}"

        return page, has_more, next_cursor


# ---------------------------------------------------------------------------
# ForecastQueries
# ---------------------------------------------------------------------------

_FORECAST_FREQUENCY_RANGES = [
    ("weekly", 5, 10),
    ("biweekly", 11, 18),
    ("monthly", 22, 45),
    ("quarterly", 60, 120),
    ("annual", 300, 400),
]
_FORECAST_MONTHLY_FACTORS: dict[str, Decimal] = {
    "weekly": Decimal(52) / Decimal(12),
    "biweekly": Decimal(26) / Decimal(12),
    "monthly": Decimal(1),
    "quarterly": Decimal(1) / Decimal(3),
    "annual": Decimal(1) / Decimal(12),
}


def _forecast_classify_gap(median_days: float) -> str | None:
    for name, lo, hi in _FORECAST_FREQUENCY_RANGES:
        if lo <= median_days <= hi:
            return name
    return None


class ForecastQueries:
    def __init__(self, db: AsyncSession, user_id: int | None = None) -> None:
        self.db = db
        self.user_id = user_id

    def _user_filter(self) -> list:
        base = [Transaction.is_excluded == False]  # noqa: E712
        if self.user_id is not None:
            base.append(Transaction.user_id == self.user_id)
        return base

    def _transfer_cat_subq(self):
        stmt = select(Category.id).where(Category.name == "Transfer")
        if self.user_id is not None:
            stmt = stmt.where(Category.user_id == self.user_id)
        return stmt.scalar_subquery()

    @staticmethod
    def _month_offset(month: str, offset: int) -> str:
        year, mon = int(month[:4]), int(month[5:7])
        mon += offset
        while mon <= 0:
            mon += 12
            year -= 1
        while mon > 12:
            mon -= 12
            year += 1
        return f"{year:04d}-{mon:02d}"

    async def _get_category_spend(self, month: str) -> dict[str, Decimal]:
        """Expense totals per category for a given month (values are negative)."""
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("category"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    format_date("%Y-%m", Transaction.date) == month,
                    Transaction.amount < 0,
                    *self._user_filter(),
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name)
            )
        ).all()
        return {r.category: Decimal(str(r.total)) for r in rows}

    async def _get_nonrecurring_category_spend(self, month: str) -> dict[str, Decimal]:
        """Like _get_category_spend but excludes is_recurring transactions."""
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("category"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    format_date("%Y-%m", Transaction.date) == month,
                    Transaction.amount < 0,
                    Transaction.is_recurring == False,  # noqa: E712
                    *self._user_filter(),
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name)
            )
        ).all()
        return {r.category: Decimal(str(r.total)) for r in rows}

    async def _get_recurring_category_spend(self, month: str) -> dict[str, Decimal]:
        """Recurring expense totals per category for a given month (negative values)."""
        rows = (
            await self.db.execute(
                select(
                    func.coalesce(Category.name, "Uncategorized").label("category"),
                    func.sum(Transaction.amount).label("total"),
                )
                .select_from(Transaction)
                .outerjoin(Subcategory, Transaction.subcategory_id == Subcategory.id)
                .outerjoin(Category, Subcategory.category_id == Category.id)
                .where(
                    format_date("%Y-%m", Transaction.date) == month,
                    Transaction.amount < 0,
                    Transaction.is_recurring == True,  # noqa: E712
                    *self._user_filter(),
                    or_(
                        Subcategory.category_id.is_(None),
                        ~Subcategory.category_id.in_(self._transfer_cat_subq()),
                    ),
                )
                .group_by(Category.name)
            )
        ).all()
        return {r.category: Decimal(str(r.total)) for r in rows}

    async def _get_budget_limits(self) -> dict[str, Decimal]:
        """Category-level budget limits keyed by category name."""
        budget_filter = []
        if self.user_id is not None:
            budget_filter = [Budget.user_id == self.user_id]
        rows = (
            await self.db.execute(
                select(
                    Category.name.label("category_name"),
                    Budget.amount_limit,
                )
                .join(Category, Budget.category_id == Category.id)
                .where(Budget.category_id.isnot(None), *budget_filter)
            )
        ).all()
        return {r.category_name: Decimal(str(r.amount_limit)) for r in rows}

    async def _get_recurring_items(self) -> list[dict]:
        """Detect recurring groups and return monthly cost + income flag."""
        from collections import defaultdict
        from statistics import median

        rows = await AnalyticsQueries(
            self.db, self.user_id
        ).get_recurring_transactions()
        groups: dict = defaultdict(list)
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
            median_gap = median(gaps)
            frequency = _forecast_classify_gap(median_gap)
            if frequency is None:
                continue
            amounts = [t.amount for t in txns]
            median_amount = median(amounts)
            abs_monthly = (
                abs(Decimal(str(median_amount))) * _FORECAST_MONTHLY_FACTORS[frequency]
            )
            rep = txns[0]
            items.append(
                {
                    "label": rep.merchant_name or rep.description,
                    "monthly_cost": abs_monthly,
                    "is_income": median_amount > 0,
                    "category": rep.category_name or "Uncategorized",
                }
            )
        return items

    async def _get_avg_variable_income(self, current_month: str) -> Decimal:
        """3-month trailing average of non-recurring income (excludes current month)."""
        transfer_filter = or_(
            Subcategory.category_id.is_(None),
            ~Subcategory.category_id.in_(self._transfer_cat_subq()),
        )
        total = Decimal(0)
        months_with_data = 0
        for i in range(1, 4):
            hist_month = self._month_offset(current_month, -i)
            income = (
                await self.db.scalar(
                    select(func.coalesce(func.sum(Transaction.amount), 0))
                    .select_from(Transaction)
                    .outerjoin(
                        Subcategory, Transaction.subcategory_id == Subcategory.id
                    )
                    .where(
                        format_date("%Y-%m", Transaction.date) == hist_month,
                        Transaction.amount > 0,
                        Transaction.is_recurring == False,  # noqa: E712
                        *self._user_filter(),
                        transfer_filter,
                    )
                )
            ) or Decimal(0)
            income_dec = Decimal(str(income))
            if income_dec > 0:
                total += income_dec
                months_with_data += 1
        return total / months_with_data if months_with_data > 0 else Decimal(0)

    async def get_current_month_projection(self) -> dict:
        """End-of-month spend projections split into fixed and variable categories."""
        from calendar import monthrange
        from collections import defaultdict

        today = date.today()
        month = today.strftime("%Y-%m")
        days_elapsed = today.day
        year, mon = today.year, today.month
        days_in_month = monthrange(year, mon)[1]

        # ── Fixed: individual recurring expense items grouped by category ──
        all_recurring = await self._get_recurring_items()
        expense_items = [r for r in all_recurring if not r["is_income"]]

        fixed_by_cat: dict[str, list] = defaultdict(list)
        for item in expense_items:
            fixed_by_cat[item["category"]].append(item)

        budget_limits = await self._get_budget_limits()
        Q = Decimal("0.01")

        fixed_categories = []
        total_fixed = Decimal(0)
        for cat in sorted(fixed_by_cat):
            cat_items = fixed_by_cat[cat]
            cat_total = -sum(i["monthly_cost"] for i in cat_items)
            budget_limit = budget_limits.get(cat)
            over_budget = budget_limit is not None and abs(cat_total) > budget_limit
            total_fixed += cat_total
            fixed_categories.append(
                {
                    "category": cat,
                    "projected": str(cat_total.quantize(Q)),
                    "budget": (
                        str((-budget_limit).quantize(Q))
                        if budget_limit is not None
                        else None
                    ),
                    "over_budget": over_budget,
                    "items": [
                        {
                            "label": i["label"],
                            "monthly_cost": str((-i["monthly_cost"]).quantize(Q)),
                        }
                        for i in cat_items
                    ],
                }
            )

        # ── Variable: non-recurring spend per category, linear projected ───
        fixed_cats = set(fixed_by_cat.keys())

        current_nonrecurring = await self._get_nonrecurring_category_spend(month)

        nonrecurring_history: list[dict[str, Decimal]] = []
        for i in range(1, 4):
            hist_month = self._month_offset(month, -i)
            nrh = await self._get_nonrecurring_category_spend(hist_month)
            if nrh:
                nonrecurring_history.append(nrh)

        variable_cats: set[str] = set(current_nonrecurring.keys())
        for h in nonrecurring_history:
            variable_cats.update(h.keys())
        variable_cats -= fixed_cats

        variable_categories = []
        total_variable = Decimal(0)
        for cat in sorted(variable_cats):
            spent = current_nonrecurring.get(cat, Decimal(0))
            linear = spent * Decimal(days_in_month) / Decimal(max(days_elapsed, 1))
            hist_vals = [h[cat] for h in nonrecurring_history if cat in h]
            if len(hist_vals) >= 2:
                hist_avg = sum(hist_vals, Decimal(0)) / Decimal(len(hist_vals))
                projected = Decimal("0.7") * linear + Decimal("0.3") * hist_avg
            else:
                projected = linear
            budget_limit = budget_limits.get(cat)
            over_budget = budget_limit is not None and abs(projected) > budget_limit
            total_variable += projected
            variable_categories.append(
                {
                    "category": cat,
                    "spent": str(spent.quantize(Q)),
                    "projected": str(projected.quantize(Q)),
                    "budget": (
                        str((-budget_limit).quantize(Q))
                        if budget_limit is not None
                        else None
                    ),
                    "over_budget": over_budget,
                }
            )

        total_projected = total_fixed + total_variable
        return {
            "month": month,
            "days_elapsed": days_elapsed,
            "days_in_month": days_in_month,
            "fixed_categories": fixed_categories,
            "variable_categories": variable_categories,
            "total_projected": str(total_projected.quantize(Q)),
        }

    async def get_cash_flow_forecast(self) -> list[dict]:
        """Projected income/expenses for each of the next 3 months."""
        today = date.today()
        current_month = today.strftime("%Y-%m")

        recurring_items = await self._get_recurring_items()
        variable_income = await self._get_avg_variable_income(current_month)

        variable_history: list[dict[str, Decimal]] = []
        for i in range(1, 4):
            hist_month = self._month_offset(current_month, -i)
            hist = await self._get_nonrecurring_category_spend(hist_month)
            if hist:
                variable_history.append(hist)

        all_var_cats: set[str] = set()
        for h in variable_history:
            all_var_cats.update(h.keys())

        variable_avgs: dict[str, Decimal] = {}
        for cat in all_var_cats:
            vals = [h[cat] for h in variable_history if cat in h]
            if vals:
                variable_avgs[cat] = sum(vals, Decimal(0)) / Decimal(len(vals))

        Q = Decimal("0.01")
        result = []
        cumulative_net = Decimal(0)
        for i in range(1, 4):
            forecast_month = self._month_offset(current_month, i)

            income_items = []
            total_income = Decimal(0)
            for item in recurring_items:
                if item["is_income"]:
                    mc = item["monthly_cost"].quantize(Q)
                    income_items.append(
                        {
                            "label": item["label"],
                            "amount": str(mc),
                            "is_recurring": True,
                        }
                    )
                    total_income += mc
            if variable_income > 0:
                vi = variable_income.quantize(Q)
                income_items.append(
                    {"label": "Other income", "amount": str(vi), "is_recurring": False}
                )
                total_income += vi

            expense_items = []
            total_expenses = Decimal(0)
            for item in recurring_items:
                if not item["is_income"]:
                    mc = item["monthly_cost"].quantize(Q)
                    expense_items.append(
                        {
                            "label": item["label"],
                            "amount": str(-mc),
                            "is_recurring": True,
                        }
                    )
                    total_expenses -= mc
            for cat in sorted(variable_avgs):
                avg = variable_avgs[cat]
                if avg < 0:
                    expense_items.append(
                        {
                            "label": cat,
                            "amount": str(avg.quantize(Q)),
                            "is_recurring": False,
                        }
                    )
                    total_expenses += avg

            net = total_income + total_expenses
            cumulative_net += net
            result.append(
                {
                    "month": forecast_month,
                    "projected_income": str(total_income.quantize(Q)),
                    "projected_expenses": str(total_expenses.quantize(Q)),
                    "projected_net": str(net.quantize(Q)),
                    "cumulative_net": str(cumulative_net.quantize(Q)),
                    "income_items": income_items,
                    "expense_items": expense_items,
                }
            )
        return result
