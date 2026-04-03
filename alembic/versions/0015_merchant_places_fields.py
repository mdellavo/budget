"""Add Google Places fields to merchants

Revision ID: 0015
Revises: 0014
Create Date: 2026-03-31

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0015"
down_revision: Union[str, None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("merchants") as batch_op:
        batch_op.add_column(sa.Column("place_id", sa.String(200), nullable=True))
        batch_op.add_column(
            sa.Column("formatted_address", sa.String(500), nullable=True)
        )
        batch_op.add_column(sa.Column("phone", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("google_types", sa.String(500), nullable=True))
        batch_op.add_column(sa.Column("place_fetched_at", sa.DateTime, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("merchants") as batch_op:
        for col in (
            "place_fetched_at",
            "google_types",
            "phone",
            "formatted_address",
            "place_id",
        ):
            batch_op.drop_column(col)
