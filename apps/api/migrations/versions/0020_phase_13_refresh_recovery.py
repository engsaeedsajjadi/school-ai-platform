"""Phase 13: remember whether a session's last rotation was a recovery.

A web client whose refresh response never arrived (the page was reloaded mid-request) may
ask once to rotate the token it still holds. A second recovery in a row is treated as token
reuse, so two holders of one session cannot keep passing it back and forth. Adding a column
with a constant default is a metadata-only change in PostgreSQL 11 and later.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "auth_sessions",
        sa.Column(
            "last_rotation_recovered", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    op.drop_column("auth_sessions", "last_rotation_recovered")
