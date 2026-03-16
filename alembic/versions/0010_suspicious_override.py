"""Add suspicious_override to transactions and not_suspicious to merchants

Revision ID: 0010
Revises: 0009
Create Date: 2026-03-15

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "suspicious_override", sa.Boolean(), nullable=False, server_default="0"
        ),
    )
    op.add_column(
        "merchants",
        sa.Column("not_suspicious", sa.Boolean(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("suspicious_override")
    with op.batch_alter_table("merchants") as batch_op:
        batch_op.drop_column("not_suspicious")
