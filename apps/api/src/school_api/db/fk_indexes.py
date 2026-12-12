"""Every foreign key gets an index its lookups can use.

PostgreSQL indexes the referenced side of a foreign key, never the referencing side. Without an
index there, deleting or re-keying a parent row (a school, a user, a live session) scans the whole
child table while it holds a lock, and joins from parent to child do the same. This module adds
the missing index to the models; migration 0018 created the existing ones and
tests/test_migrations_and_audit.py checks the live schema with the same rule.

A foreign key counts as covered when some index (primary key and unique constraints included)
starts with columns of the key and those leading columns include every column of the key except
the tenant scope (tenant_id, school_id). The key (tenant_id, school_id, session_id) is covered by
an index on (session_id) or on (tenant_id, session_id, created_at): session_id alone is selective.
"""

import hashlib
from collections.abc import Sequence

from sqlalchemy import Index, MetaData, Table, UniqueConstraint

SCOPE = ("tenant_id", "school_id")


def key_columns(fk_columns: Sequence[str]) -> list[str]:
    return [c for c in fk_columns if c not in SCOPE] or list(fk_columns)


def covers(index_columns: Sequence[str], fk_columns: Sequence[str]) -> bool:
    lead: list[str] = []
    for column in index_columns:
        if column not in fk_columns:
            break
        lead.append(column)
    return set(key_columns(fk_columns)) <= set(lead)


def index_name(table: str, columns: Sequence[str]) -> str:
    name = f"ix_fk_{table}_{'_'.join(columns)}"
    if len(name) <= 63:
        return name
    digest = hashlib.sha256(name.encode()).hexdigest()[:8]
    return f"{name[:54]}_{digest}"


def _existing(table: Table) -> list[list[str]]:
    found = [[c.name for c in table.primary_key.columns]]
    for ix in table.indexes:
        if ix.dialect_options["postgresql"].get("where") is None:
            found.append([c.name for c in ix.columns])
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint):
            found.append([c.name for c in constraint.columns])
    return found


def index_foreign_keys(metadata: MetaData) -> None:
    for table in metadata.tables.values():
        existing = _existing(table)
        fks = sorted(table.foreign_key_constraints, key=lambda fk: -len(fk.columns))
        for fk in fks:
            cols = [c.name for c in fk.columns]
            if any(covers(e, cols) for e in existing):
                continue
            key = key_columns(cols)
            Index(index_name(table.name, key), *(table.c[c] for c in key))
            existing.append(key)
