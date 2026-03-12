"""add simplefin tables and columns

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-10 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "simplefin_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            unique=True,
            nullable=False,
        ),
        sa.Column("access_url", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(), nullable=True),
        sa.Column("last_cursor", sa.Integer(), nullable=True),
    )
    op.create_table(
        "simplefin_syncs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "connection_id",
            sa.Integer(),
            sa.ForeignKey("simplefin_connections.id"),
            nullable=False,
        ),
        sa.Column("synced_at", sa.DateTime(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("enriched_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "skipped_duplicates", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "status", sa.String(20), nullable=False, server_default="'in-progress'"
        ),
    )
    op.add_column(
        "accounts",
        sa.Column("simplefin_account_id", sa.String(200), nullable=True),
    )
    op.add_column(
        "transactions",
        sa.Column("external_id", sa.String(200), nullable=True),
    )
    op.add_column(
        "transactions",
        sa.Column("simplefin_sync_id", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("transactions", "simplefin_sync_id")
    op.drop_column("transactions", "external_id")
    op.drop_column("accounts", "simplefin_account_id")
    op.drop_table("simplefin_syncs")
    op.drop_table("simplefin_connections")
