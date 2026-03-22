"""Add low_confidence_override to transactions

Revision ID: 0013
Revises: 0012
Create Date: 2026-03-22

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "low_confidence_override", sa.Boolean(), nullable=False, server_default="0"
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_column("low_confidence_override")
