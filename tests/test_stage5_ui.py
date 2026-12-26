"""Tests for Stage 5 UI routes, DB-driven dashboard stats, and attendance navigation."""

from app.extensions import db
from app.models import ClassRoom, Student, Subject


def _login(client):
    client.post(
        "/auth/login",
        data={"username": "admin", "password": "StrongPass123!"},
        follow_redirects=True,
    )


def test_attendance_workspace_requires_auth(client):
    """Attendance dashboard redirects unauthenticated users to login."""
    resp = client.get("/attendance/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]


def test_dashboard_empty_state_and_live_db_stats(client, admin_user):
    """Dashboard shows real DB counts and honest empty state when no sessions exist."""
    _login(client)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert b"No attendance sessions conducted yet" in resp.data

    cls = ClassRoom(class_code="CS-4A", class_name="CS 4A", department="CS")
    sub = Subject(subject_code="CS401", subject_name="Networks", department="CS")
    db.session.add_all([cls, sub])
    db.session.flush()
    db.session.add(Student(roll_number="2026CS99", full_name="Neha Joshi", class_id=cls.id))
    db.session.commit()

    resp2 = client.get("/dashboard")
    assert resp2.status_code == 200
    assert b"Registered Students" in resp2.data
    assert b"1 active" in resp2.data


def test_attendance_workspace_renders_honest_placeholder(client, admin_user):
    """Attendance dashboard renders cleanly with honest empty state when no sessions exist."""
    _login(client)
    resp = client.get("/attendance/")
    assert resp.status_code == 200
    assert b"Attendance Session Management" in resp.data
    assert b"No attendance sessions found" in resp.data
