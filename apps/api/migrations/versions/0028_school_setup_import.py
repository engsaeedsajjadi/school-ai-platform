"""One Excel workbook for all of a school's data (D-112): import kind "school_setup", the
sheet of each import row, its cells for the preview, and per-batch options and counts.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_import_batches_kind_valid"), "import_batches", type_="check")
    op.create_check_constraint(
        op.f("ck_import_batches_kind_valid"),
        "import_batches",
        "kind IN ('students', 'teachers', 'school_setup')",
    )
    op.add_column(
        "import_batches",
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "import_batches",
        sa.Column("summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("import_rows", sa.Column("sheet", sa.String(length=32), nullable=True))
    op.add_column(
        "import_rows",
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.drop_constraint(op.f("uq_import_rows_batch_id_row_number"), "import_rows", type_="unique")
    op.create_unique_constraint(
        op.f("uq_import_rows_batch_id_sheet_row_number"),
        "import_rows",
        ["batch_id", "sheet", "row_number"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.execute("DELETE FROM import_batches WHERE kind = 'school_setup'")
    op.drop_constraint(
        op.f("uq_import_rows_batch_id_sheet_row_number"), "import_rows", type_="unique"
    )
    op.create_unique_constraint(
        op.f("uq_import_rows_batch_id_row_number"), "import_rows", ["batch_id", "row_number"]
    )
    op.drop_column("import_rows", "data")
    op.drop_column("import_rows", "sheet")
    op.drop_column("import_batches", "summary")
    op.drop_column("import_batches", "options")
    op.drop_constraint(op.f("ck_import_batches_kind_valid"), "import_batches", type_="check")
    op.create_check_constraint(
        op.f("ck_import_batches_kind_valid"), "import_batches", "kind IN ('students', 'teachers')"
    )
