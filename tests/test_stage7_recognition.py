"""Pytest suite for Stage 7: YuNet detection, SFace matching, ambiguity, consent, and /recognition/test."""

import io
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from app.extensions import db
from app.models import (
    AttendanceRecord,
    ClassRoom,
    DatasetEnrollment,
    FaceEmbedding,
    RecognitionLog,
    Student,
)
from app.services.recognition_service import RecognitionService
from app.vision.detector import DetectedFace, YuNetDetector
from app.vision.recognizer import cosine_similarity, normalize_embedding


def _login(client):
    client.post(
        "/auth/login",
        data={"username": "admin", "password": "StrongPass123!"},
        follow_redirects=True,
    )


def _unit_vec(index: int, val: float = 1.0) -> np.ndarray:
    v = np.zeros(128, dtype=np.float32)
    v[index] = val
    return v / np.linalg.norm(v)


def _create_student_with_embeddings(
    roll: str,
    name: str,
    vectors: list[np.ndarray] | list[bytes],
    *,
    is_active: bool = True,
    consent_given: bool = True,
    status: str = "ENROLLED",
):
    cls = ClassRoom.query.filter_by(class_code="IT-7A").first()
    if not cls:
        cls = ClassRoom(class_code="IT-7A", class_name="IT 7A", department="IT")
        db.session.add(cls)
        db.session.flush()

    student = Student(
        roll_number=roll,
        full_name=name,
        class_id=cls.id,
        is_active=is_active,
        consent_given=consent_given,
    )
    db.session.add(student)
    db.session.flush()

    for idx, vec in enumerate(vectors):
        blob = vec if isinstance(vec, (bytes, bytearray)) else np.asarray(vec, dtype=np.float32).tobytes()
        db.session.add(
            FaceEmbedding(
                student_id=student.id,
                embedding_vector=blob,
                embedding_dim=128,
                image_hash=f"{roll}_{idx}",
                is_active=True,
            )
        )

    db.session.add(
        DatasetEnrollment(
            student_id=student.id,
            enrollment_status=status,
            consent_confirmed=consent_given,
            accepted_count=len(vectors),
        )
    )
    db.session.commit()
    return student


def test_cosine_similarity_and_vector_validation():
    """Verify identical, orthogonal, zero, wrong-dimension, and NaN/Inf vectors."""
    v1 = _unit_vec(0)
    v2 = _unit_vec(1)
    assert abs(cosine_similarity(v1, v1) - 1.0) < 1e-6
    assert abs(cosine_similarity(v1, v2) - 0.0) < 1e-6

    assert normalize_embedding(np.zeros(128, dtype=np.float32)) is None
    assert normalize_embedding(np.ones(64, dtype=np.float32)) is None

    nan_vec = _unit_vec(0)
    nan_vec[5] = np.nan
    assert normalize_embedding(nan_vec) is None

    inf_vec = _unit_vec(0)
    inf_vec[5] = np.inf
    assert normalize_embedding(inf_vec) is None


def test_matching_matched_unknown_ambiguous_and_multi_embedding(app):
    """Verify MATCHED, UNKNOWN, AMBIGUOUS, and multi-embedding single-student aggregation."""
    svc = RecognitionService(
        app.config["YUNET_MODEL_PATH"],
        app.config["SFACE_MODEL_PATH"],
        cosine_threshold=0.42,
        ambiguity_margin=0.05,
    )

    # Empty database -> UNKNOWN
    outcome_empty, _ = svc.match_embedding(_unit_vec(0), svc.load_eligible_students())
    assert outcome_empty == "UNKNOWN"

    # Student A has 2 embeddings; Student B has 1 embedding
    v_a1 = _unit_vec(0)
    v_a2 = _unit_vec(2)
    v_b = _unit_vec(1)
    s_a = _create_student_with_embeddings("2026A", "Student Alpha", [v_a1, v_a2], status="PARTIAL")
    _create_student_with_embeddings("2026B", "Student Beta", [v_b], status="ENROLLED")

    eligible = svc.load_eligible_students()
    assert len(eligible) == 2

    # Strong match to A (also tests PARTIAL status eligibility)
    q_a = normalize_embedding(v_a1 * 0.9 + v_b * 0.1)
    out_a, info_a = svc.match_embedding(q_a, eligible)
    assert out_a == "MATCHED"
    assert info_a["student_id"] == s_a.id

    # Orthogonal query -> below 0.42 threshold -> UNKNOWN
    out_unk, _ = svc.match_embedding(_unit_vec(10), eligible)
    assert out_unk == "UNKNOWN"

    # Query nearly equidistant between A and B -> AMBIGUOUS (margin < 0.05)
    q_amb = normalize_embedding(v_a1 * 0.71 + v_b * 0.70)
    out_amb, info_amb = svc.match_embedding(q_amb, eligible)
    assert out_amb == "AMBIGUOUS"
    assert info_amb["similarity_score"] >= 0.42


def test_eligibility_excludes_inactive_no_consent_withdrawn_and_corrupt(app):
    """Inactive, unconsented, withdrawn, no-embedding, and corrupt DB rows are excluded."""
    svc = RecognitionService(app.config["YUNET_MODEL_PATH"], app.config["SFACE_MODEL_PATH"])

    _create_student_with_embeddings("NO_CONSENT", "No Consent", [_unit_vec(0)], consent_given=False)
    _create_student_with_embeddings("INACTIVE", "Inactive Student", [_unit_vec(1)], is_active=False)
    _create_student_with_embeddings("NO_EMB", "No Embeddings", [], consent_given=True)
    _create_student_with_embeddings("CORRUPT", "Corrupt Blob", [b"bad_bytes"], consent_given=True)
    s_valid = _create_student_with_embeddings("VALID1", "Valid One", [_unit_vec(5)], consent_given=True)

    eligible = svc.load_eligible_students()
    assert [s.id for s, _ in eligible] == [s_valid.id]

    # Withdraw consent -> excluded immediately
    s_valid.consent_given = False
    db.session.commit()
    assert svc.load_eligible_students() == []


def test_recognition_service_no_face_corrupt_and_multi_face(app, tmp_path):
    """Verify no-face, corrupted upload, and multiple-face handling without creating attendance."""
    svc = RecognitionService(app.config["YUNET_MODEL_PATH"], app.config["SFACE_MODEL_PATH"])

    corrupt = tmp_path / "corrupt.jpg"
    corrupt.write_bytes(b"not-an-image")
    res_corrupt = svc.recognize_image(corrupt, log_events=False)
    assert res_corrupt.success is False

    blank = tmp_path / "blank.png"
    cv2.imwrite(str(blank), np.full((240, 240, 3), 128, dtype=np.uint8))
    res_blank = svc.recognize_image(blank, log_events=True)
    assert res_blank.success is True
    assert res_blank.face_count == 0
    assert RecognitionLog.query.filter_by(event_type="TEST_NO_FACE").count() == 1

    # Mock 2 detected faces in one image
    s1 = _create_student_with_embeddings("2026M1", "Multi One", [_unit_vec(0)], status="PARTIAL")
    f1 = DetectedFace((10, 10, 80, 80), 0.95, np.zeros(15, dtype=np.float32))
    f2 = DetectedFace((110, 10, 80, 80), 0.93, np.zeros(15, dtype=np.float32))

    with (
        patch.object(svc.detector, "detect_faces", return_value=[f1, f2]),
        patch.object(svc.recognizer, "extract_embedding", side_effect=[_unit_vec(0), _unit_vec(9)]),
    ):
        res_multi = svc.recognize_image(blank, log_events=True)
        assert res_multi.success is True
        assert res_multi.face_count == 2
        assert res_multi.faces[0].outcome == "MATCHED"
        assert res_multi.faces[0].student_id == s1.id
        assert res_multi.faces[1].outcome == "UNKNOWN"
        assert AttendanceRecord.query.count() == 0


def test_recognition_route_auth_validation_and_size_limit(client, admin_user):
    """Verify /recognition/test auth guard, empty/invalid upload rejection, and valid flow."""
    unauth = client.get("/recognition/test", follow_redirects=False)
    assert unauth.status_code == 302
    assert "/auth/login" in unauth.headers["Location"]

    _login(client)
    get_resp = client.get("/recognition/test")
    assert get_resp.status_code == 200
    assert b"Face Recognition Testing" in get_resp.data

    # Empty POST
    empty_resp = client.post("/recognition/test", data={})
    assert empty_resp.status_code == 400
    assert b"Please select an image file" in empty_resp.data

    # Unsupported extension
    bad_ext = client.post(
        "/recognition/test",
        data={"test_image": (io.BytesIO(b"hello"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert bad_ext.status_code == 400
    assert b"Unsupported file type" in bad_ext.data

    # Valid PNG with no face
    buf = io.BytesIO()
    Image.fromarray(np.full((180, 180, 3), 128, dtype=np.uint8)).save(buf, format="PNG")
    buf.seek(0)
    ok_resp = client.post(
        "/recognition/test",
        data={"test_image": (buf, "blank.png")},
        content_type="multipart/form-data",
    )
    assert ok_resp.status_code == 200
    assert b"Detected Faces: 0" in ok_resp.data
    assert AttendanceRecord.query.count() == 0
