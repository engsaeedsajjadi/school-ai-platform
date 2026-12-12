"""Phase 8: the notification engine, against real channels.

Email goes through SMTP to Mailpit, Web Push to a local receiver that decrypts the payload
with `http_ece`, SMS to a local server speaking Kavenegar's contract (see tests/channels.py).
The events come from the real modules: attendance, assignments, exams and live classes.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from school_api.db.session import get_sessionmaker
from school_api.modules.identity.models import User
from school_api.modules.jobs import service as jobs
from school_api.modules.notifications import events
from school_api.modules.notifications.models import Notification, NotificationDelivery
from school_api.modules.planning.service import school_today
from tests.channels import Channels, mails_to
from tests.channels import channels as _channels  # noqa: F401 - the fixture
from tests.conftest import World, auth, grant, login, make_user
from tests.test_assignments import Hw, _published, _send
from tests.test_assignments import hw as _hw  # noqa: F401 - the 6a fixture
from tests.test_guardian_consent import link, verify


@pytest.fixture
def hw(_hw: Hw) -> Hw:  # noqa: F811 - the 6a fixture, under its own name here
    return _hw


@pytest.fixture
def channels(_channels: Channels) -> Channels:  # noqa: F811
    return _channels


def run_jobs() -> int:
    return jobs.run_pending(get_sessionmaker())


def add_guardian(
    client: TestClient, db: Session, world: World, student_id: str, email: str
) -> tuple[User, dict[str, str]]:
    """A parent account linked to the student and verified by the school owner."""
    g = make_user(db, email)
    grant(db, g, world.tenant_a, "parent_guardian")
    db.commit()
    owner = login(client, "owner@a.example.com")
    student = db.get(User, uuid.UUID(student_id))
    assert student is not None
    rel = link(client, owner, world, g, student)
    assert verify(client, owner, world, rel) == 200
    return g, auth(login(client, email))


def set_phone(db: Session, user_id: str | uuid.UUID, phone: str) -> None:
    db.execute(update(User).where(User.id == uuid.UUID(str(user_id))).values(phone=phone))
    db.commit()


def mark(
    client: TestClient,
    hw: Hw,
    student_id: str,
    status: str,
    on: date | None = None,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> Any:
    on = on or school_today(hw.ac.school)
    return client.put(
        hw.s("/attendance"),
        json={
            "teacher_assignment_id": hw.ta,
            "on_date": on.isoformat(),
            "marks": [{"student_user_id": student_id, "status": status, **extra}],
        },
        headers=headers or hw.teacher,
    )


def inbox(client: TestClient, hw: Hw, headers: dict[str, str], **params: Any) -> list[Any]:
    r = client.get(hw.t("/notifications"), params=params, headers=headers)
    assert r.status_code == 200, r.text
    return list(r.json())


def deliveries(db: Session, user_id: uuid.UUID | str) -> dict[str, NotificationDelivery]:
    db.expire_all()
    rows = db.scalars(
        select(NotificationDelivery).where(NotificationDelivery.user_id == uuid.UUID(str(user_id)))
    ).all()
    return {d.channel: d for d in rows}


def subscribe(client: TestClient, hw: Hw, headers: dict[str, str], ch: Channels, name: str) -> Any:
    b = ch.browser(name)
    r = client.post(
        hw.t("/push/subscriptions"),
        json={"endpoint": b.endpoint, "keys": b.keys, "label": "Firefox on Linux"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    assert "endpoint" not in r.json()  # a capability URL is never shown back
    return b


# --- One event, every channel --------------------------------------------------------------


def test_an_absence_reaches_the_student_and_guardian_in_app_by_email_push_and_sms(
    client: TestClient, hw: Hw, world: World, db: Session, channels: Channels
) -> None:
    g, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    set_phone(db, hw.student_id, "+989121110000")
    set_phone(db, g.id, "+989122220000")
    cfg = client.get(hw.t("/push/config"), headers=gh).json()
    assert cfg == {
        "enabled": True,
        "vapid_public_key": channels.vapid_public,
        "native_enabled": False,
    }
    browser = subscribe(client, hw, gh, channels, "mother")

    r = mark(client, hw, hw.student_id, "absent")
    assert r.status_code == 200, r.text
    # In-app at once, for both, in Persian; another student hears nothing.
    mine = inbox(client, hw, hw.student)
    theirs = inbox(client, hw, gh)
    assert [n["category"] for n in mine] == ["attendance_absent"]
    assert [n["category"] for n in theirs] == ["attendance_absent"]
    assert "ریاضی" in mine[0]["body"]
    assert theirs[0]["title"] == "غیبت (student)"  # the parent is told which child
    assert inbox(client, hw, hw.student2) == []
    assert client.get(hw.t("/notifications/unread-count"), headers=gh).json() == {"count": 1}

    assert run_jobs() >= 5
    sent = deliveries(db, g.id)
    assert {c: d.status for c, d in sent.items()} == {
        "push": "sent",
        "email": "sent",
        "sms": "sent",
    }
    # The student has no browser subscribed: push is skipped, the rest go out.
    student_sends = deliveries(db, hw.student_id)
    assert student_sends["push"].status == "skipped"
    assert student_sends["push"].error_code == "no_subscription"
    assert student_sends["email"].status == "sent"

    # Email: real SMTP, with a one-click unsubscribe header and a link into the app.
    (mail,) = mails_to("mother@a.example.com")
    assert mail["Subject"] == theirs[0]["title"]
    assert f"http://school.localhost:3000/t/{hw.tid}#children" in mail["Text"]
    assert mail["Headers"]["List-Unsubscribe-Post"] == ["List-Unsubscribe=One-Click"]
    assert "/api/v1/notifications/unsubscribe?token=" in mail["Headers"]["List-Unsubscribe"][0]

    # Push: encrypted for that browser only (RFC 8291), signed with VAPID (RFC 8292).
    (got,) = channels.push.got
    assert got.path == "/push/mother"
    assert got.headers["content-encoding"] == "aes128gcm"
    assert got.headers["urgency"] == "high"  # an absence is urgent
    channels.check_vapid(got)
    payload = browser.decrypt(got.body)
    assert payload["title"] == theirs[0]["title"] and payload["link"] == f"/t/{hw.tid}#children"
    assert sent["push"].provider == "webpush"

    # SMS: the provider's contract, with the sender line and the message id kept.
    texts_sent = channels.sms_sent()
    assert sorted(s["receptor"] for s in texts_sent) == ["+989121110000", "+989122220000"]
    assert all(s["sender"] == "10004346" for s in texts_sent)
    assert sent["sms"].provider == "kavenegar" and sent["sms"].provider_message_id

    # The inbox shows how each channel went.
    states = {d["channel"]: d["status"] for d in inbox(client, hw, gh)[0]["deliveries"]}
    assert states == {"push": "sent", "email": "sent", "sms": "sent"}
    # The API key is only in the URL path: never stored with the delivery.
    leaked = db.execute(
        text("SELECT count(*) FROM notification_deliveries WHERE provider_message_id LIKE :k"),
        {"k": f"%{channels.sms_key}%"},
    ).scalar()
    assert leaked == 0


def test_without_channels_only_the_inbox_is_written(
    client: TestClient, hw: Hw, db: Session
) -> None:
    assert client.get(hw.t("/push/config"), headers=hw.student).json() == {
        "enabled": False,
        "vapid_public_key": None,
        "native_enabled": False,
    }
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    assert [n["category"] for n in inbox(client, hw, hw.student)] == ["attendance_absent"]
    assert deliveries(db, hw.student_id) == {}
    rows = client.get(hw.t("/notification-preferences"), headers=hw.student).json()
    email = next(r for r in rows if (r["category"], r["channel"]) == ("grade_recorded", "email"))
    assert email == {
        "category": "grade_recorded",
        "channel": "email",
        "enabled": True,
        "default": True,
        "available": False,
    }


# --- Dedup, retry and failure ----------------------------------------------------------------


def test_the_same_fact_is_told_once_and_a_correction_is_told_again(
    client: TestClient, hw: Hw, db: Session
) -> None:
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    assert mark(client, hw, hw.student_id, "absent").status_code == 200  # saved again
    assert len(inbox(client, hw, hw.student)) == 1
    assert mark(client, hw, hw.student_id, "late", late_minutes=10).status_code == 200
    assert [n["category"] for n in inbox(client, hw, hw.student)] == [
        "attendance_late",
        "attendance_absent",
    ]
    assert mark(client, hw, hw.student_id, "present").status_code == 200  # nothing to tell
    assert len(inbox(client, hw, hw.student)) == 2
    # The database itself refuses a second row with one dedup key.
    n = db.scalars(select(Notification).where(Notification.category == "attendance_late")).one()
    with pytest.raises(Exception, match="uq_notifications_dedup"):
        db.execute(
            text(
                "INSERT INTO notifications (id, tenant_id, user_id, category, title, body, data,"
                " dedup_key) VALUES (gen_random_uuid(), :t, :u, 'attendance_late', 'x', 'y',"
                " '{}', :k)"
            ),
            {"t": n.tenant_id, "u": n.user_id, "k": n.dedup_key},
        )
    db.rollback()


def test_a_failing_provider_is_retried_with_backoff_then_listed_for_staff(
    client: TestClient, hw: Hw, db: Session, channels: Channels
) -> None:
    set_phone(db, hw.student_id, "+989121110000")
    # Kavenegar answers 502 three times (the attempt limit here), then works.
    channels.sms.replies = [502, 502, 502]
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    sms = deliveries(db, hw.student_id)["sms"]
    assert (sms.status, sms.attempts, sms.error_code) == ("queued", 1, "sms_502")
    pending = (
        db.execute(
            text(
                "SELECT run_after FROM background_jobs WHERE kind = 'notifications.deliver'"
                " AND status = 'queued'"
            )
        )
        .scalars()
        .all()
    )
    assert len(pending) == 1 and pending[0] > datetime.now(UTC) + timedelta(seconds=20)
    for _ in range(2):  # skip the wait: the backoff is checked above
        db.execute(text("UPDATE background_jobs SET run_after = now() WHERE status = 'queued'"))
        db.commit()
        run_jobs()
    sms = deliveries(db, hw.student_id)["sms"]
    assert (sms.status, sms.attempts) == ("failed", 3)
    assert len(channels.sms.got) == 3

    # Staff who manage notifications see it and can send it again; a teacher cannot.
    assert (
        client.get(hw.t("/notification-deliveries/failed"), headers=hw.teacher).status_code == 403
    )
    failed = client.get(hw.t("/notification-deliveries/failed"), headers=hw.owner).json()
    assert [(f["channel"], f["error_code"], f["attempts"]) for f in failed] == [
        ("sms", "sms_502", 3)
    ]
    r = client.post(hw.t(f"/notification-deliveries/{failed[0]['id']}/retry"), headers=hw.owner)
    assert r.status_code == 200 and r.json()["status"] == "queued"
    again = client.post(hw.t(f"/notification-deliveries/{failed[0]['id']}/retry"), headers=hw.owner)
    assert again.status_code == 409
    run_jobs()
    assert deliveries(db, hw.student_id)["sms"].status == "sent"
    assert client.get(hw.t("/notification-deliveries/failed"), headers=hw.owner).json() == []
    actions = db.scalars(
        text("SELECT action FROM audit_events WHERE action = 'notification.delivery_retried'")
    ).all()
    assert len(actions) == 1


def test_a_permanent_refusal_is_not_retried_and_a_gone_browser_is_dropped(
    client: TestClient, hw: Hw, db: Session, channels: Channels
) -> None:
    set_phone(db, hw.student_id, "+989121110000")
    subscribe(client, hw, hw.student, channels, "old-laptop")
    channels.sms.replies = [411]  # Kavenegar: invalid receptor
    channels.push.replies = [410]  # the push service: this subscription has expired
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    sends = deliveries(db, hw.student_id)
    assert (sends["sms"].status, sends["sms"].error_code, sends["sms"].attempts) == (
        "failed",
        "sms_411",
        1,
    )
    assert sends["push"].status == "skipped" and sends["push"].error_code == "no_subscription"
    assert client.get(hw.t("/push/subscriptions"), headers=hw.student).json() == []
    assert run_jobs() == 0  # nothing left to try


def test_rate_limits_keep_extra_texts_in_the_inbox(
    client: TestClient,
    hw: Hw,
    db: Session,
    channels: Channels,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from school_api.core.config import get_settings

    monkeypatch.setenv("SCHOOL_NOTIFY_SMS_MAX_PER_USER_PER_DAY", "1")
    get_settings.cache_clear()
    set_phone(db, hw.student_id, "+989121110000")
    today = school_today(hw.ac.school)
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    yesterday = today - timedelta(days=1)
    assert mark(client, hw, hw.student_id, "absent", on=yesterday).status_code == 200
    run_jobs()
    rows = db.scalars(
        select(NotificationDelivery)
        .where(NotificationDelivery.channel == "sms")
        .order_by(NotificationDelivery.created_at)
    ).all()
    assert [(d.status, d.error_code) for d in rows] == [("sent", None), ("skipped", "rate_limited")]
    assert len(channels.sms.got) == 1
    assert len(inbox(client, hw, hw.student)) == 2


# --- Preferences and unsubscribe -------------------------------------------------------------


def test_preferences_turn_channels_off_and_hide_from_the_inbox(
    client: TestClient, hw: Hw, db: Session, channels: Channels
) -> None:
    subscribe(client, hw, hw.student, channels, "phone")
    r = client.put(
        hw.t("/notification-preferences"),
        json={
            "items": [
                {"category": "attendance_absent", "channel": "email", "enabled": False},
                {"category": "attendance_absent", "channel": "push", "enabled": False},
                {"category": "attendance_late", "channel": "in_app", "enabled": False},
            ]
        },
        headers=hw.student,
    )
    assert r.status_code == 200, r.text
    rows = {(p["category"], p["channel"]): p for p in r.json()}
    assert rows[("attendance_absent", "email")]["enabled"] is False
    assert rows[("attendance_absent", "email")]["available"] is True
    bad = client.put(
        hw.t("/notification-preferences"),
        json={"items": [{"category": "nope", "channel": "email", "enabled": False}]},
        headers=hw.student,
    )
    assert bad.status_code == 422

    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    assert set(deliveries(db, hw.student_id)) == set()  # neither email nor push was queued
    assert channels.push.got == []
    # In-app off: the row is kept (other channels may go) but shown as read.
    assert mark(client, hw, hw.student_id, "late", late_minutes=5).status_code == 200
    assert client.get(hw.t("/notifications/unread-count"), headers=hw.student).json() == {
        "count": 1
    }
    assert [n["category"] for n in inbox(client, hw, hw.student, unread=True)] == [
        "attendance_absent"
    ]
    # Marking read only touches the caller's own rows.
    ids = [n["id"] for n in inbox(client, hw, hw.student)]
    r = client.post(hw.t("/notifications/read"), json={"ids": ids}, headers=hw.student2)
    assert r.json() == {"updated": 0}
    r = client.post(hw.t("/notifications/read"), json={"ids": ids}, headers=hw.student)
    assert r.json() == {"updated": 1}
    assert client.get(hw.t("/notifications/unread-count"), headers=hw.student).json() == {
        "count": 0
    }


def test_the_unsubscribe_link_needs_a_post_and_a_valid_signature(
    client: TestClient, hw: Hw, db: Session, channels: Channels, world: World
) -> None:
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    run_jobs()
    (mail,) = mails_to("student@a.example.com")
    link_line = next(ln for ln in mail["Text"].splitlines() if "/unsubscribe?token=" in ln)
    path = link_line.removeprefix("http://school.localhost:3000")
    page = client.get(path)
    assert page.status_code == 200 and "<form" in page.text
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["referrer-policy"] == "no-referrer"
    # A mail scanner opening the link changed nothing.
    prefs = client.get(hw.t("/notification-preferences"), headers=hw.student).json()
    row = next(p for p in prefs if (p["category"], p["channel"]) == ("attendance_absent", "email"))
    assert row["enabled"] is True
    token = path.split("token=", 1)[1]
    forged = token[:-4] + ("0000" if not token.endswith("0000") else "1111")
    assert client.post(f"/api/v1/notifications/unsubscribe?token={forged}").status_code == 400
    other = token.replace(str(world.student_a.id), str(world.teacher_a.id))
    assert client.post(f"/api/v1/notifications/unsubscribe?token={other}").status_code == 400
    done = client.post(path + "&lang=en")
    assert done.status_code == 200 and "Done." in done.text
    prefs = client.get(hw.t("/notification-preferences"), headers=hw.student).json()
    row = next(p for p in prefs if (p["category"], p["channel"]) == ("attendance_absent", "email"))
    assert row["enabled"] is False
    audit = db.scalars(
        text("SELECT action FROM audit_events WHERE action = 'notification.unsubscribed'")
    ).all()
    assert len(audit) == 1
    # Only that kind of email stops.
    others = next(p for p in prefs if (p["category"], p["channel"]) == ("grade_recorded", "email"))
    assert others["enabled"] is True


def test_push_endpoints_are_limited_to_push_services(
    client: TestClient, hw: Hw, channels: Channels
) -> None:
    good = channels.browser("x")
    for endpoint in (
        "https://attacker.example/collect",
        "http://169.254.169.254/latest/meta-data",
        "https://fcm.googleapis.com:8443/fcm/send/abc",
        "https://user:pw@fcm.googleapis.com/fcm/send/abc",
    ):
        r = client.post(
            hw.t("/push/subscriptions"),
            json={"endpoint": endpoint, "keys": good.keys},
            headers=hw.student,
        )
        assert r.status_code == 422, endpoint
    r = client.post(
        hw.t("/push/subscriptions"),
        json={"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": good.keys},
        headers=hw.student,
    )
    assert r.status_code == 201
    bad_keys = {"p256dh": "A" * 87, "auth": good.keys["auth"]}
    r = client.post(
        hw.t("/push/subscriptions"),
        json={"endpoint": "https://fcm.googleapis.com/fcm/send/def", "keys": bad_keys},
        headers=hw.student,
    )
    assert r.status_code == 422
    # The same browser signing in as someone else moves the subscription to them.
    r = client.post(
        hw.t("/push/subscriptions"),
        json={"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": good.keys},
        headers=hw.student2,
    )
    assert r.status_code == 201
    assert client.get(hw.t("/push/subscriptions"), headers=hw.student).json() == []
    sid = client.get(hw.t("/push/subscriptions"), headers=hw.student2).json()[0]["id"]
    assert client.delete(hw.t(f"/push/subscriptions/{sid}"), headers=hw.student).status_code == 404
    assert client.delete(hw.t(f"/push/subscriptions/{sid}"), headers=hw.student2).status_code == 204


# --- Templates ---------------------------------------------------------------------------------


def test_tenant_admins_reword_texts_with_known_placeholders_only(
    client: TestClient, hw: Hw, db: Session
) -> None:
    url = hw.t("/notification-templates/attendance_absent/fa")
    assert client.get(hw.t("/notification-templates"), headers=hw.teacher).status_code == 403
    rows = client.get(hw.t("/notification-templates"), headers=hw.owner).json()
    row = next(r for r in rows if (r["category"], r["locale"]) == ("attendance_absent", "fa"))
    assert row["custom"] is False and "subject" in row["placeholders"]
    r = client.put(url, json={"title": "غیبت $about", "body": "$password"}, headers=hw.owner)
    assert r.status_code == 422
    r = client.put(
        url,
        json={"title": "غیبت در $subject", "body": "امروز ($date) در کلاس نبود. $about"},
        headers=hw.owner,
    )
    assert r.status_code == 200 and r.json()["custom"] is True
    assert client.put(url, json={"title": "x", "body": "y"}, headers=hw.teacher).status_code == 403
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    (n,) = inbox(client, hw, hw.student)
    assert n["title"] == "غیبت در ریاضی" and n["body"].startswith("امروز (")
    assert client.delete(url, headers=hw.owner).status_code == 204
    actions = db.scalars(
        text("SELECT action FROM audit_events WHERE action LIKE 'notification.template%'")
    ).all()
    assert sorted(actions) == ["notification.template_reset", "notification.template_saved"]


# --- Broadcasts --------------------------------------------------------------------------------


def _broadcast(client: TestClient, hw: Hw, headers: dict[str, str], **body: Any) -> Any:
    return client.post(
        hw.s("/broadcasts"),
        json={"title": "اردوی علمی", "body": "فردا ساعت ۸ حرکت می‌کنیم.", **body},
        headers=headers,
    )


def test_teachers_message_their_own_class_and_managers_the_school(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    _, gh = add_guardian(client, db, world, hw.student_id, "father@a.example.com")
    # A teacher: only a class they teach.
    assert _broadcast(client, hw, hw.teacher, audience="school").status_code == 403
    other_ta = db.scalar(
        text("SELECT id FROM teacher_assignments WHERE classroom_id = :c"), {"c": hw.ac.class_b}
    )
    r = _broadcast(client, hw, hw.teacher, audience="teacher_assignment", target_id=str(other_ta))
    assert r.status_code == 404
    r = _broadcast(
        client,
        hw,
        hw.teacher,
        audience="teacher_assignment",
        target_id=hw.ta,
        to_guardians=True,
        to_teachers=True,
    )
    assert r.status_code == 403  # writing to staff is for managers
    r = _broadcast(
        client, hw, hw.teacher, audience="teacher_assignment", target_id=hw.ta, to_guardians=True
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "scheduled"
    run_jobs()
    sent = client.get(hw.s("/broadcasts"), headers=hw.teacher).json()[0]
    assert (sent["status"], sent["recipient_count"]) == ("sent", 3)  # two students and a parent
    for h in (hw.student, hw.student2, gh):
        assert [n["category"] for n in inbox(client, hw, h)] == ["message"]
    assert inbox(client, hw, hw.outsider) == []  # class 7/2
    run_jobs()  # the job running twice tells nobody twice
    assert len(inbox(client, hw, hw.student)) == 1

    # A manager can write to the whole school, later; cancelling stops it.
    later = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    r = _broadcast(client, hw, hw.owner, audience="school", scheduled_at=later)
    assert r.status_code == 201
    run_jobs()
    assert len(inbox(client, hw, hw.outsider)) == 0
    bid = r.json()["id"]
    assert client.post(hw.s(f"/broadcasts/{bid}/cancel"), headers=hw.teacher).status_code == 404
    c = client.post(hw.s(f"/broadcasts/{bid}/cancel"), headers=hw.owner)
    assert c.status_code == 200 and c.json()["status"] == "cancelled"
    db.execute(text("UPDATE background_jobs SET run_after = now() WHERE status = 'queued'"))
    db.commit()
    run_jobs()
    assert inbox(client, hw, hw.outsider) == []
    too_far = (datetime.now(UTC) + timedelta(days=61)).isoformat()
    assert (
        _broadcast(client, hw, hw.owner, audience="school", scheduled_at=too_far).status_code == 422
    )
    # A student cannot send at all.
    r = _broadcast(client, hw, hw.student, audience="teacher_assignment", target_id=hw.ta)
    assert r.status_code in (403, 404)


def test_a_school_message_reaches_people_registered_there_but_not_yet_in_a_class(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    newcomer = make_user(db, "newcomer@a.example.com")
    grant(db, newcomer, world.tenant_a, "student")
    new_teacher = make_user(db, "new-teacher@a.example.com")
    grant(db, new_teacher, world.tenant_a, "teacher")
    db.commit()
    r = _broadcast(client, hw, hw.owner, audience="school", to_teachers=True)
    assert r.status_code == 201, r.text
    run_jobs()
    for email in ("newcomer@a.example.com", "new-teacher@a.example.com"):
        h = auth(login(client, email))
        assert [n["category"] for n in inbox(client, hw, h)] == ["message"]
    # A class message still goes only to that class.
    r = _broadcast(client, hw, hw.owner, audience="teacher_assignment", target_id=hw.ta)
    assert r.status_code == 201
    run_jobs()
    assert len(inbox(client, hw, auth(login(client, "newcomer@a.example.com")))) == 1


def test_broadcasts_are_rate_limited(
    client: TestClient, hw: Hw, monkeypatch: pytest.MonkeyPatch
) -> None:
    from school_api.core.config import get_settings

    monkeypatch.setenv("SCHOOL_NOTIFY_BROADCASTS_MAX_PER_HOUR", "2")
    get_settings.cache_clear()
    try:
        codes = [
            _broadcast(
                client, hw, hw.teacher, audience="teacher_assignment", target_id=hw.ta
            ).status_code
            for _ in range(3)
        ]
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert codes == [201, 201, 429]


# --- Events from the other modules -------------------------------------------------------------


def test_work_and_grades_are_told_when_learners_can_see_them(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    _, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    a = _published(client, hw)
    for h in (hw.student, hw.student2, gh):
        assert [n["category"] for n in inbox(client, hw, h)] == ["assignment_new"]
    assert inbox(client, hw, hw.outsider) == []
    sub = _send(client, hw, a["id"], hw.student).json()["submission"]
    url = hw.s(f"/assignments/{a['id']}/submissions/{sub['id']}/grade")
    r = client.post(url, json={"score": 18, "feedback": "خوب"}, headers=hw.teacher)
    assert r.status_code == 200, r.text
    got = inbox(client, hw, hw.student)
    assert [n["category"] for n in got] == ["grade_recorded", "assignment_new"]
    assert "۱۸" in got[0]["body"] and "۲۰" in got[0]["body"]
    assert inbox(client, hw, gh)[0]["category"] == "grade_recorded"
    assert [n["category"] for n in inbox(client, hw, hw.student2)] == ["assignment_new"]


def test_the_sweep_reminds_who_has_not_handed_in_once(
    client: TestClient, hw: Hw, db: Session
) -> None:
    a = _published(client, hw, due_at=(datetime.now(UTC) + timedelta(hours=3)).isoformat())
    assert _send(client, hw, a["id"], hw.student).status_code in (200, 201)
    assert events.sweep(get_sessionmaker()) == 1
    assert events.sweep(get_sessionmaker()) == 0  # a second pass tells nobody again
    assert "assignment_due_soon" not in [n["category"] for n in inbox(client, hw, hw.student)]
    assert inbox(client, hw, hw.student2)[0]["category"] == "assignment_due_soon"


def test_the_sweep_sends_alerts_and_the_weekly_report_to_guardians(
    client: TestClient, hw: Hw, db: Session, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from zoneinfo import ZoneInfo

    from school_api.core.config import get_settings

    _, gh = add_guardian(client, db, world, hw.student_id, "mother@a.example.com")
    today = school_today(hw.ac.school)
    for days in (0, 1, 2):
        r = mark(client, hw, hw.student_id, "absent", on=today - timedelta(days=days))
        assert r.status_code == 200
    local = datetime.now(ZoneInfo(hw.ac.school.timezone))
    monkeypatch.setenv("SCHOOL_NOTIFY_WEEKLY_REPORT_WEEKDAY", str((local.weekday() + 2) % 7))
    monkeypatch.setenv("SCHOOL_NOTIFY_WEEKLY_REPORT_HOUR", "0")
    get_settings.cache_clear()
    try:
        first = events.sweep(get_sessionmaker())
        again = events.sweep(get_sessionmaker())
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert first is not None and first >= 3  # alert to student and parent, report to parent
    assert again == 0
    cats = [n["category"] for n in inbox(client, hw, gh)]
    assert cats.count("academic_alert") == 1 and cats.count("weekly_report") == 1
    report = next(n for n in inbox(client, hw, gh) if n["category"] == "weekly_report")
    assert report["body"].startswith("این هفته:") and "غیبت" in report["body"]
    assert "weekly_report" not in [n["category"] for n in inbox(client, hw, hw.student)]
    alert = next(n for n in inbox(client, hw, hw.student) if n["category"] == "academic_alert")
    assert "۳" in alert["body"]


def test_a_second_worker_skips_the_sweep_while_one_runs(client: TestClient, hw: Hw) -> None:
    from school_api.db.session import get_engine

    with get_engine().connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": events._SWEEP_LOCK_KEY})
        try:
            assert events.sweep(get_sessionmaker()) is None
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": events._SWEEP_LOCK_KEY})
    assert events.sweep(get_sessionmaker()) == 0


# --- Isolation ---------------------------------------------------------------------------------


def test_notifications_stay_inside_their_tenant(
    client: TestClient, hw: Hw, db: Session, world: World
) -> None:
    assert mark(client, hw, hw.student_id, "absent").status_code == 200
    owner_b = auth(login(client, "owner@b.example.com"))
    tb = world.tenant_b.id
    assert client.get(f"/api/v1/tenants/{tb}/notifications", headers=owner_b).json() == []
    # Signed in to A's data with B's membership: refused outright.
    assert client.get(hw.t("/notifications"), headers=owner_b).status_code in (403, 404)
    # Row-level security: the app role with tenant B set sees none of A's rows.
    from school_api.db.context import set_tenant

    with get_sessionmaker()() as s:
        set_tenant(s, tb)
        for table in ("notifications", "notification_deliveries", "attendance_records"):
            assert s.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table  # noqa: S608
        set_tenant(s, hw.tid)
        assert s.execute(text("SELECT count(*) FROM notifications")).scalar() == 1
