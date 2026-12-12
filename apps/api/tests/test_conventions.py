import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "school_api"


def test_every_get_db_dependency_is_function_scoped() -> None:
    """FastAPI caches a dependency per (callable, scope): a route that mixes
    Depends(get_db) with Depends(get_db, scope="function") gets two sessions, and
    the tenant set for row-level security on one is missing on the other. The
    function scope also commits before the response is sent."""
    bad = [
        f"{path.relative_to(SRC)}:{n}"
        for path in SRC.rglob("*.py")
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"Depends\(get_db\)", line)
    ]
    assert bad == [], f'use Depends(get_db, scope="function") in: {bad}'


def test_foreign_key_index_rule() -> None:
    from school_api.db.fk_indexes import covers, index_name

    # The scope columns may lead; the key's own column must be among the leading columns.
    assert covers(["session_id"], ["tenant_id", "school_id", "session_id"])
    assert covers(
        ["tenant_id", "session_id", "created_at"], ["tenant_id", "school_id", "session_id"]
    )
    assert not covers(
        ["tenant_id", "created_at", "session_id"], ["tenant_id", "school_id", "session_id"]
    )
    assert not covers(["created_at", "session_id"], ["session_id"])
    # A key made only of scope columns needs all of them in front.
    assert covers(["tenant_id", "school_id"], ["tenant_id", "school_id"])
    assert not covers(["tenant_id"], ["tenant_id", "school_id"])
    long = index_name("a" * 40, ["b" * 30])
    assert len(long) == 63 and long != index_name("a" * 40, ["c" * 30])
