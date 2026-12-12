"""Branding (REM-010, spec v2 §5.2 and §11.1): organization and school name, color and logo."""

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from school_api.db.context import set_tenant
from school_api.db.session import get_sessionmaker
from school_api.modules.branding.models import Branding
from school_api.modules.branding.service import MIN_CONTRAST, contrast
from tests.conftest import World, auth, grant, login, main_school, make_school, make_user
from tests.test_lms import PDF, storage  # noqa: F401 - the storage fixture

T = "/api/v1/tenants/{}"


def _png(color: str = "#1d4ed8") -> bytes:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(out, "PNG")
    return out.getvalue()


def test_contrast_matches_wcag() -> None:
    assert round(contrast("#000000", "#ffffff"), 1) == 21.0
    assert contrast("#ffffff", "#ffffff") == 1.0
    # #767676 is the lightest grey that passes AA on white.
    assert contrast("#767676", "#ffffff") >= MIN_CONTRAST > contrast("#777777", "#ffffff")


def test_a_school_inherits_the_organization_branding_field_by_field(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    school = main_school(db, world.tenant_a)
    admin = make_user(db, "sa@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin", school)
    db.commit()
    base = T.format(tid)
    owner = auth(login(client, world.owner_a.email))
    student = auth(login(client, world.student_a.email))

    # Defaults: the tenant's and the school's own names, no color, no logo.
    r = client.get(f"{base}/branding", headers=student)
    assert r.status_code == 200, r.text
    assert r.json()["display_name"] == world.tenant_a.name
    assert r.json()["primary_color"] is None and r.json()["logo_url"] is None

    r = client.patch(
        f"{base}/branding",
        json={"display_name": "  Shining Schools  ", "primary_color": "#1D4ED8"},
        headers=owner,
    )
    assert r.status_code == 200, r.text
    assert r.json()["display_name"] == "Shining Schools"
    assert r.json()["primary_color"] == "#1d4ed8" and r.json()["on_primary"] == "#ffffff"

    # The school shows its own name and the organization's color until it sets its own.
    url = f"{base}/branding?school_id={school.id}"
    got = client.get(url, headers=student).json()
    assert got["display_name"] == school.name and got["primary_color"] == "#1d4ed8"
    assert got["own"] == {"display_name": None, "primary_color": None, "logo_url": None}

    sa = auth(login(client, admin.email))
    r = client.patch(
        f"{base}/schools/{school.id}/branding", json={"primary_color": "#7c2d12"}, headers=sa
    )
    assert r.status_code == 200, r.text
    got = client.get(url, headers=student).json()
    assert got["primary_color"] == "#7c2d12" and got["own"]["primary_color"] == "#7c2d12"
    # null clears the school's value: the organization's shows again.
    client.patch(f"{base}/schools/{school.id}/branding", json={"primary_color": None}, headers=sa)
    assert client.get(url, headers=student).json()["primary_color"] == "#1d4ed8"

    rows = db.execute(
        text("SELECT action FROM audit_events WHERE action LIKE 'branding.%'")
    ).scalars()
    assert list(rows) == ["branding.updated"] * 3


def test_only_admins_of_the_right_level_edit_branding(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    school = main_school(db, world.tenant_a)
    other = make_school(db, world.tenant_a, "other")
    admin = make_user(db, "sa@a.example.com")
    grant(db, admin, world.tenant_a, "school_admin", school)
    db.commit()
    base = T.format(tid)
    body = {"primary_color": "#1d4ed8"}
    sa = auth(login(client, admin.email))

    # A school admin may not change the organization's branding nor another school's.
    assert client.patch(f"{base}/branding", json=body, headers=sa).status_code == 403
    assert (
        client.patch(f"{base}/schools/{other.id}/branding", json=body, headers=sa).status_code
        == 403
    )
    for user in (world.teacher_a, world.student_a):
        h = auth(login(client, user.email))
        assert client.patch(f"{base}/branding", json=body, headers=h).status_code == 403
        r = client.patch(f"{base}/schools/{school.id}/branding", json=body, headers=h)
        assert r.status_code == 403

    # Another tenant's owner gets nothing here, and no school of theirs can be named.
    b_owner = auth(login(client, world.owner_b.email))
    assert client.get(f"{base}/branding", headers=b_owner).status_code in (403, 404)
    assert client.patch(f"{base}/branding", json=body, headers=b_owner).status_code in (403, 404)
    owner = auth(login(client, world.owner_a.email))
    b_school = main_school(db, world.tenant_b)
    r = client.patch(f"{T.format(tid)}/schools/{b_school.id}/branding", json=body, headers=owner)
    assert r.status_code == 404
    r = client.get(f"{base}/branding?school_id={b_school.id}", headers=owner)
    assert r.status_code == 404

    # Unreadable colors and unknown fields are refused.
    r = client.patch(f"{base}/branding", json={"primary_color": "#fde047"}, headers=owner)
    assert r.status_code == 422 and r.json()["error"]["code"] == "brand_color_low_contrast"
    for bad in ({"primary_color": "blue"}, {"display_name": "x"}, {"theme": "dark"}):
        assert client.patch(f"{base}/branding", json=bad, headers=owner).status_code == 422


def test_branding_rows_stay_inside_their_tenant(
    client: TestClient, db: Session, world: World
) -> None:
    for w in (world.owner_a, world.owner_b):
        h = auth(login(client, w.email))
        tenant = world.tenant_a if w is world.owner_a else world.tenant_b
        r = client.patch(
            f"{T.format(tenant.id)}/branding", json={"display_name": f"Brand {w.email}"}, headers=h
        )
        assert r.status_code == 200
    h = auth(login(client, world.owner_a.email))
    assert client.get(f"{T.format(world.tenant_a.id)}/branding", headers=h).json()[
        "display_name"
    ] == ("Brand " + world.owner_a.email)
    # Row-level security: the app role sees only the selected tenant's row, and none without.
    with get_sessionmaker()() as s:
        assert s.execute(text("SELECT count(*) FROM brandings")).scalar() == 0
        set_tenant(s, world.tenant_a.id)
        names = s.execute(text("SELECT display_name FROM brandings")).scalars().all()
        assert names == ["Brand " + world.owner_a.email]
        s.add(Branding(tenant_id=world.tenant_b.id, display_name="Planted"))
        with pytest.raises(ProgrammingError, match="row-level security"):
            s.flush()


@pytest.mark.usefixtures("storage")
def test_a_logo_is_checked_stored_and_served_publicly(
    client: TestClient, db: Session, world: World
) -> None:
    tid = world.tenant_a.id
    base = T.format(tid)
    owner = auth(login(client, world.owner_a.email))
    student = auth(login(client, world.student_a.email))
    upload = f"{base}/branding/logo"

    def send(data: bytes, h: dict[str, str] = owner, name: str = "logo.png"):  # type: ignore[no-untyped-def]
        return client.post(upload, files={"file": (name, data, "image/png")}, headers=h)

    assert send(_png(), student).status_code == 403
    r = send(PDF, name="logo.png")
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_file_type"
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert send(svg, name="logo.svg").status_code == 415
    assert send(b"\x89PNG\r\n\x1a\n" + b"\0" * (513 * 1024)).status_code == 413
    assert send(b"").status_code == 422

    png = _png()
    r = send(png)
    assert r.status_code == 200, r.text
    first = r.json()["logo_url"]
    assert first.startswith(f"/api/v1/branding/{tid}/")
    served = client.get(first)  # no login: e-mails and the sign-in page show it
    assert served.status_code == 200 and served.content == png
    assert served.headers["content-type"] == "image/png"
    assert "immutable" in served.headers["cache-control"]
    assert served.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in served.headers["content-security-policy"]

    # A school without its own logo shows the organization's.
    school = main_school(db, world.tenant_a)
    got = client.get(f"{base}/branding?school_id={school.id}", headers=student).json()
    assert got["logo_url"] == first and got["own"]["logo_url"] is None

    # A new logo gets a new URL, and the old one is gone and queued for deletion.
    r = send(_png("#7c2d12"))
    second = r.json()["logo_url"]
    assert second != first and client.get(first).status_code == 404
    jobs = db.execute(
        text("SELECT count(*) FROM background_jobs WHERE kind = 'lms.delete_objects'")
    ).scalar()
    assert jobs == 1

    # Guessing does not help: another tenant id, a short or wrong version are all 404.
    version = second.rsplit("/", 1)[1]
    assert client.get(second.replace(str(tid), str(world.tenant_b.id))).status_code == 404
    assert client.get(second.replace(version, version[:4])).status_code == 404
    assert client.get(second.replace(version, "0" * 16)).status_code == 404

    # The logo counts against the tenant's storage.
    from school_api.modules.billing.entitlements import _storage_bytes

    assert _storage_bytes(db, tid) >= len(png)

    r = client.delete(upload, headers=owner)
    assert r.status_code == 200 and r.json()["logo_url"] is None
    assert client.get(second).status_code == 404
    actions = db.execute(
        text(
            "SELECT action FROM audit_events WHERE action LIKE 'branding.logo%' ORDER BY created_at"
        )
    ).scalars()
    assert sorted(actions) == ["branding.logo_removed", "branding.logo_set", "branding.logo_set"]


def test_a_branded_email_carries_the_name_color_and_logo_safely(
    client: TestClient, db: Session, world: World
) -> None:
    from school_api.core.config import get_settings
    from school_api.modules.branding import service as branding
    from school_api.modules.notifications import channels as ch
    from school_api.modules.notifications import service as notes
    from school_api.modules.notifications.models import Notification

    settings = get_settings().model_copy(
        update={
            "public_web_url": "https://school.example.com",
            "smtp_host": "127.0.0.1",
            "smtp_from": "School <no-reply@school.example.com>",
        }
    )
    tid = world.tenant_a.id
    school = main_school(db, world.tenant_a)
    # Nothing set yet: e-mails stay plain text, exactly as before.
    assert branding.for_message(db, settings, tid, school.id) is None

    owner = auth(login(client, world.owner_a.email))
    r = client.patch(
        f"{T.format(tid)}/branding",
        json={"display_name": "<b>Shining</b> & Co", "primary_color": "#1d4ed8"},
        headers=owner,
    )
    assert r.status_code == 200
    db.expire_all()
    brand = branding.for_message(db, settings, tid, school.id)
    assert brand is not None and brand.primary_color == "#1d4ed8"
    assert branding.for_message(db, settings, world.tenant_b.id, None) is None

    n = Notification(
        tenant_id=tid,
        user_id=world.student_a.id,
        school_id=school.id,
        category="attendance",
        title="Absent <today>",
        body="Line one\nLine <script>two</script>",
        link="/t/x",
    )
    brand = brand.model_copy(update={"logo_url": "/api/v1/branding/a/b/logo/0123456789abcdef"})
    mail = notes._email(settings, n, world.student_a, brand)
    assert mail.html is not None and "Line one" in mail.text
    page = mail.html
    assert "<script>" not in page and "&lt;script&gt;" in page
    # A school's e-mail shows the school's name in the organization's color.
    assert f"<strong>{school.name}</strong>" in page and "#1d4ed8" in page
    assert 'src="https://school.example.com/api/v1/branding/a/b/logo/0123456789abcdef"' in page

    org = branding.for_message(db, settings, tid, None)
    assert org is not None
    org_page = notes._email(settings, n, world.student_a, org).html or ""
    assert "<strong>&lt;b&gt;Shining&lt;/b&gt; &amp; Co</strong>" in org_page

    built = ch.SmtpSender(settings)._build(mail)
    assert built.get_content_type() == "multipart/alternative"
    parts = [p.get_content_type() for p in built.iter_parts()]
    assert parts == ["text/plain", "text/html"]
    # Without branding the message is the single plain-text part it always was.
    plain = ch.SmtpSender(settings)._build(notes._email(settings, n, world.student_a))
    assert plain.get_content_type() == "text/plain"
