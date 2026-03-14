"""Add simplefin_sync_enabled to accounts

Revision ID: 0007
Revises: 0006
Create Date: 2026-03-13

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column(
            "simplefin_sync_enabled", sa.Boolean(), nullable=False, server_default="1"
        ),
    )


def downgrade() -> None:
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_column("simplefin_sync_enabled")
