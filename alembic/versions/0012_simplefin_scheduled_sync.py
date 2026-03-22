"""Add scheduled_job_id, sync_interval_hours, auto_sync_enabled to simplefin_connections

Revision ID: 0012
Revises: 0011
Create Date: 2026-03-22

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op  # type: ignore[attr-defined]

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("simplefin_connections") as batch_op:
        batch_op.add_column(
            sa.Column("scheduled_job_id", sa.String(200), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "sync_interval_hours",
                sa.Integer(),
                nullable=False,
                server_default="12",
            )
        )
        batch_op.add_column(
            sa.Column(
                "auto_sync_enabled",
                sa.Boolean(),
                nullable=False,
                server_default="1",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("simplefin_connections") as batch_op:
        batch_op.drop_column("auto_sync_enabled")
        batch_op.drop_column("sync_interval_hours")
        batch_op.drop_column("scheduled_job_id")
