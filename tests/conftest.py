import os
from datetime import date
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from budget.auth import get_current_user
from budget.database import Base, get_db
from budget.main import app
from budget.models import (
    Account,
    CardHolder,
    Category,
    Merchant,
    Subcategory,
    Transaction,
    User,
)


class _AnonUser:
    """Minimal stand-in for User in tests — has id=1 to satisfy NOT NULL user_id FKs."""

    id = 1
    email = "test@example.com"
    name = "Test"


# Set TEST_DATABASE_URL (e.g. postgresql+asyncpg://...) to run against another
# database; its tables are dropped and recreated for every test.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")


@pytest_asyncio.fixture
async def engine():
    eng = create_async_engine(TEST_DATABASE_URL)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        # Fixtures use user_id=1; PostgreSQL enforces the FK (SQLite does not).
        await conn.execute(
            insert(User).values(
                email="fixture-user@example.com", name="Test", password_hash="!"
            )
        )
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def db_session(engine):
    factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session):
    async def _override_get_db():
        yield db_session

    async def _override_get_current_user():
        return _AnonUser()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def unauthed_client(db_session):
    """Client that overrides only get_db — auth runs for real."""

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Data helper fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def make_account(db_session):
    async def _make(name="Checking", institution=None, account_type=None):
        acct = Account(
            name=name, institution=institution, account_type=account_type, user_id=1
        )
        db_session.add(acct)
        await db_session.flush()
        await db_session.commit()
        return acct

    return _make


@pytest_asyncio.fixture
async def make_merchant(db_session):
    async def _make(name="Test Merchant", location=None):
        m = Merchant(name=name, location=location, user_id=1)
        db_session.add(m)
        await db_session.flush()
        await db_session.commit()
        return m

    return _make


@pytest_asyncio.fixture
async def make_category(db_session):
    async def _make(cat_name="Food & Drink", sub_name="Restaurants"):
        cat = Category(name=cat_name, user_id=1)
        db_session.add(cat)
        await db_session.flush()
        sub = Subcategory(category_id=cat.id, name=sub_name)
        db_session.add(sub)
        await db_session.flush()
        await db_session.commit()
        return cat, sub

    return _make


@pytest_asyncio.fixture
async def make_cardholder(db_session):
    async def _make(card_number="1234", name=None):
        ch = CardHolder(card_number=card_number, name=name, user_id=1)
        db_session.add(ch)
        await db_session.flush()
        await db_session.commit()
        return ch

    return _make


@pytest_asyncio.fixture
async def make_user(db_session):
    from budget.auth import hash_password
    from budget.models import User

    async def _make(email="test@example.com", name="Test User", password="password"):
        user = User(email=email, name=name, password_hash=hash_password(password))
        db_session.add(user)
        await db_session.flush()
        await db_session.commit()
        return user

    return _make


@pytest_asyncio.fixture
async def make_transaction(db_session):
    async def _make(
        account_id,
        amount=Decimal("-10.00"),
        description="Test transaction",
        txn_date=None,
        merchant_id=None,
        subcategory_id=None,
        is_recurring=False,
        is_refund=False,
        is_international=False,
        payment_channel=None,
        csv_import_id=None,
        raw_description=None,
        cardholder_id=None,
        confidence_score=None,
        suspicious_score=None,
        suspicious_reason=None,
        is_pending=False,
    ):
        if txn_date is None:
            txn_date = date(2024, 1, 15)
        tx = Transaction(
            user_id=1,
            account_id=account_id,
            date=txn_date,
            description=description,
            raw_description=raw_description,
            amount=amount,
            merchant_id=merchant_id,
            subcategory_id=subcategory_id,
            is_recurring=is_recurring,
            is_refund=is_refund,
            is_international=is_international,
            payment_channel=payment_channel,
            csv_import_id=csv_import_id,
            cardholder_id=cardholder_id,
            confidence_score=confidence_score,
            suspicious_score=suspicious_score,
            suspicious_reason=suspicious_reason,
            is_pending=is_pending,
        )
        db_session.add(tx)
        await db_session.flush()
        await db_session.commit()
        return tx

    return _make
