"""Merchant unique by name + location

Revision ID: 0014
Revises: 0013
Create Date: 2026-03-30

"""

from typing import Sequence, Union

from alembic import op  # type: ignore[attr-defined]

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Remove the old (user_id, name) unique constraint.
    if op.get_bind().dialect.name == "sqlite":
        # SQLite cannot DROP constraints in-place, so recreate the table.
        with op.batch_alter_table("merchants", recreate="always"):
            pass
    else:
        op.drop_constraint("merchants_user_id_name_key", "merchants", type_="unique")

    # Add functional unique index so (user_id, name, COALESCE(location, '')) is
    # unique — merchants with the same name but different locations are distinct,
    # while two merchants with the same name and NULL location are still prevented.
    op.execute(
        "CREATE UNIQUE INDEX uq_merchants_user_name_loc "
        "ON merchants(user_id, name, COALESCE(location, ''))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_merchants_user_name_loc")
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table("merchants", recreate=recreate) as batch_op:
        batch_op.create_unique_constraint(
            "uq_merchants_user_id_name", ["user_id", "name"]
        )
