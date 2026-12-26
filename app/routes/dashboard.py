"""Dashboard, attendance workspace, and root navigation routes."""

from flask import Blueprint, current_app, redirect, render_template, url_for
from flask_login import login_required

from app.models.academic import ClassRoom, Subject
from app.models.attendance import ClassSession
from app.models.student import Student

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def root():
    """Redirect root URL to the dashboard."""
    return redirect(url_for("dashboard.index"))


@dashboard_bp.route("/dashboard")
@login_required
def index():
    """Render the administrator dashboard using live database statistics."""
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
    return render_template(
        "dashboard/index.html",
        stats=stats,
        recent_sessions=recent_sessions,
        settings=settings_summary,
    )


@dashboard_bp.route("/attendance-workspace")
@login_required
def attendance_workspace():
    """Legacy redirect to the Stage 9 attendance dashboard."""
    return redirect(url_for("attendance.index"))
