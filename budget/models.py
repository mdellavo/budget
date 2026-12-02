from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

transaction_tags = Table(
    "transaction_tags",
    Base.metadata,
    Column("transaction_id", ForeignKey("transactions.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    google_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    accounts: Mapped[list["Account"]] = relationship(back_populates="user")
    csv_imports: Mapped[list["CsvImport"]] = relationship(back_populates="user")
    categories: Mapped[list["Category"]] = relationship(back_populates="user")
    merchants: Mapped[list["Merchant"]] = relationship(back_populates="user")
    cardholders: Mapped[list["CardHolder"]] = relationship(back_populates="user")
    tags: Mapped[list["Tag"]] = relationship(back_populates="user")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="user")
    budgets: Mapped[list["Budget"]] = relationship(back_populates="user")
    simplefin_connection: Mapped["SimplefinConnection | None"] = relationship(
        back_populates="user", uselist=False
    )
    simplefin_syncs: Mapped[list["SimplefinSync"]] = relationship(back_populates="user")


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    institution: Mapped[str | None] = mapped_column(String(200))
    account_type: Mapped[str | None] = mapped_column(String(100))
    simplefin_account_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    simplefin_sync_enabled: Mapped[bool] = mapped_column(
        default=True, server_default="1"
    )
    simplefin_raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user: Mapped["User"] = relationship(back_populates="accounts")
    csv_imports: Mapped[list["CsvImport"]] = relationship(back_populates="account")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="account")


class CsvImport(Base):
    __tablename__ = "csv_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    filename: Mapped[str] = mapped_column(String(500))
    imported_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    row_count: Mapped[int]
    enriched_rows: Mapped[int] = mapped_column(default=0, server_default="0")
    skipped_duplicates: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(
        String(20), default="in-progress", server_default="'in-progress'"
    )
    column_mapping: Mapped[str | None] = mapped_column(String(1000))

    user: Mapped["User"] = relationship(back_populates="csv_imports")
    account: Mapped[Account] = relationship(back_populates="csv_imports")
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="csv_import"
    )
    batches: Mapped[list["EnrichmentBatch"]] = relationship(back_populates="csv_import")


class EnrichmentBatch(Base):
    __tablename__ = "enrichment_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    csv_import_id: Mapped[int | None] = mapped_column(
        ForeignKey("csv_imports.id"), nullable=True
    )
    simplefin_sync_id: Mapped[int | None] = mapped_column(
        ForeignKey("simplefin_syncs.id"), nullable=True
    )
    batch_num: Mapped[int]
    row_count: Mapped[int]
    input_tokens: Mapped[int] = mapped_column(default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(
        String(20), default="success", server_default="'success'"
    )
    started_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)

    csv_import: Mapped[Optional["CsvImport"]] = relationship(back_populates="batches")
    simplefin_sync: Mapped[Optional["SimplefinSync"]] = relationship(
        back_populates="batches"
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    classification: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # values: 'need', 'want', or NULL (unclassified)

    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user: Mapped["User"] = relationship(back_populates="categories")
    subcategories: Mapped[list["Subcategory"]] = relationship(back_populates="category")


class Subcategory(Base):
    __tablename__ = "subcategories"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    name: Mapped[str] = mapped_column(String(200))
    classification: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # values: 'need', 'want', or NULL (unclassified)

    __table_args__ = (UniqueConstraint("category_id", "name"),)

    category: Mapped[Category] = relationship(back_populates="subcategories")
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="subcategory"
    )


class Merchant(Base):
    __tablename__ = "merchants"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(200))
    not_suspicious: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    place_id: Mapped[str | None] = mapped_column(String(200))
    formatted_address: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(50))
    google_types: Mapped[str | None] = mapped_column(String(500))
    place_fetched_at: Mapped[datetime | None] = mapped_column(DateTime)

    # Uniqueness enforced by DB functional index managed by Alembic:
    # UNIQUE(user_id, name, COALESCE(location, '')) — merchants with the same
    # name but different locations are distinct.

    user: Mapped["User"] = relationship(back_populates="merchants")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="merchant")


class CardHolder(Base):
    __tablename__ = "cardholders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str | None] = mapped_column(String(200))
    card_number: Mapped[str | None] = mapped_column(String(20))

    __table_args__ = (UniqueConstraint("user_id", "card_number"),)

    user: Mapped["User"] = relationship(back_populates="cardholders")
    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="cardholder"
    )


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))

    __table_args__ = (UniqueConstraint("user_id", "name"),)

    user: Mapped["User"] = relationship(back_populates="tags")
    transactions: Mapped[list["Transaction"]] = relationship(
        secondary=transaction_tags, back_populates="tags"
    )


class Budget(Base):
    __tablename__ = "budgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # exactly one of these two is non-null (enforced in application logic)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id"), nullable=True
    )
    subcategory_id: Mapped[int | None] = mapped_column(
        ForeignKey("subcategories.id"), nullable=True
    )
    amount_limit: Mapped[Decimal] = mapped_column(Numeric(12, 2))  # positive
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "category_id"),
        UniqueConstraint("user_id", "subcategory_id"),
    )

    user: Mapped["User"] = relationship(back_populates="budgets")
    category: Mapped["Category | None"] = relationship()
    subcategory: Mapped["Subcategory | None"] = relationship()


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    csv_import_id: Mapped[int | None] = mapped_column(ForeignKey("csv_imports.id"))
    date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(500))
    raw_description: Mapped[str | None] = mapped_column(String(500))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.id"))
    subcategory_id: Mapped[int | None] = mapped_column(ForeignKey("subcategories.id"))
    cardholder_id: Mapped[int | None] = mapped_column(ForeignKey("cardholders.id"))
    notes: Mapped[str | None] = mapped_column(String(1000))
    is_recurring: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    is_excluded: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    is_refund: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    is_international: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    payment_channel: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # values: 'purchase' | 'refund' | 'fee' | 'interest' | 'p2p' | 'atm' | 'transfer' | 'payroll'
    fingerprint: Mapped[str | None] = mapped_column(String(16), nullable=True)
    linked_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id"), nullable=True
    )
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    simplefin_sync_id: Mapped[int | None] = mapped_column(
        ForeignKey("simplefin_syncs.id"), nullable=True
    )
    confidence_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    suspicious_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    suspicious_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    suspicious_override: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    low_confidence_override: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    is_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    simplefin_raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("user_id", "fingerprint"),)

    user: Mapped["User"] = relationship(back_populates="transactions")
    account: Mapped[Account] = relationship(back_populates="transactions")
    csv_import: Mapped[CsvImport | None] = relationship(back_populates="transactions")
    merchant: Mapped["Merchant | None"] = relationship(back_populates="transactions")
    subcategory: Mapped[Subcategory | None] = relationship(
        back_populates="transactions"
    )
    cardholder: Mapped["CardHolder | None"] = relationship(
        back_populates="transactions"
    )
    tags: Mapped[list[Tag]] = relationship(
        secondary=transaction_tags, back_populates="transactions"
    )


class SimplefinConnection(Base):
    __tablename__ = "simplefin_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    access_url: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    last_synced_at: Mapped[datetime | None] = mapped_column(nullable=True)
    last_cursor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    scheduled_job_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sync_interval_hours: Mapped[int] = mapped_column(
        Integer, default=12, server_default="12"
    )
    auto_sync_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )

    user: Mapped["User"] = relationship(back_populates="simplefin_connection")
    syncs: Mapped[list["SimplefinSync"]] = relationship(back_populates="connection")


class SimplefinSync(Base):
    __tablename__ = "simplefin_syncs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    connection_id: Mapped[int] = mapped_column(ForeignKey("simplefin_connections.id"))
    synced_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    row_count: Mapped[int]
    enriched_rows: Mapped[int] = mapped_column(default=0, server_default="0")
    skipped_duplicates: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(
        String(20), default="in-progress", server_default="'in-progress'"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship(back_populates="simplefin_syncs")
    connection: Mapped["SimplefinConnection"] = relationship(back_populates="syncs")
    batches: Mapped[list["EnrichmentBatch"]] = relationship(
        back_populates="simplefin_sync"
    )


class TransactionAlert(Base):
    __tablename__ = "transaction_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), index=True
    )
    alert_type: Mapped[str] = mapped_column(String(50))
    # values: 'unusual_amount' | 'new_merchant' | 'bill_increase' | 'possible_duplicate'
    detail: Mapped[str] = mapped_column(String(500))
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    transaction: Mapped["Transaction"] = relationship("Transaction")


class AiSummaryCache(Base):
    __tablename__ = "ai_summary_cache"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    period_type: Mapped[str] = mapped_column(
        String(10)
    )  # 'monthly' | 'yearly' | 'overview'
    period_key: Mapped[str] = mapped_column(
        String(50)
    )  # '2026-02' | '2026' | 'YYYY-MM-DD:YYYY-MM-DD' | 'all'
    summary_json: Mapped[str] = mapped_column(String(8000))
    generated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    input_tokens: Mapped[int] = mapped_column(default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(default=0, server_default="0")

    __table_args__ = (UniqueConstraint("user_id", "period_type", "period_key"),)
