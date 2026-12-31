"""REST API endpoints for single-image and live webcam face recognition."""

import os
from pathlib import Path
import re
import tempfile

from flask import current_app, g, jsonify, request
from werkzeug.utils import secure_filename

from app.api import api_bp
from app.api.auth import api_auth_required
from app.extensions import db
from app.models.attendance import ClassSession
from app.services.attendance_service import AttendanceService
from app.services.dataset_service import ALLOWED_EXTENSIONS
from app.services.live_recognition_service import LiveRecognitionService, live_session_store
from app.services.recognition_service import RecognitionService

_SESSION_ID_RE = re.compile(r"^[a-fA-F0-9]{16,64}$")


def _build_recognition_service() -> RecognitionService:
    return RecognitionService(
        yunet_model_path=current_app.config["YUNET_MODEL_PATH"],
        sface_model_path=current_app.config["SFACE_MODEL_PATH"],
        cosine_threshold=current_app.config["RECOGNITION_COSINE_THRESHOLD"],
        ambiguity_margin=current_app.config["RECOGNITION_AMBIGUITY_MARGIN"],
    )


def _build_live_service() -> LiveRecognitionService:
    return LiveRecognitionService(
        yunet_model_path=current_app.config["YUNET_MODEL_PATH"],
        sface_model_path=current_app.config["SFACE_MODEL_PATH"],
        cosine_threshold=current_app.config["RECOGNITION_COSINE_THRESHOLD"],
        ambiguity_margin=current_app.config["RECOGNITION_AMBIGUITY_MARGIN"],
        confirm_hits=current_app.config["RECOGNITION_CONFIRM_HITS"],
        confirm_window=current_app.config["RECOGNITION_CONFIRM_WINDOW"],
        max_missed_frames=current_app.config["LIVE_TRACK_EXPIRATION_FRAMES"],
        iou_threshold=current_app.config["LIVE_TRACK_IOU_THRESHOLD"],
        max_frame_dim=current_app.config["LIVE_MAX_FRAME_DIM"],
        max_frame_bytes=current_app.config["LIVE_MAX_FRAME_BYTES"],
    )


@api_bp.route("/recognition/test-info", methods=["GET"])
@api_auth_required
def api_recognition_test_info():
    service = _build_recognition_service()
    return (
        jsonify(
            {
                "ok": True,
                "eligible_count": len(service.load_eligible_students()),
                "threshold": service.cosine_threshold,
                "margin": service.ambiguity_margin,
            }
        ),
        200,
    )


@api_bp.route("/recognition/test", methods=["POST"])
@api_auth_required
def api_recognition_test():
    uploaded = request.files.get("test_image")
    if not uploaded or not uploaded.filename:
        return jsonify({"ok": False, "error": "Please select an image file to test."}), 400

    safe_name = secure_filename(uploaded.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Unsupported file type. Please upload a JPEG, PNG, or WebP image.",
                }
            ),
            400,
        )

    service = _build_recognition_service()
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp_path = Path(tmp.name)
        uploaded.save(str(tmp_path))
        result = service.recognize_image(tmp_path, log_events=True)
        if not result.success:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": result.error or "Failed to process uploaded image.",
                    }
                ),
                400,
            )
        return (
            jsonify(
                {
                    "ok": True,
                    "face_count": result.face_count,
                    "eligible_student_count": result.eligible_student_count,
                    "annotated_image_data_uri": result.annotated_image_data_uri,
                    "faces": [
                        {
                            "face_index": f.face_index,
                            "bbox": list(f.bbox),
                            "detection_confidence": f.detection_confidence,
                            "outcome": f.outcome,
                            "student_id": f.student_id,
                            "roll_number": f.roll_number,
                            "full_name": f.full_name,
                            "similarity_score": f.similarity_score,
                            "reason": f.reason,
                        }
                        for f in result.faces
                    ],
                }
            ),
            200,
        )
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


@api_bp.route("/recognition/live-config", methods=["GET"])
@api_auth_required
def api_live_config():
    service = _build_recognition_service()
    return (
        jsonify(
            {
                "ok": True,
                "eligible_count": len(service.load_eligible_students()),
                "threshold": current_app.config["RECOGNITION_COSINE_THRESHOLD"],
                "margin": current_app.config["RECOGNITION_AMBIGUITY_MARGIN"],
                "confirm_hits": current_app.config["RECOGNITION_CONFIRM_HITS"],
                "confirm_window": current_app.config["RECOGNITION_CONFIRM_WINDOW"],
                "frame_interval_ms": current_app.config["LIVE_FRAME_INTERVAL_MS"],
                "max_frame_dim": current_app.config["LIVE_MAX_FRAME_DIM"],
            }
        ),
        200,
    )


@api_bp.route("/recognition/live/frame", methods=["POST"])
@api_auth_required
def api_process_live_frame():
    live_session_id = request.form.get("live_session_id", "").strip()
    if not _SESSION_ID_RE.match(live_session_id):
        return jsonify({"ok": False, "error": "Invalid or missing live_session_id."}), 400

    frame_file = request.files.get("frame")
    if not frame_file or not frame_file.filename:
        return jsonify({"ok": False, "error": "Missing frame image payload."}), 400

    raw_bytes = frame_file.read()
    live_service = _build_live_service()

    attendance_session_id_raw = request.form.get("attendance_session_id", "").strip()
    att_session = None
    if attendance_session_id_raw:
        if not attendance_session_id_raw.isdigit():
            return jsonify({"ok": False, "error": "Invalid attendance_session_id."}), 400
        att_session = db.session.get(ClassSession, int(attendance_session_id_raw))
        if not att_session:
            return jsonify({"ok": False, "error": "Attendance session not found."}), 404
        if att_session.admin_id != g.current_admin.id:
            return jsonify({"ok": False, "error": "Unauthorized attendance session."}), 403
        if att_session.status != "ACTIVE":
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": f"Attendance session is '{att_session.status}'; cannot record automatic attendance.",
                    }
                ),
                409,
            )

    try:
        payload, status_code = live_service.process_frame(
            admin_id=g.current_admin.id,
            live_session_id=live_session_id,
            raw_bytes=raw_bytes,
            log_confirmations=True,
        )
        if status_code == 200 and att_session is not None:
            tracker = live_session_store.get_or_create(
                admin_id=g.current_admin.id,
                live_session_id=live_session_id,
                confirm_hits=live_service.confirm_hits,
                confirm_window=live_service.confirm_window,
                max_missed_frames=live_service.max_missed_frames,
                iou_threshold=live_service.iou_threshold,
            )
            att_events = []
            for face_item in payload.get("faces", []):
                if face_item.get("newly_confirmed"):
                    track = tracker.active_tracks.get(face_item["track_id"])
                    if track and track.confirmed_student_id is not None:
                        ev = AttendanceService.record_auto_attendance(
                            session_id=att_session.id,
                            student_id=track.confirmed_student_id,
                            confidence_score=face_item.get("similarity_score"),
                            admin_id=g.current_admin.id,
                        )
                        att_events.append(
                            {
                                "roll_number": ev.get("roll_number") or face_item.get("roll_number"),
                                "full_name": ev.get("full_name") or face_item.get("full_name"),
                                "recorded": ev.get("recorded", False),
                                "duplicate": ev.get("duplicate", False),
                                "status": ev.get("status"),
                                "reason": ev.get("reason", ""),
                            }
                        )
            payload["attendance_events"] = att_events
            payload["attendance_summary"] = AttendanceService.get_session_summary(att_session)
        return jsonify(payload), status_code
    except Exception:
        return jsonify({"ok": False, "error": "Internal frame processing error."}), 500


@api_bp.route("/recognition/live/reset", methods=["POST"])
@api_auth_required
def api_reset_live_session():
    live_session_id = request.form.get("live_session_id", "").strip()
    if not _SESSION_ID_RE.match(live_session_id):
        return jsonify({"ok": False, "error": "Invalid or missing live_session_id."}), 400

    live_session_store.reset(g.current_admin.id, live_session_id)
    return jsonify({"ok": True}), 200
