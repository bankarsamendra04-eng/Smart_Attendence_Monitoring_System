"""Pytest suite for Stage 11: Security headers, cross-admin 403, timezone IST, and Git hygiene."""

from datetime import datetime, timezone
from pathlib import Path

from app.extensions import db
from app.models import Admin, ClassRoom, ClassSubject, Subject
from app.services.attendance_service import AttendanceService
from app.services.report_service import format_local_dt


def _login(client, username="admin", password="StrongPass123!"):
    client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def test_security_headers_and_cookie_config(client, app):
    """Verify security headers on responses and secure session cookie defaults."""
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 3600

    resp = client.get("/auth/login")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_cross_admin_session_access_and_export_blocked(client, app, admin_user):
    """Admin 2 cannot view or export Admin 1's attendance session (403 Forbidden)."""
    admin2 = Admin(username="admin2", full_name="Second Admin", email="a2@example.com")
    admin2.set_password("SecondPass123!")
    cls = ClassRoom(class_code="IT-11A", class_name="IT 11A", department="IT")
    sub = Subject(subject_code="IT111", subject_name="Security", department="IT")
    db.session.add_all([admin2, cls, sub])
    db.session.flush()
    db.session.add(ClassSubject(class_id=cls.id, subject_id=sub.id))
    db.session.commit()

    sess, _ = AttendanceService.create_session(cls.id, sub.id, admin_user.id)

    _login(client, username="admin2", password="SecondPass123!")
    r_view = client.get(f"/attendance/sessions/{sess.id}")
    assert r_view.status_code == 403

    r_export = client.get(f"/reports/export/session/{sess.id}")
    assert r_export.status_code == 403


def test_asia_kolkata_timezone_conversion(app):
    """Verify APP_TIMEZONE=Asia/Kolkata converts UTC to IST (+05:30) accurately."""
    utc_dt = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)
    app.config["APP_TIMEZONE"] = "UTC"
    assert format_local_dt(utc_dt) == "2026-12-26 10:00"

    app.config["APP_TIMEZONE"] = "Asia/Kolkata"
    assert format_local_dt(utc_dt) == "2026-12-26 15:30"


def test_gitignore_excludes_sensitive_artifacts():
    """Verify .gitignore excludes secrets, DBs, backups, incoming/raw photos, and debug images."""
    gi = Path(".gitignore").read_text(encoding="utf-8")
    for pattern in (
        ".env",
        "instance/",
        "*.db",
        "*.stage*_backup",
        "*.xlsx",
        "dataset/incoming/*",
        "dataset/raw/*",
        "docs/screenshots/stage6/debug/",
    ):
        assert pattern in gi
