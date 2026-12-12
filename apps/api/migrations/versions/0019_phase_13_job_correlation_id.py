"""Phase 13: background jobs keep the correlation id of the request that queued them.

The worker runs each job under that id, so its log lines and audit entries join the trace of
the request that caused them. Adding a nullable column without a default is a metadata-only
change in PostgreSQL: it takes a brief lock and rewrites nothing.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("background_jobs", sa.Column("correlation_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("background_jobs", "correlation_id")
