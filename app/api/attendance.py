"""REST API endpoints for attendance session lifecycle, manual correction, and audit trail."""

from flask import current_app, g, jsonify, request

from app.api import api_bp
from app.api.auth import api_auth_required
from app.extensions import db
from app.models.academic import ClassRoom, ClassSubject, Subject
from app.models.attendance import AttendanceAuditLog, ClassSession
from app.services.attendance_service import AttendanceService
from app.services.report_service import format_local_dt


def _serialize_session(s: ClassSession) -> dict:
    return {
        "id": s.id,
        "class_id": s.class_id,
        "class_code": s.classroom.class_code,
        "class_name": s.classroom.class_name,
        "subject_id": s.subject_id,
        "subject_code": s.subject.subject_code,
        "subject_name": s.subject.subject_name,
        "session_date": s.session_date.isoformat(),
        "start_time_local": format_local_dt(s.start_time, "%Y-%m-%d %H:%M:%S"),
        "end_time_local": format_local_dt(s.end_time, "%Y-%m-%d %H:%M:%S")
        if s.end_time
        else None,
        "late_threshold_minutes": s.late_threshold_minutes,
        "status": s.status,
    }


def _serialize_session_detail_payload(session: ClassSession, q: str = "") -> dict:
    summary = AttendanceService.get_session_summary(session)
    roster_rows = AttendanceService.get_session_roster_rows(session, query_text=q)
    audit_logs = (
        AttendanceAuditLog.query.filter_by(session_id=session.id)
        .order_by(AttendanceAuditLog.changed_at.desc())
        .all()
    )
    return {
        "session": _serialize_session(session),
        "summary": summary,
        "roster_rows": [
            {
                "student_id": item["student"].id,
                "roll_number": item["student"].roll_number,
                "full_name": item["student"].full_name,
                "record": {
                    "id": item["record"].id,
                    "status": item["record"].status,
                    "marked_by": item["record"].marked_by,
                    "confidence_score": item["record"].confidence_score,
                    "marked_at_local": format_local_dt(
                        item["record"].marked_at, "%Y-%m-%d %H:%M:%S"
                    ),
                    "remarks": item["record"].remarks,
                }
                if item["record"]
                else None,
            }
            for item in roster_rows
        ],
        "audit_logs": [
            {
                "id": log.id,
                "changed_at_local": format_local_dt(log.changed_at, "%Y-%m-%d %H:%M:%S"),
                "student_roll": log.student.roll_number if log.student else None,
                "student_name": log.student.full_name if log.student else None,
                "previous_status": log.previous_status,
                "new_status": log.new_status,
                "reason": log.reason,
                "admin_username": log.admin.username if log.admin else None,
            }
            for log in audit_logs
        ],
        "timezone": current_app.config.get("APP_TIMEZONE", "UTC"),
        "live_config": {
            "threshold": current_app.config["RECOGNITION_COSINE_THRESHOLD"],
            "margin": current_app.config["RECOGNITION_AMBIGUITY_MARGIN"],
            "confirm_hits": current_app.config["RECOGNITION_CONFIRM_HITS"],
            "confirm_window": current_app.config["RECOGNITION_CONFIRM_WINDOW"],
            "frame_interval_ms": current_app.config["LIVE_FRAME_INTERVAL_MS"],
            "max_frame_dim": current_app.config["LIVE_MAX_FRAME_DIM"],
        },
    }


@api_bp.route("/attendance/sessions", methods=["GET"])
@api_auth_required
def api_attendance_index():
    class_id_filter = request.args.get("class_id", "").strip()
    subject_id_filter = request.args.get("subject_id", "").strip()

    query = ClassSession.query
    if class_id_filter.isdigit():
        query = query.filter(ClassSession.class_id == int(class_id_filter))
    if subject_id_filter.isdigit():
        query = query.filter(ClassSession.subject_id == int(subject_id_filter))

    sessions = query.order_by(ClassSession.created_at.desc()).all()
    session_rows = [
        {
            "session": _serialize_session(s),
            "summary": AttendanceService.get_session_summary(s),
        }
        for s in sessions
    ]

    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    assignments = ClassSubject.query.all()
    class_subjects_map: dict[str, list[dict]] = {}
    for link in assignments:
        if link.subject and link.subject.is_active:
            class_subjects_map.setdefault(str(link.class_id), []).append(
                {
                    "id": link.subject.id,
                    "code": link.subject.subject_code,
                    "name": link.subject.subject_name,
                }
            )

    return (
        jsonify(
            {
                "ok": True,
                "session_rows": session_rows,
                "classes": [
                    {"id": c.id, "class_code": c.class_code, "class_name": c.class_name}
                    for c in classes
                ],
                "subjects": [
                    {"id": s.id, "subject_code": s.subject_code, "subject_name": s.subject_name}
                    for s in subjects
                ],
                "class_subjects_map": class_subjects_map,
                "default_late_minutes": current_app.config["LATE_THRESHOLD_MINUTES"],
            }
        ),
        200,
    )


@api_bp.route("/attendance/sessions", methods=["POST"])
@api_auth_required
def api_create_session():
    payload = request.get_json(silent=True) or {}
    class_id_raw = str(payload.get("class_id") or "").strip()
    subject_id_raw = str(payload.get("subject_id") or "").strip()
    late_raw = str(payload.get("late_threshold_minutes") or "").strip()

    if not class_id_raw.isdigit() or not subject_id_raw.isdigit():
        return (
            jsonify(
                {
                    "ok": False,
                    "error": "Please select both a valid class and an assigned subject.",
                }
            ),
            400,
        )

    late_minutes = None
    if late_raw:
        try:
            late_minutes = int(late_raw)
        except ValueError:
            return (
                jsonify(
                    {
                        "ok": False,
                        "error": "Late threshold must be a whole number of minutes.",
                    }
                ),
                400,
            )

    session, err = AttendanceService.create_session(
        class_id=int(class_id_raw),
        subject_id=int(subject_id_raw),
        admin_id=g.current_admin.id,
        late_threshold_minutes=late_minutes,
    )
    if err:
        return jsonify({"ok": False, "error": err}), 400

    return (
        jsonify(
            {
                "ok": True,
                "session_id": session.id,
                "message": (
                    f"Session #{session.id} created for {session.classroom.class_code} — "
                    f"{session.subject.subject_code}. Click 'Start Session' to begin."
                ),
            }
        ),
        201,
    )


@api_bp.route("/attendance/sessions/<int:session_id>", methods=["GET"])
@api_auth_required
def api_session_detail(session_id: int):
    session = db.session.get(ClassSession, session_id)
    if not session:
        return jsonify({"ok": False, "error": "Attendance session not found."}), 404
    if session.admin_id != g.current_admin.id:
        return jsonify({"ok": False, "error": "Unauthorized attendance session."}), 403
    q = request.args.get("q", "").strip()
    data = _serialize_session_detail_payload(session, q=q)
    return jsonify({"ok": True, **data}), 200


@api_bp.route("/attendance/sessions/<int:session_id>/start", methods=["POST"])
@api_auth_required
def api_start_session(session_id: int):
    session, err = AttendanceService.start_session(session_id, g.current_admin.id)
    if err:
        status = 403 if "authorized" in err.lower() else 400
        return jsonify({"ok": False, "error": err}), status
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Session #{session.id} is now ACTIVE.",
                "session": _serialize_session(session),
            }
        ),
        200,
    )


@api_bp.route("/attendance/sessions/<int:session_id>/manual-correct", methods=["POST"])
@api_auth_required
def api_manual_correct(session_id: int):
    payload = request.get_json(silent=True) or {}
    student_id_raw = str(payload.get("student_id") or "").strip()
    new_status = str(payload.get("status") or "").strip()
    reason = str(payload.get("reason") or "").strip()

    if not student_id_raw.isdigit():
        return jsonify({"ok": False, "error": "Invalid student selection."}), 400

    record, err = AttendanceService.manual_correct_attendance(
        session_id=session_id,
        student_id=int(student_id_raw),
        new_status=new_status,
        reason=reason,
        admin_id=g.current_admin.id,
    )
    if err:
        status = 403 if "authorized" in err.lower() else 400
        return jsonify({"ok": False, "error": err}), status
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Updated attendance for {record.student.full_name} to {record.status}.",
            }
        ),
        200,
    )


@api_bp.route("/attendance/sessions/<int:session_id>/finalize", methods=["POST"])
@api_auth_required
def api_finalize_session(session_id: int):
    payload = request.get_json(silent=True) or {}
    live_session_id = str(payload.get("live_session_id") or "").strip() or None
    result, err = AttendanceService.finalize_session(
        session_id=session_id,
        admin_id=g.current_admin.id,
        live_session_id=live_session_id,
    )
    if err:
        status = 403 if "authorized" in err.lower() else 400
        return jsonify({"ok": False, "error": err}), status
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Session finalized. {result['absent_created']} remaining student(s) marked ABSENT.",
                "result": result,
            }
        ),
        200,
    )
