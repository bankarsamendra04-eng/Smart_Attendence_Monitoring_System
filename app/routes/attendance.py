"""Attendance session management, live attendance, manual correction, and finalization routes."""

import uuid

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.academic import ClassRoom, ClassSubject, Subject
from app.models.attendance import AttendanceAuditLog, ClassSession
from app.services.attendance_service import AttendanceService

attendance_bp = Blueprint("attendance", __name__, url_prefix="/attendance")


@attendance_bp.route("/")
@login_required
def index():
    """Attendance dashboard, session creation form, and session history."""
    class_id_filter = request.args.get("class_id", "").strip()
    subject_id_filter = request.args.get("subject_id", "").strip()

    query = ClassSession.query
    if class_id_filter.isdigit():
        query = query.filter(ClassSession.class_id == int(class_id_filter))
    if subject_id_filter.isdigit():
        query = query.filter(ClassSession.subject_id == int(subject_id_filter))

    sessions = query.order_by(ClassSession.created_at.desc()).all()
    session_rows = [
        {"session": s, "summary": AttendanceService.get_session_summary(s)}
        for s in sessions
    ]

    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    assignments = ClassSubject.query.all()
    class_subjects_map: dict[int, list[dict]] = {}
    for link in assignments:
        if link.subject and link.subject.is_active:
            class_subjects_map.setdefault(link.class_id, []).append(
                {
                    "id": link.subject.id,
                    "code": link.subject.subject_code,
                    "name": link.subject.subject_name,
                }
            )

    return render_template(
        "attendance/index.html",
        session_rows=session_rows,
        classes=classes,
        subjects=subjects,
        class_subjects_map=class_subjects_map,
        selected_class_id=class_id_filter,
        selected_subject_id=subject_id_filter,
        default_late_minutes=current_app.config["LATE_THRESHOLD_MINUTES"],
    )


@attendance_bp.route("/sessions/create", methods=["POST"])
@login_required
def create_session():
    """Create a new attendance session in CREATED state."""
    class_id_raw = request.form.get("class_id", "").strip()
    subject_id_raw = request.form.get("subject_id", "").strip()
    late_raw = request.form.get("late_threshold_minutes", "").strip()

    if not class_id_raw.isdigit() or not subject_id_raw.isdigit():
        flash("Please select both a valid class and an assigned subject.", "danger")
        return redirect(url_for("attendance.index"))

    late_minutes = None
    if late_raw:
        try:
            late_minutes = int(late_raw)
        except ValueError:
            flash("Late threshold must be a whole number of minutes.", "danger")
            return redirect(url_for("attendance.index"))

    session, err = AttendanceService.create_session(
        class_id=int(class_id_raw),
        subject_id=int(subject_id_raw),
        admin_id=current_user.id,
        late_threshold_minutes=late_minutes,
    )
    if err:
        flash(err, "danger")
        return redirect(url_for("attendance.index"))

    flash(
        f"Session #{session.id} created for {session.classroom.class_code} — "
        f"{session.subject.subject_code}. Click 'Start Session' to begin.",
        "success",
    )
    return redirect(url_for("attendance.session_detail", session_id=session.id))


@attendance_bp.route("/sessions/<int:session_id>")
@login_required
def session_detail(session_id: int):
    """Display session details, live attendance monitor, roster, corrections, and audit trail."""
    session = db.get_or_404(ClassSession, session_id)
    if session.admin_id != current_user.id:
        abort(403)
    q = request.args.get("q", "").strip()

    summary = AttendanceService.get_session_summary(session)
    roster_rows = AttendanceService.get_session_roster_rows(session, query_text=q)
    audit_logs = (
        AttendanceAuditLog.query.filter_by(session_id=session.id)
        .order_by(AttendanceAuditLog.changed_at.desc())
        .all()
    )

    live_session_id = uuid.uuid4().hex
    return render_template(
        "attendance/session_detail.html",
        session=session,
        summary=summary,
        roster_rows=roster_rows,
        audit_logs=audit_logs,
        q=q,
        live_session_id=live_session_id,
        threshold=current_app.config["RECOGNITION_COSINE_THRESHOLD"],
        margin=current_app.config["RECOGNITION_AMBIGUITY_MARGIN"],
        confirm_hits=current_app.config["RECOGNITION_CONFIRM_HITS"],
        confirm_window=current_app.config["RECOGNITION_CONFIRM_WINDOW"],
        frame_interval_ms=current_app.config["LIVE_FRAME_INTERVAL_MS"],
        max_frame_dim=current_app.config["LIVE_MAX_FRAME_DIM"],
    )


@attendance_bp.route("/sessions/<int:session_id>/start", methods=["POST"])
@login_required
def start_session(session_id: int):
    """Transition a CREATED session to ACTIVE."""
    session, err = AttendanceService.start_session(session_id, current_user.id)
    if err:
        flash(err, "danger")
    else:
        flash(f"Session #{session.id} is now ACTIVE.", "success")
    return redirect(url_for("attendance.session_detail", session_id=session_id))


@attendance_bp.route("/sessions/<int:session_id>/manual-correct", methods=["POST"])
@login_required
def manual_correct(session_id: int):
    """Manually mark or correct a student's attendance with an audit reason."""
    student_id_raw = request.form.get("student_id", "").strip()
    new_status = request.form.get("status", "").strip()
    reason = request.form.get("reason", "").strip()

    if not student_id_raw.isdigit():
        flash("Invalid student selection.", "danger")
        return redirect(url_for("attendance.session_detail", session_id=session_id))

    record, err = AttendanceService.manual_correct_attendance(
        session_id=session_id,
        student_id=int(student_id_raw),
        new_status=new_status,
        reason=reason,
        admin_id=current_user.id,
    )
    if err:
        flash(err, "danger")
    else:
        flash(
            f"Updated attendance for {record.student.full_name} to {record.status}.",
            "success",
        )
    return redirect(url_for("attendance.session_detail", session_id=session_id))


@attendance_bp.route("/sessions/<int:session_id>/finalize", methods=["POST"])
@login_required
def finalize_session(session_id: int):
    """Finalize an ACTIVE session and mark remaining eligible students ABSENT."""
    live_session_id = request.form.get("live_session_id", "").strip() or None
    result, err = AttendanceService.finalize_session(
        session_id=session_id,
        admin_id=current_user.id,
        live_session_id=live_session_id,
    )
    if err:
        flash(err, "danger")
    else:
        flash(
            f"Session finalized. {result['absent_created']} remaining student(s) marked ABSENT.",
            "info",
        )
    return redirect(url_for("attendance.session_detail", session_id=session_id))
