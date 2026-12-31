"""Dashboard API endpoint."""

from flask import current_app, jsonify

from app.api import api_bp
from app.api.auth import api_auth_required
from app.models.academic import ClassRoom, Subject
from app.models.attendance import ClassSession
from app.models.student import Student
from app.services.report_service import format_local_dt


@api_bp.route("/dashboard", methods=["GET"])
@api_auth_required
def api_dashboard():
    """Return administrator dashboard statistics, recent sessions, and thresholds."""
    stats = {
        "total_students": Student.query.count(),
        "active_students": Student.query.filter_by(is_active=True).count(),
        "total_classes": ClassRoom.query.count(),
        "total_subjects": Subject.query.count(),
        "sessions_conducted": ClassSession.query.count(),
        "active_sessions": ClassSession.query.filter_by(status="ACTIVE").count(),
    }
    recent_sessions = (
        ClassSession.query.order_by(ClassSession.start_time.desc()).limit(5).all()
    )
    settings_summary = {
        "cosine_threshold": current_app.config["RECOGNITION_COSINE_THRESHOLD"],
        "confirm_hits": current_app.config["RECOGNITION_CONFIRM_HITS"],
        "confirm_window": current_app.config["RECOGNITION_CONFIRM_WINDOW"],
        "late_threshold_minutes": current_app.config["LATE_THRESHOLD_MINUTES"],
        "low_attendance_threshold": current_app.config["LOW_ATTENDANCE_THRESHOLD"],
    }
    return (
        jsonify(
            {
                "ok": True,
                "stats": stats,
                "recent_sessions": [
                    {
                        "id": s.id,
                        "session_date": s.session_date.isoformat(),
                        "class_code": s.classroom.class_code,
                        "subject_code": s.subject.subject_code,
                        "status": s.status,
                        "start_time_local": format_local_dt(s.start_time),
                    }
                    for s in recent_sessions
                ],
                "settings": settings_summary,
            }
        ),
        200,
    )
