import pytest
from fastapi.testclient import TestClient

from school_api import cli
from tests.conftest import login


def test_bootstrap_admin_creates_once(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    assert (
        cli.main(["bootstrap-admin", "--email", "Root@Ops.example.com", "--display-name", "Root"])
        == 0
    )
    token = login(client, "root@ops.example.com", "bootstrap-password-long")
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["platform_role"] == "platform_super_admin"
    assert "platform.tenants.create" in me["permissions"]
    # A second super admin cannot be created through the bootstrap path.
    assert (
        cli.main(["bootstrap-admin", "--email", "two@ops.example.com", "--display-name", "Two"])
        == 1
    )


def test_bootstrap_admin_rejects_short_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "short")
    with pytest.raises(SystemExit):
        cli.main(["bootstrap-admin", "--email", "a@ops.example.com", "--display-name", "A"])


def test_committed_openapi_contract_is_current() -> None:
    from pathlib import Path

    committed = Path(__file__).resolve().parents[3] / "docs" / "api" / "openapi.json"
    assert committed.read_text(encoding="utf-8") == cli.openapi_document(), (
        "API changed: run `uv run school-api openapi > ../../docs/api/openapi.json`"
    )


def test_bootstrap_admin_stores_the_address_login_will_look_up(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An internationalised domain typed in Punycode: login normalises it to Unicode before
    # the lookup, so the stored address must be the normalised one too.
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    email = "Ops@XN--MGBH0FB.example.com"
    assert cli.main(["bootstrap-admin", "--email", email, "--display-name", "Ops"]) == 0
    login(client, email, "bootstrap-password-long")


def test_bootstrap_admin_rejects_malformed_email(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cli.PASSWORD_ENV, "bootstrap-password-long")
    assert cli.main(["bootstrap-admin", "--email", "admin", "--display-name", "A"]) == 1
    # The refusal leaves the bootstrap path open for a valid address.
    assert (
        cli.main(["bootstrap-admin", "--email", "admin@ops.example.com", "--display-name", "A"])
        == 0
    )
