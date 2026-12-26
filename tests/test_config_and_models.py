"""Tests for configuration defaults, ONNX model presence, and database schema."""

from datetime import date
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Admin,
    AttendanceRecord,
    ClassRoom,
    ClassSession,
    FaceEmbedding,
    Student,
    Subject,
)


def test_approved_config_defaults(app):
    """Verify approved recognition and attendance thresholds are configured."""
    assert app.config["RECOGNITION_COSINE_THRESHOLD"] == 0.42
    assert app.config["RECOGNITION_CONFIRM_HITS"] == 3
    assert app.config["RECOGNITION_CONFIRM_WINDOW"] == 5
    assert app.config["LATE_THRESHOLD_MINUTES"] == 15
    assert app.config["LOW_ATTENDANCE_THRESHOLD"] == 75.0
    assert app.config["DELETE_RAW_AFTER_VERIFICATION"] is True


def test_onnx_models_present(app):
    """Verify YuNet and SFace ONNX models exist in the project models directory."""
    yunet = Path(app.config["YUNET_MODEL_PATH"])
    sface = Path(app.config["SFACE_MODEL_PATH"])
    assert yunet.is_file() and yunet.stat().st_size > 0
    assert sface.is_file() and sface.stat().st_size > 0


def test_all_tables_created(app):
    """Verify all 8 expected SQLite tables are created."""
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    expected = {
        "admins",
        "classes",
        "subjects",
        "students",
        "face_embeddings",
        "class_sessions",
        "attendance_records",
        "recognition_logs",
    }
    assert expected.issubset(tables)


def test_duplicate_attendance_prevented(app, admin_user):
    """Verify UNIQUE(session_id, student_id) blocks duplicate attendance."""
    classroom = ClassRoom(
        class_code="CS-3A", class_name="Computer Science 3A", department="CS"
    )
    subject = Subject(
        subject_code="CS301", subject_name="Python Programming", department="CS"
    )
    db.session.add_all([classroom, subject])
    db.session.flush()

    student = Student(
        roll_number="2026CS01",
        full_name="Aarav Sharma",
        class_id=classroom.id,
        consent_given=True,
    )
    db.session.add(student)
    db.session.flush()

    session = ClassSession(
        class_id=classroom.id,
        subject_id=subject.id,
        admin_id=admin_user.id,
        session_date=date.today(),
    )
    db.session.add(session)
    db.session.flush()

    rec1 = AttendanceRecord(
        session_id=session.id,
        student_id=student.id,
        status="Present",
        marked_by="AUTO_FACE",
        confidence_score=0.58,
    )
    db.session.add(rec1)
    db.session.commit()

    rec2 = AttendanceRecord(
        session_id=session.id,
        student_id=student.id,
        status="Present",
        marked_by="AUTO_FACE",
        confidence_score=0.61,
    )
    db.session.add(rec2)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_face_embedding_cascade_delete(app):
    """Verify deleting a student cascades to delete their biometric embeddings."""
    classroom = ClassRoom(
        class_code="CS-3B", class_name="Computer Science 3B", department="CS"
    )
    db.session.add(classroom)
    db.session.flush()

    student = Student(
        roll_number="2026CS02",
        full_name="Priya Patel",
        class_id=classroom.id,
        consent_given=True,
    )
    db.session.add(student)
    db.session.flush()

    vec = np.zeros(128, dtype=np.float32).tobytes()
    emb = FaceEmbedding(student_id=student.id, embedding_vector=vec)
    db.session.add(emb)
    db.session.commit()

    assert FaceEmbedding.query.count() == 1
    db.session.delete(student)
    db.session.commit()
    assert FaceEmbedding.query.count() == 0
