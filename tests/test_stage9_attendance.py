"""Pytest suite for Stage 9: Attendance sessions, auto-marking, late rule, dedup, corrections, and finalization."""

from datetime import datetime, timedelta, timezone
import io
from unittest.mock import patch

import numpy as np
from PIL import Image
import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Admin,
    AttendanceAuditLog,
    AttendanceRecord,
    ClassRoom,
    ClassSession,
    ClassSubject,
    FaceEmbedding,
    Student,
    Subject,
)
from app.services.attendance_service import AttendanceService
from app.vision.detector import DetectedFace


def _login(client, username="admin", password="StrongPass123!"):
    client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def _setup_academic_data(admin_id: int):
    c1 = ClassRoom(class_code="IT-9A", class_name="IT 9A", department="IT")
    c2 = ClassRoom(class_code="IT-9B", class_name="IT 9B", department="IT")
    sub1 = Subject(subject_code="IT901", subject_name="AI Systems", department="IT")
    sub2 = Subject(subject_code="IT902", subject_name="Unassigned Sub", department="IT")
    db.session.add_all([c1, c2, sub1, sub2])
    db.session.flush()
    db.session.add(ClassSubject(class_id=c1.id, subject_id=sub1.id))

    s_present = Student(roll_number="2026S1", full_name="Alice Present", class_id=c1.id, consent_given=True)
    s_late = Student(roll_number="2026S2", full_name="Bob Late", class_id=c1.id, consent_given=True)
    s_absent = Student(roll_number="2026S3", full_name="Charlie Absent", class_id=c1.id, consent_given=True)
    s_noconsent = Student(roll_number="2026S4", full_name="Diana NoConsent", class_id=c1.id, consent_given=False)
    s_inactive = Student(roll_number="2026S5", full_name="Eve Inactive", class_id=c1.id, is_active=False, consent_given=True)
    s_other_cls = Student(roll_number="2026S6", full_name="Frank OtherClass", class_id=c2.id, consent_given=True)
    db.session.add_all([s_present, s_late, s_absent, s_noconsent, s_inactive, s_other_cls])
    db.session.flush()

    vec = np.zeros(128, dtype=np.float32)
    vec[0] = 1.0
    db.session.add(FaceEmbedding(student_id=s_present.id, embedding_vector=vec.tobytes(), image_hash="s1"))
    db.session.commit()
    return c1, c2, sub1, sub2, s_present, s_late, s_absent, s_noconsent, s_inactive, s_other_cls, vec


def test_session_creation_validation_and_lifecycle(app, admin_user):
    """Test session creation, unassigned subject rejection, start, finalize, and double-finalize."""
    c1, _, sub1, sub2, *_ = _setup_academic_data(admin_user.id)

    # Unassigned subject rejected
    _, err_unassigned = AttendanceService.create_session(c1.id, sub2.id, admin_user.id)
    assert "not assigned" in err_unassigned

    # Invalid class/subject rejected
    _, err_bad = AttendanceService.create_session(9999, sub1.id, admin_user.id)
    assert err_bad is not None

    # Create valid session (CREATED)
    sess, err = AttendanceService.create_session(c1.id, sub1.id, admin_user.id, late_threshold_minutes=15)
    assert err is None and sess.status == "CREATED"

    # Duplicate open session prevented
    _, err_dup = AttendanceService.create_session(c1.id, sub1.id, admin_user.id)
    assert "already exists" in err_dup

    # Cannot finalize before ACTIVE
    _, err_fin_early = AttendanceService.finalize_session(sess.id, admin_user.id)
    assert "ACTIVE" in err_fin_early

    # Start session (CREATED -> ACTIVE)
    t0 = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)
    sess, err_start = AttendanceService.start_session(sess.id, admin_user.id, now=t0)
    assert err_start is None and sess.status == "ACTIVE"

    # Cannot start twice
    _, err_start2 = AttendanceService.start_session(sess.id, admin_user.id)
    assert "Cannot start" in err_start2

    # Finalize (ACTIVE -> FINALIZED)
    res_fin, err_fin = AttendanceService.finalize_session(sess.id, admin_user.id, now=t0 + timedelta(minutes=30))
    assert err_fin is None and sess.status == "FINALIZED"

    # Cannot finalize twice
    _, err_fin2 = AttendanceService.finalize_session(sess.id, admin_user.id)
    assert "already finalized" in err_fin2


def test_auto_attendance_present_late_eligibility_and_dedup(app, admin_user):
    """Test PRESENT vs LATE threshold, eligibility gates, duplicate prevention, and timestamp preservation."""
    c1, _, sub1, _, s1, s2, s3, s_noconsent, s_inactive, s_other, _ = _setup_academic_data(admin_user.id)
    other_admin = Admin(username="admin2", full_name="Other Admin", email="a2@example.com")
    other_admin.set_password("Pass123!")
    db.session.add(other_admin)
    db.session.commit()

    sess, _ = AttendanceService.create_session(c1.id, sub1.id, admin_user.id, late_threshold_minutes=15)
    t0 = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)

    # Cannot record before ACTIVE
    pre = AttendanceService.record_auto_attendance(sess.id, s1.id, 0.80, admin_user.id, now=t0)
    assert pre["recorded"] is False

    AttendanceService.start_session(sess.id, admin_user.id, now=t0)

    # Within 15 min -> PRESENT
    t_present = t0 + timedelta(minutes=8)
    r_p = AttendanceService.record_auto_attendance(sess.id, s1.id, 0.82, admin_user.id, now=t_present)
    assert r_p["recorded"] is True and r_p["status"] == "PRESENT"

    # Duplicate event at +20 min must NOT overwrite status or marked_at
    r_dup = AttendanceService.record_auto_attendance(
        sess.id, s1.id, 0.90, admin_user.id, now=t0 + timedelta(minutes=20)
    )
    assert r_dup["recorded"] is False and r_dup["duplicate"] is True
    rec1 = AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s1.id).first()
    assert rec1.status == "PRESENT"
    assert rec1.marked_at.replace(tzinfo=timezone.utc) == t_present

    # After 15 min -> LATE
    t_late = t0 + timedelta(minutes=18)
    r_l = AttendanceService.record_auto_attendance(sess.id, s2.id, 0.77, admin_user.id, now=t_late)
    assert r_l["recorded"] is True and r_l["status"] == "LATE"

    # Ineligible students rejected
    assert AttendanceService.record_auto_attendance(sess.id, s_noconsent.id, 0.8, admin_user.id)["recorded"] is False
    assert AttendanceService.record_auto_attendance(sess.id, s_inactive.id, 0.8, admin_user.id)["recorded"] is False
    assert AttendanceService.record_auto_attendance(sess.id, s_other.id, 0.8, admin_user.id)["recorded"] is False
    assert AttendanceService.record_auto_attendance(sess.id, s3.id, 0.8, other_admin.id)["recorded"] is False

    # DB-level unique constraint blocks raw duplicate insert
    db.session.add(
        AttendanceRecord(session_id=sess.id, student_id=s1.id, status="LATE", marked_by="MANUAL")
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()

    # Finalize marks only remaining active eligible student (s3, s_noconsent) ABSENT, NOT s_inactive or s_other
    fin_res, err_fin = AttendanceService.finalize_session(sess.id, admin_user.id, now=t0 + timedelta(minutes=45))
    assert err_fin is None
    assert fin_res["absent_created"] == 2  # s3 + s_noconsent
    assert AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s1.id).first().status == "PRESENT"
    assert AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s2.id).first().status == "LATE"
    assert AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s3.id).first().status == "ABSENT"
    assert AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s_inactive.id).first() is None

    # Auto attendance blocked after FINALIZED
    post = AttendanceService.record_auto_attendance(sess.id, s3.id, 0.9, admin_user.id)
    assert post["recorded"] is False and "FINALIZED" in post["reason"]


def test_manual_correction_and_audit_trail(app, admin_user):
    """Test manual mark, correction reason requirement, audit history, and finalized correction."""
    c1, _, sub1, _, s1, s2, *_ = _setup_academic_data(admin_user.id)
    other_admin = Admin(username="admin2", full_name="Other", email="o2@example.com")
    other_admin.set_password("Pass123!")
    db.session.add(other_admin)
    db.session.commit()

    sess, _ = AttendanceService.create_session(c1.id, sub1.id, admin_user.id)
    t0 = datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc)
    AttendanceService.start_session(sess.id, admin_user.id, now=t0)

    # Missing reason rejected
    _, err_reason = AttendanceService.manual_correct_attendance(sess.id, s1.id, "PRESENT", "   ", admin_user.id)
    assert "reason is required" in err_reason

    # Unauthorized admin rejected
    _, err_unauth = AttendanceService.manual_correct_attendance(sess.id, s1.id, "PRESENT", "Valid", other_admin.id)
    assert "not authorized" in err_unauth

    # Manual mark PRESENT
    rec, err1 = AttendanceService.manual_correct_attendance(sess.id, s1.id, "PRESENT", "Camera blocked", admin_user.id, now=t0)
    assert err1 is None and rec.status == "PRESENT"

    # Finalize session (s2 becomes ABSENT)
    AttendanceService.finalize_session(sess.id, admin_user.id, now=t0 + timedelta(minutes=30))

    # Correct finalized ABSENT -> LATE, preserving marked_at and writing audit log
    rec_s2_before = AttendanceRecord.query.filter_by(session_id=sess.id, student_id=s2.id).first()
    orig_ts = rec_s2_before.marked_at
    rec_s2_after, err2 = AttendanceService.manual_correct_attendance(
        sess.id, s2.id, "LATE", "Verified late arrival at gate", admin_user.id, now=t0 + timedelta(minutes=35)
    )
    assert err2 is None and rec_s2_after.status == "LATE"
    assert rec_s2_after.marked_at == orig_ts
    assert sess.status == "FINALIZED"  # Never reopens session

    audits = AttendanceAuditLog.query.filter_by(session_id=sess.id, student_id=s2.id).all()
    assert len(audits) == 1
    assert audits[0].previous_status == "ABSENT" and audits[0].new_status == "LATE"


def test_live_recognition_to_attendance_three_of_five_integration(client, app, admin_user):
    """Only 3-of-5 confirmed live identities mark attendance; single-frame/UNKNOWN do not."""
    c1, _, sub1, _, s1, _, _, _, _, _, vec = _setup_academic_data(admin_user.id)
    sess, _ = AttendanceService.create_session(c1.id, sub1.id, admin_user.id)
    AttendanceService.start_session(sess.id, admin_user.id)

    _login(client)
    buf = io.BytesIO()
    Image.fromarray(np.full((240, 320, 3), 128, dtype=np.uint8)).save(buf, format="JPEG")
    frame_bytes = buf.getvalue()

    det = DetectedFace((40, 40, 100, 100), 0.96, np.zeros(15, dtype=np.float32))
    sid_hex = "c" * 32

    with (
        patch("app.vision.detector.YuNetDetector.detect_faces", return_value=[det]),
        patch("app.vision.recognizer.SFaceRecognizer.extract_embedding", return_value=vec),
    ):
        # Frames 1 & 2: PENDING -> 0 attendance records
        for _ in range(2):
            r = client.post(
                "/recognition/live/frame",
                data={
                    "live_session_id": sid_hex,
                    "attendance_session_id": str(sess.id),
                    "frame": (io.BytesIO(frame_bytes), "frame.jpg"),
                },
                content_type="multipart/form-data",
            )
            assert r.status_code == 200
            assert AttendanceRecord.query.filter_by(session_id=sess.id).count() == 0

        # Frame 3: 3-of-5 CONFIRMED -> 1 attendance record created
        r3 = client.post(
            "/recognition/live/frame",
            data={
                "live_session_id": sid_hex,
                "attendance_session_id": str(sess.id),
                "frame": (io.BytesIO(frame_bytes), "frame.jpg"),
            },
            content_type="multipart/form-data",
        )
        assert r3.status_code == 200
        d3 = r3.get_json()
        assert d3["attendance_events"][0]["recorded"] is True
        assert AttendanceRecord.query.filter_by(session_id=sess.id).count() == 1

        # Frame 4: duplicate confirmation suppressed -> still 1 record
        r4 = client.post(
            "/recognition/live/frame",
            data={
                "live_session_id": sid_hex,
                "attendance_session_id": str(sess.id),
                "frame": (io.BytesIO(frame_bytes), "frame.jpg"),
            },
            content_type="multipart/form-data",
        )
        assert r4.status_code == 200
        assert AttendanceRecord.query.filter_by(session_id=sess.id).count() == 1
