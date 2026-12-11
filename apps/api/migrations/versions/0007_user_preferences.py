"""Phase 3b: interface language and theme as user preferences (D-13, D-14)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-11 00:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("locale", sa.String(length=8), server_default="fa", nullable=False)
    )
    op.add_column(
        "users", sa.Column("theme", sa.String(length=8), server_default="system", nullable=False)
    )
    op.create_check_constraint(op.f("ck_users_locale_valid"), "users", "locale IN ('fa', 'en')")
    op.create_check_constraint(
        op.f("ck_users_theme_valid"), "users", "theme IN ('system', 'light', 'dark')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_theme_valid"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_locale_valid"), "users", type_="check")
    op.drop_column("users", "theme")
    op.drop_column("users", "locale")
