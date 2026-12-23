"""Add optional duration to usage records.

Additive and non-destructive: one nullable column, existing rows are untouched.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("usage_records", sa.Column("duration_minutes", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_usage_duration_pos", "usage_records", "duration_minutes IS NULL OR (duration_minutes > 0 AND duration_minutes <= 1440)"
    )


def downgrade() -> None:
    op.drop_constraint("ck_usage_duration_pos", "usage_records", type_="check")
    op.drop_column("usage_records", "duration_minutes")
