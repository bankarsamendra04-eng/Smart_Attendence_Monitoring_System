"""Pytest suite for Stage 8: FaceTracker, 3-of-5 confirmation, live endpoints, and isolation."""

import io
from unittest.mock import patch

import numpy as np
from PIL import Image

from app.extensions import db
from app.models import Admin, AttendanceRecord, ClassRoom, FaceEmbedding, RecognitionLog, Student
from app.services.live_recognition_service import LiveRecognitionService, LiveSessionStore
from app.vision.detector import DetectedFace
from app.vision.tracker import FaceTracker


def _login(client, username="admin", password="StrongPass123!"):
    client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def _det(bbox, outcome="MATCHED", sid=1, roll="2026A", name="Alpha", score=0.75):
    return {
        "bbox": bbox,
        "detection_confidence": 0.95,
        "outcome": outcome,
        "student_id": sid,
        "roll_number": roll,
        "full_name": name,
        "similarity_score": score,
        "reason": "",
    }


def _jpeg_bytes(size=(320, 240)) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(np.full((size[1], size[0], 3), 128, dtype=np.uint8)).save(buf, format="JPEG")
    return buf.getvalue()


def test_tracker_creation_association_multi_face_and_expiration():
    """Verify temporary track IDs, cross-frame association, multi-face separation, and expiration."""
    tracker = FaceTracker(confirm_hits=3, confirm_window=5, max_missed_frames=2)

    # Frame 1: two faces enter
    r1 = tracker.update([_det((10, 10, 80, 80), sid=1), _det((200, 10, 80, 80), sid=2, roll="2026B", name="Beta")])
    assert len(r1) == 2
    assert r1[0].track_id != r1[1].track_id
    t1, t2 = r1[0].track_id, r1[1].track_id

    # Frame 2: slight movement preserves track IDs
    r2 = tracker.update([_det((15, 12, 80, 80), sid=1), _det((205, 12, 80, 80), sid=2, roll="2026B", name="Beta")])
    assert r2[0].track_id == t1
    assert r2[1].track_id == t2

    # Frame 3-5: face 2 leaves frame and expires after max_missed_frames=2
    for _ in range(3):
        tracker.update([_det((15, 12, 80, 80), sid=1)])
    assert t1 in tracker.active_tracks
    assert t2 not in tracker.active_tracks


def test_three_of_five_confirmation_unknown_ambiguous_conflict_and_dedup():
    """Verify 3-of-5 rule, UNKNOWN/AMBIGUOUS non-hits, conflicts, and duplicate suppression."""
    tracker = FaceTracker(confirm_hits=3, confirm_window=5, max_missed_frames=5)
    box = (20, 20, 90, 90)

    # Hit 1 -> PENDING
    r1 = tracker.update([_det(box, outcome="MATCHED", sid=1)])[0]
    assert r1.status == "PENDING" and r1.hits == 1 and r1.newly_confirmed is False
    assert r1.student_id is None  # Not confirmed yet

    # UNKNOWN does not count as hit
    r2 = tracker.update([_det(box, outcome="UNKNOWN", sid=None, roll=None, name=None, score=0.20)])[0]
    assert r2.status == "UNKNOWN" and r2.hits == 0

    # AMBIGUOUS does not count as hit
    r3 = tracker.update([_det(box, outcome="AMBIGUOUS", sid=None, roll=None, name=None, score=0.50)])[0]
    assert r3.status == "AMBIGUOUS" and r3.hits == 0

    # Conflicting match for student 2 only has 1 hit
    r4 = tracker.update([_det(box, outcome="MATCHED", sid=2, roll="2026B", name="Beta")])[0]
    assert r4.status == "PENDING" and r4.hits == 1

    # Need fresh window for student 1 to reach 3 hits in 5 frames
    tracker2 = FaceTracker(confirm_hits=3, confirm_window=5)
    assert tracker2.update([_det(box, sid=1)])[0].status == "PENDING"
    assert tracker2.update([_det(box, sid=1)])[0].status == "PENDING"
    conf = tracker2.update([_det(box, sid=1)])[0]
    assert conf.status == "CONFIRMED" and conf.newly_confirmed is True and conf.student_id == 1

    # Subsequent frame on same stable track suppresses duplicate confirmation
    dup = tracker2.update([_det(box, sid=1)])[0]
    assert dup.status == "CONFIRMED" and dup.newly_confirmed is False


def test_confirmation_history_isolated_between_tracks():
    """Two separate faces cannot share confirmation hits."""
    tracker = FaceTracker(confirm_hits=3, confirm_window=5)
    r1 = tracker.update([_det((10, 10, 80, 80), sid=1), _det((200, 10, 80, 80), sid=1)])
    r2 = tracker.update([_det((10, 10, 80, 80), sid=1), _det((200, 10, 80, 80), sid=1)])
    assert r1[0].hits == 1 and r1[1].hits == 1
    assert r2[0].status == "PENDING" and r2[1].status == "PENDING"


def test_live_routes_auth_validation_oversized_and_isolation(client, app, admin_user):
    """Verify auth guard, malformed/oversized frame rejection, session isolation, and 0 attendance."""
    for path in ("/recognition/live",):
        unauth = client.get(path, follow_redirects=False)
        assert unauth.status_code == 302
        assert "/auth/login" in unauth.headers["Location"]

    unauth_post = client.post("/recognition/live/frame")
    assert unauth_post.status_code == 302

    _login(client)
    live_page = client.get("/recognition/live")
    assert live_page.status_code == 200
    assert b"Live Classroom Face Recognition" in live_page.data

    # Invalid session id
    bad_sid = client.post("/recognition/live/frame", data={"live_session_id": "bad"})
    assert bad_sid.status_code == 400

    # Malformed frame bytes
    sid_hex = "a" * 32
    bad_frame = client.post(
        "/recognition/live/frame",
        data={"live_session_id": sid_hex, "frame": (io.BytesIO(b"not-an-img"), "frame.jpg")},
        content_type="multipart/form-data",
    )
    assert bad_frame.status_code == 400

    # Oversized frame rejected with 413
    app.config["LIVE_MAX_FRAME_BYTES"] = 100
    big_frame = client.post(
        "/recognition/live/frame",
        data={"live_session_id": sid_hex, "frame": (io.BytesIO(_jpeg_bytes()), "frame.jpg")},
        content_type="multipart/form-data",
    )
    assert big_frame.status_code == 413
    app.config["LIVE_MAX_FRAME_BYTES"] = 2 * 1024 * 1024

    # Empty (no-face) valid frame returns 200 with face_count=0 and 0 attendance records
    ok_empty = client.post(
        "/recognition/live/frame",
        data={"live_session_id": sid_hex, "frame": (io.BytesIO(_jpeg_bytes()), "frame.jpg")},
        content_type="multipart/form-data",
    )
    assert ok_empty.status_code == 200
    data = ok_empty.get_json()
    assert data["ok"] is True and data["face_count"] == 0
    assert AttendanceRecord.query.count() == 0

    # Session store isolation between two admins
    store = LiveSessionStore()
    t_admin1 = store.get_or_create(1, sid_hex, 3, 5, 6, 0.3)
    t_admin2 = store.get_or_create(2, sid_hex, 3, 5, 6, 0.3)
    assert t_admin1 is not t_admin2
    assert store.reset(1, sid_hex) is True
    assert store.reset(1, sid_hex) is False
    # Admin 2's session still exists
    assert store.reset(2, sid_hex) is True


def test_live_service_three_frame_confirmation_and_logging(app):
    """End-to-end LiveRecognitionService confirms after 3 frames and logs LIVE_CONFIRMED once."""
    cls = ClassRoom(class_code="IT-8A", class_name="IT 8A", department="IT")
    db.session.add(cls)
    db.session.flush()
    student = Student(roll_number="2026L1", full_name="Live Student", class_id=cls.id, consent_given=True)
    db.session.add(student)
    db.session.flush()
    vec = np.zeros(128, dtype=np.float32)
    vec[0] = 1.0
    db.session.add(FaceEmbedding(student_id=student.id, embedding_vector=vec.tobytes(), image_hash="h1"))
    db.session.commit()

    store = LiveSessionStore()
    svc = LiveRecognitionService(
        app.config["YUNET_MODEL_PATH"],
        app.config["SFACE_MODEL_PATH"],
        store=store,
    )
    det = DetectedFace((50, 50, 100, 100), 0.96, np.zeros(15, dtype=np.float32))
    frame = _jpeg_bytes()

    with (
        patch.object(svc.recognition_service.detector, "detect_faces", return_value=[det]),
        patch.object(svc.recognition_service.recognizer, "extract_embedding", return_value=vec),
    ):
        for i in range(4):
            payload, code = svc.process_frame(1, "b" * 32, frame, log_confirmations=True)
            assert code == 200
            face = payload["faces"][0]
            if i < 2:
                assert face["status"] == "PENDING"
            elif i == 2:
                assert face["status"] == "CONFIRMED" and face["newly_confirmed"] is True
            else:
                assert face["status"] == "CONFIRMED" and face["newly_confirmed"] is False

    assert RecognitionLog.query.filter_by(event_type="LIVE_CONFIRMED").count() == 1
    assert AttendanceRecord.query.count() == 0
