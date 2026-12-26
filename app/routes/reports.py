"""Authenticated administrator routes for attendance analytics, reports, and Excel exports."""

from datetime import date
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.academic import ClassRoom, Subject
from app.models.attendance import ClassSession
from app.models.student import Student
from app.services.excel_export_service import ExcelExportService
from app.services.report_service import ReportService

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")
_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _parse_optional_int(raw: str | None) -> tuple[int | None, bool]:
    val = (raw or "").strip()
    if not val:
        return None, True
    if val.isdigit():
        return int(val), True
    return None, False


def _parse_optional_date(raw: str | None) -> tuple[date | None, bool]:
    val = (raw or "").strip()
    if not val:
        return None, True
    try:
        return date.fromisoformat(val), True
    except ValueError:
        return None, False


def _parse_common_filters():
    class_id, ok_c = _parse_optional_int(request.args.get("class_id"))
    subject_id, ok_s = _parse_optional_int(request.args.get("subject_id"))
    student_id, ok_st = _parse_optional_int(request.args.get("student_id"))
    date_from, ok_df = _parse_optional_date(request.args.get("date_from"))
    date_to, ok_dt = _parse_optional_date(request.args.get("date_to"))

    errors = []
    if not ok_c:
        errors.append("Invalid class filter.")
    if not ok_s:
        errors.append("Invalid subject filter.")
    if not ok_st:
        errors.append("Invalid student filter.")
    if not ok_df or not ok_dt:
        errors.append("Invalid date format (expected YYYY-MM-DD).")
    if date_from and date_to and date_from > date_to:
        errors.append("Start date cannot be after end date.")
        date_from, date_to = None, None

    return {
        "class_id": class_id,
        "subject_id": subject_id,
        "student_id": student_id,
        "date_from": date_from,
        "date_to": date_to,
        "errors": errors,
    }


@reports_bp.route("/")
@login_required
def analytics_dashboard():
    """Render the finalized-session attendance analytics dashboard."""
    f = _parse_common_filters()
    for err in f["errors"]:
        flash(err, "warning")

    summary = ReportService.get_analytics_summary(
        class_id=f["class_id"],
        subject_id=f["subject_id"],
        student_id=f["student_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    students = Student.query.filter_by(is_active=True).order_by(Student.roll_number.asc()).all()

    return render_template(
        "reports/analytics.html",
        summary=summary,
        classes=classes,
        subjects=subjects,
        students=students,
        filters=f,
    )


@reports_bp.route("/classes")
@login_required
def class_report():
    """Render the paginated class-wise attendance report."""
    f = _parse_common_filters()
    for err in f["errors"]:
        flash(err, "warning")

    q = request.args.get("q", "").strip()
    warning_filter = request.args.get("warning", "all").strip().lower()
    page_raw = request.args.get("page", "1").strip()
    page = int(page_raw) if page_raw.isdigit() and int(page_raw) >= 1 else 1
    per_page = 25

    all_rows = ReportService.get_class_report_rows(
        class_id=f["class_id"],
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
        q=q,
        warning_filter=warning_filter,
    )
    total = len(all_rows)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    start_idx = (page - 1) * per_page
    rows = all_rows[start_idx : start_idx + per_page]

    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()

    return render_template(
        "reports/class_report.html",
        rows=rows,
        total_rows=total,
        page=page,
        total_pages=total_pages,
        classes=classes,
        subjects=subjects,
        filters=f,
        q=q,
        warning_filter=warning_filter,
    )


@reports_bp.route("/students")
@login_required
def student_list():
    """List active students to open their individual attendance history."""
    q = request.args.get("q", "").strip()
    class_id, _ = _parse_optional_int(request.args.get("class_id"))
    query = Student.query.filter_by(is_active=True)
    if class_id is not None:
        query = query.filter(Student.class_id == class_id)
    if q:
        like = f"%{q}%"
        query = query.filter((Student.roll_number.ilike(like)) | (Student.full_name.ilike(like)))
    students = query.order_by(Student.roll_number.asc()).all()
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    return render_template(
        "reports/student_list.html",
        students=students,
        classes=classes,
        q=q,
        selected_class_id=class_id,
    )


@reports_bp.route("/students/<int:student_id>")
@login_required
def student_history(student_id: int):
    """Display an individual student's finalized-session attendance history."""
    student = db.get_or_404(Student, student_id)
    f = _parse_common_filters()
    for err in f["errors"]:
        flash(err, "warning")

    history_data = ReportService.get_student_history(
        student=student,
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    return render_template(
        "reports/student_history.html",
        data=history_data,
        subjects=subjects,
        filters=f,
    )


@reports_bp.route("/monthly")
@login_required
def monthly_report():
    """Display monthly attendance summary across classes and subjects."""
    month_str = request.args.get("month", "").strip() or date.today().strftime("%Y-%m")
    if not _MONTH_RE.match(month_str):
        flash("Invalid month format (expected YYYY-MM).", "danger")
        month_str = date.today().strftime("%Y-%m")

    f = _parse_common_filters()
    rows = ReportService.get_monthly_report_rows(
        month_str=month_str,
        class_id=f["class_id"],
        subject_id=f["subject_id"],
    )
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()

    return render_template(
        "reports/monthly.html",
        rows=rows,
        month_str=month_str,
        classes=classes,
        subjects=subjects,
        filters=f,
    )


@reports_bp.route("/export/session/<int:session_id>")
@login_required
def export_session(session_id: int):
    """Download an individual session's Excel report."""
    session = db.get_or_404(ClassSession, session_id)
    if session.admin_id != current_user.id:
        abort(403)
    buf, fname_or_err = ExcelExportService.export_session_report(session)
    if buf is None:
        flash(fname_or_err, "warning")
        return redirect(url_for("attendance.session_detail", session_id=session.id))
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@reports_bp.route("/export/class")
@login_required
def export_class():
    """Download class attendance report as Excel."""
    f = _parse_common_filters()
    if f["errors"]:
        flash(f["errors"][0], "danger")
        return redirect(url_for("reports.class_report"))

    q = request.args.get("q", "").strip()
    warning_filter = request.args.get("warning", "all").strip().lower()
    rows = ReportService.get_class_report_rows(
        class_id=f["class_id"],
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
        q=q,
        warning_filter=warning_filter,
    )
    cls_label = "All_Classes"
    if f["class_id"]:
        c = db.session.get(ClassRoom, f["class_id"])
        if c:
            cls_label = c.class_code
    period = f"{f['date_from'] or 'Start'} to {f['date_to'] or 'Present'}"

    buf, fname_or_err = ExcelExportService.export_class_report(
        rows, class_label=cls_label, period_label=period
    )
    if buf is None:
        flash(fname_or_err, "warning")
        return redirect(url_for("reports.class_report"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@reports_bp.route("/export/student/<int:student_id>")
@login_required
def export_student(student_id: int):
    """Download an individual student's attendance history as Excel."""
    student = db.get_or_404(Student, student_id)
    f = _parse_common_filters()
    if f["errors"]:
        flash(f["errors"][0], "danger")
        return redirect(url_for("reports.student_history", student_id=student.id))

    history_data = ReportService.get_student_history(
        student=student,
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    buf, fname_or_err = ExcelExportService.export_student_history(student, history_data)
    if buf is None:
        flash(fname_or_err, "warning")
        return redirect(url_for("reports.student_history", student_id=student.id))
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@reports_bp.route("/export/monthly")
@login_required
def export_monthly():
    """Download monthly attendance summary as Excel."""
    month_str = request.args.get("month", "").strip() or date.today().strftime("%Y-%m")
    if not _MONTH_RE.match(month_str):
        flash("Invalid month format (expected YYYY-MM).", "danger")
        return redirect(url_for("reports.monthly_report"))

    f = _parse_common_filters()
    rows = ReportService.get_monthly_report_rows(
        month_str=month_str,
        class_id=f["class_id"],
        subject_id=f["subject_id"],
    )
    buf, fname_or_err = ExcelExportService.export_monthly_report(month_str, rows)
    if buf is None:
        flash(fname_or_err, "warning")
        return redirect(url_for("reports.monthly_report", month=month_str))
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
