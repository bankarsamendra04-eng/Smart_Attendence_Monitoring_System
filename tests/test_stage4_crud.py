"""Pytest suite for Stage 4: Student, Class, and Subject CRUD & integrity."""

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import AttendanceRecord, ClassRoom, ClassSession, ClassSubject, Student, Subject


def _login(client):
    client.post(
        "/auth/login",
        data={"username": "admin", "password": "StrongPass123!"},
        follow_redirects=True,
    )


def test_management_routes_require_auth(client):
    """Unauthenticated users are redirected from management endpoints."""
    for path in ("/students/", "/students/add", "/classes/", "/classes/add", "/subjects/", "/subjects/add"):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]


def test_csrf_enforced_when_enabled():
    """Verify POST without CSRF token is rejected with 400 when CSRF is active."""
    csrf_app = create_app("development")
    csrf_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    csrf_app.config["TESTING"] = True
    csrf_app.config["WTF_CSRF_ENABLED"] = True
    with csrf_app.app_context():
        db.create_all()
        client = csrf_app.test_client()
        resp = client.post("/auth/login", data={"username": "x", "password": "y"})
        assert resp.status_code == 400


def test_class_crud_validation_and_safe_delete(client, admin_user):
    """Test creating, editing, deactivating, duplicate-checking, and deleting classes."""
    _login(client)

    resp = client.post(
        "/classes/add",
        data={
            "class_code": "CS-3A",
            "class_name": "Computer Science 3A",
            "department": "Computer Science",
            "semester": "6",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"CS-3A" in resp.data

    # Duplicate class code rejected
    dup = client.post(
        "/classes/add",
        data={
            "class_code": "cs-3a",
            "class_name": "Another Name",
            "department": "CS",
        },
    )
    assert dup.status_code == 400
    assert b"already exists" in dup.data

    cls = ClassRoom.query.filter_by(class_code="CS-3A").first()
    assert cls is not None

    # Edit class
    edit = client.post(
        f"/classes/{cls.id}/edit",
        data={
            "class_code": "CS-3A",
            "class_name": "Computer Science 3A Updated",
            "department": "CS",
            "semester": "6",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert b"Computer Science 3A Updated" in edit.data

    # Deactivate & reactivate
    client.post(f"/classes/{cls.id}/toggle-status", follow_redirects=True)
    assert db.session.get(ClassRoom, cls.id).is_active is False
    client.post(f"/classes/{cls.id}/toggle-status", follow_redirects=True)
    assert db.session.get(ClassRoom, cls.id).is_active is True

    # Safe delete succeeds when empty
    del_resp = client.post(f"/classes/{cls.id}/delete", follow_redirects=True)
    assert b"deleted successfully" in del_resp.data
    assert ClassRoom.query.count() == 0


def test_subject_crud_and_class_assignment(client, admin_user):
    """Test subject CRUD, class assignment, duplicate prevention, and unsafe delete block."""
    _login(client)
    cls = ClassRoom(class_code="IT-2A", class_name="Info Tech 2A", department="IT")
    db.session.add(cls)
    db.session.commit()

    resp = client.post(
        "/subjects/add",
        data={
            "subject_code": "IT201",
            "subject_name": "Data Structures",
            "department": "IT",
            "class_ids": [str(cls.id)],
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"IT201" in resp.data

    sub = Subject.query.filter_by(subject_code="IT201").first()
    assert sub is not None
    assert ClassSubject.query.filter_by(class_id=cls.id, subject_id=sub.id).count() == 1

    # Duplicate assignment via assign-class route is rejected
    dup_assign = client.post(
        f"/subjects/{sub.id}/assign-class",
        data={"class_id": str(cls.id)},
        follow_redirects=True,
    )
    assert b"already assigned" in dup_assign.data
    assert ClassSubject.query.count() == 1

    # DB-level UNIQUE(class_id, subject_id) check
    db.session.add(ClassSubject(class_id=cls.id, subject_id=sub.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()

    # Unsafe delete blocked while assigned to class
    blocked_del = client.post(f"/subjects/{sub.id}/delete", follow_redirects=True)
    assert b"Cannot delete subject" in blocked_del.data
    assert Subject.query.count() == 1

    # Unsafe class delete blocked while subject link exists
    blocked_cls_del = client.post(f"/classes/{cls.id}/delete", follow_redirects=True)
    assert b"Cannot delete class" in blocked_cls_del.data


def test_student_crud_search_filter_and_safe_delete(client, admin_user):
    """Test student CRUD, duplicate roll check, optional email, search, filter, and delete rules."""
    _login(client)
    cls1 = ClassRoom(class_code="CS-1", class_name="CS One", department="CS")
    cls2 = ClassRoom(class_code="CS-2", class_name="CS Two", department="CS")
    sub = Subject(subject_code="CS101", subject_name="Intro CS", department="CS")
    db.session.add_all([cls1, cls2, sub])
    db.session.commit()

    # Create two students with blank emails (must store NULL, not duplicate '')
    r1 = client.post(
        "/students/add",
        data={
            "roll_number": "2026CS01",
            "full_name": "Aarav Sharma",
            "class_id": str(cls1.id),
            "email": "",
            "phone": "9876543210",
            "enrollment_date": "2026-12-26",
        },
        follow_redirects=True,
    )
    assert r1.status_code == 200
    assert b"Aarav Sharma" in r1.data

    r2 = client.post(
        "/students/add",
        data={
            "roll_number": "2026CS02",
            "full_name": "Priya Verma",
            "class_id": str(cls2.id),
            "email": "",
        },
        follow_redirects=True,
    )
    assert r2.status_code == 200

    # Duplicate roll_number rejected
    dup = client.post(
        "/students/add",
        data={
            "roll_number": "2026cs01",
            "full_name": "Duplicate Student",
            "class_id": str(cls1.id),
        },
    )
    assert dup.status_code == 400
    assert b"already exists" in dup.data

    # Invalid email rejected
    bad_email = client.post(
        "/students/add",
        data={
            "roll_number": "2026CS03",
            "full_name": "Bad Email",
            "class_id": str(cls1.id),
            "email": "not-an-email",
        },
    )
    assert bad_email.status_code == 400

    # Search and filter
    search_resp = client.get("/students/?q=Aarav")
    assert b"Aarav Sharma" in search_resp.data
    assert b"Priya Verma" not in search_resp.data

    filter_resp = client.get(f"/students/?class_id={cls2.id}")
    assert b"Priya Verma" in filter_resp.data
    assert b"Aarav Sharma" not in filter_resp.data

    # Edit student
    s1 = Student.query.filter_by(roll_number="2026CS01").first()
    edit_resp = client.post(
        f"/students/{s1.id}/edit",
        data={
            "roll_number": "2026CS01",
            "full_name": "Aarav K. Sharma",
            "class_id": str(cls1.id),
            "email": "aarav@example.com",
            "is_active": "on",
        },
        follow_redirects=True,
    )
    assert b"Aarav K. Sharma" in edit_resp.data

    # Deactivate & filter inactive
    client.post(f"/students/{s1.id}/toggle-status", follow_redirects=True)
    inact = client.get("/students/?status=inactive")
    assert b"Aarav K. Sharma" in inact.data

    # Block delete when attendance record exists
    sess = ClassSession(
        class_id=cls1.id, subject_id=sub.id, admin_id=admin_user.id, session_date=date.today()
    )
    db.session.add(sess)
    db.session.flush()
    db.session.add(
        AttendanceRecord(session_id=sess.id, student_id=s1.id, status="Present", marked_by="MANUAL")
    )
    db.session.commit()

    blocked = client.post(f"/students/{s1.id}/delete", follow_redirects=True)
    assert b"Cannot delete" in blocked.data
    assert db.session.get(Student, s1.id) is not None

    # Safe delete succeeds for student without attendance/embeddings
    s2 = Student.query.filter_by(roll_number="2026CS02").first()
    ok_del = client.post(f"/students/{s2.id}/delete", follow_redirects=True)
    assert b"deleted successfully" in ok_del.data
    assert db.session.get(Student, s2.id) is None
