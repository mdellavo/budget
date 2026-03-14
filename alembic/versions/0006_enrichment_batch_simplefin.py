"""Add simplefin_sync_id to enrichment_batches and make csv_import_id nullable

Revision ID: 0006
Revises: 0005
Create Date: 2026-03-13

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("enrichment_batches") as batch_op:
        batch_op.alter_column("csv_import_id", nullable=True)
        batch_op.add_column(sa.Column("simplefin_sync_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_enrichment_batches_simplefin_sync_id",
            "simplefin_syncs",
            ["simplefin_sync_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("enrichment_batches") as batch_op:
        batch_op.drop_constraint(
            "fk_enrichment_batches_simplefin_sync_id", type_="foreignkey"
        )
        batch_op.drop_column("simplefin_sync_id")
        batch_op.alter_column("csv_import_id", nullable=False)
