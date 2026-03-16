"""Add simplefin_raw_json to accounts and transactions

Revision ID: 0009
Revises: 0008
Create Date: 2026-03-14

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("simplefin_raw_json", sa.Text(), nullable=True))
    op.add_column(
        "transactions", sa.Column("simplefin_raw_json", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_column("simplefin_raw_json")
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("simplefin_raw_json")
