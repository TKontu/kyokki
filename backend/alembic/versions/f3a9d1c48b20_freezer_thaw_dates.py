"""Add freezer thaw tracking columns to inventory_item (SL2)

Adds nullable `frozen_at`, `pre_freeze_expiry_date`, and `pre_freeze_expiry_source`
to `inventory_item` so moving food out of the freezer restores the pre-freeze date
on the same day and caps expiry to at most 3 days on a later day.

Revision ID: f3a9d1c48b20
Revises: e7b2c4d89a15
Create Date: 2026-12-22 05:25:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a9d1c48b20"
down_revision: str | Sequence[str] | None = "e7b2c4d89a15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add freezer thaw tracking columns to inventory_item."""
    op.add_column("inventory_item", sa.Column("frozen_at", sa.Date(), nullable=True))
    op.add_column(
        "inventory_item",
        sa.Column("pre_freeze_expiry_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "inventory_item",
        sa.Column("pre_freeze_expiry_source", sa.String(), nullable=True),
    )


def downgrade() -> None:
    """Drop freezer thaw tracking columns from inventory_item."""
    op.drop_column("inventory_item", "pre_freeze_expiry_source")
    op.drop_column("inventory_item", "pre_freeze_expiry_date")
    op.drop_column("inventory_item", "frozen_at")
