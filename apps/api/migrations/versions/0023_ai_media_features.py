"""AI, REM-007: the ledger also records reading images (ocr), speech to text (stt) and text to
speech (tts). The image, audio and text are never stored (D-104).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "feature IN ('tutor', 'draft', 'essay_feedback', 'embedding')"
NEW = "feature IN ('tutor', 'draft', 'essay_feedback', 'embedding', 'ocr', 'stt', 'tts')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_ai_requests_feature_valid"), "ai_requests", type_="check")
    op.create_check_constraint(op.f("ck_ai_requests_feature_valid"), "ai_requests", NEW)


def downgrade() -> None:
    # The ledger rows of the removed features go with them.
    op.execute("DELETE FROM ai_requests WHERE feature IN ('ocr', 'stt', 'tts')")
    op.drop_constraint(op.f("ck_ai_requests_feature_valid"), "ai_requests", type_="check")
    op.create_check_constraint(op.f("ck_ai_requests_feature_valid"), "ai_requests", OLD)
