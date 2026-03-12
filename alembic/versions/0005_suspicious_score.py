"""add suspicious_score and suspicious_reason to transactions

Revision ID: 0005
Revises: 0004
Create Date: 2026-03-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("suspicious_score", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("suspicious_reason", sa.String(500), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("suspicious_reason")
        batch_op.drop_column("suspicious_score")
