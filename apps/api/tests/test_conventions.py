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
