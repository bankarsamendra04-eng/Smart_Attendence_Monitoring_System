"""REST API endpoints for attendance analytics, reports, and Excel downloads."""

from datetime import date
import re

from flask import g, jsonify, request, send_file

from app.api import api_bp
from app.api.auth import api_auth_required
from app.extensions import db
from app.models.academic import ClassRoom, Subject
from app.models.attendance import ClassSession
from app.models.student import Student
from app.services.excel_export_service import ExcelExportService
from app.services.report_service import ReportService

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


def _filter_options():
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    students = Student.query.filter_by(is_active=True).order_by(Student.roll_number.asc()).all()
    return {
        "classes": [{"id": c.id, "class_code": c.class_code, "class_name": c.class_name} for c in classes],
        "subjects": [{"id": s.id, "subject_code": s.subject_code, "subject_name": s.subject_name} for s in subjects],
        "students": [{"id": st.id, "roll_number": st.roll_number, "full_name": st.full_name} for st in students],
    }


@api_bp.route("/reports/analytics", methods=["GET"])
@api_auth_required
def api_analytics_dashboard():
    f = _parse_common_filters()
    summary = ReportService.get_analytics_summary(
        class_id=f["class_id"],
        subject_id=f["subject_id"],
        student_id=f["student_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    opts = _filter_options()
    return (
        jsonify(
            {
                "ok": True,
                "warnings": f["errors"],
                "summary": {
                    **summary,
                    "low_attendance_students": [
                        {
                            "student_id": row["student"].id,
                            "roll_number": row["student"].roll_number,
                            "full_name": row["student"].full_name,
                            "class_code": row["class_code"],
                            "eligible_sessions": row["eligible_sessions"],
                            "present": row["present"],
                            "late": row["late"],
                            "absent": row["absent"],
                            "percentage": row["percentage"],
                        }
                        for row in summary.get("low_attendance_students", [])
                    ],
                },
                "filters": {
                    "class_id": f["class_id"],
                    "subject_id": f["subject_id"],
                    "student_id": f["student_id"],
                    "date_from": f["date_from"].isoformat() if f["date_from"] else None,
                    "date_to": f["date_to"].isoformat() if f["date_to"] else None,
                },
                **opts,
            }
        ),
        200,
    )


@api_bp.route("/reports/classes", methods=["GET"])
@api_auth_required
def api_class_report():
    f = _parse_common_filters()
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
    opts = _filter_options()

    return (
        jsonify(
            {
                "ok": True,
                "warnings": f["errors"],
                "rows": [
                    {
                        "student_id": r["student"].id,
                        "roll_number": r["student"].roll_number,
                        "full_name": r["student"].full_name,
                        "class_code": r["class_code"],
                        "eligible_sessions": r["eligible_sessions"],
                        "present": r["present"],
                        "late": r["late"],
                        "absent": r["absent"],
                        "percentage": r["percentage"],
                        "warning_status": r["warning_status"],
                        "threshold": r["threshold"],
                    }
                    for r in rows
                ],
                "total_rows": total,
                "page": page,
                "total_pages": total_pages,
                "classes": opts["classes"],
                "subjects": opts["subjects"],
            }
        ),
        200,
    )


@api_bp.route("/reports/students", methods=["GET"])
@api_auth_required
def api_report_student_list():
    q = request.args.get("q", "").strip()
    class_id, _ = _parse_optional_int(request.args.get("class_id"))
    query = Student.query.filter_by(is_active=True)
    if class_id is not None:
        query = query.filter(Student.class_id == class_id)
    if q:
        like = f"%{q}%"
        query = query.filter((Student.roll_number.ilike(like)) | (Student.full_name.ilike(like)))
    students = query.order_by(Student.roll_number.asc()).all()
    opts = _filter_options()
    return (
        jsonify(
            {
                "ok": True,
                "students": [
                    {
                        "id": st.id,
                        "roll_number": st.roll_number,
                        "full_name": st.full_name,
                        "class_code": st.classroom.class_code if st.classroom else None,
                    }
                    for st in students
                ],
                "classes": opts["classes"],
            }
        ),
        200,
    )


@api_bp.route("/reports/students/<int:student_id>", methods=["GET"])
@api_auth_required
def api_student_history(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    f = _parse_common_filters()
    history_data = ReportService.get_student_history(
        student=student,
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    opts = _filter_options()
    return (
        jsonify(
            {
                "ok": True,
                "warnings": f["errors"],
                "data": {
                    "student": {
                        "id": student.id,
                        "roll_number": student.roll_number,
                        "full_name": student.full_name,
                        "class_code": student.classroom.class_code if student.classroom else None,
                        "department": student.classroom.department if student.classroom else None,
                    },
                    "eligible_sessions": history_data["eligible_sessions"],
                    "present": history_data["present"],
                    "late": history_data["late"],
                    "absent": history_data["absent"],
                    "percentage": history_data["percentage"],
                    "warning_status": history_data["warning_status"],
                    "threshold": history_data["threshold"],
                    "history": history_data["history"],
                },
                "subjects": opts["subjects"],
            }
        ),
        200,
    )


@api_bp.route("/reports/monthly", methods=["GET"])
@api_auth_required
def api_monthly_report():
    month_str = request.args.get("month", "").strip() or date.today().strftime("%Y-%m")
    warnings = []
    if not _MONTH_RE.match(month_str):
        warnings.append("Invalid month format (expected YYYY-MM).")
        month_str = date.today().strftime("%Y-%m")

    f = _parse_common_filters()
    rows = ReportService.get_monthly_report_rows(
        month_str=month_str,
        class_id=f["class_id"],
        subject_id=f["subject_id"],
    )
    opts = _filter_options()
    return (
        jsonify(
            {
                "ok": True,
                "warnings": warnings + f["errors"],
                "month_str": month_str,
                "rows": rows,
                "classes": opts["classes"],
                "subjects": opts["subjects"],
            }
        ),
        200,
    )


@api_bp.route("/reports/export/session/<int:session_id>", methods=["GET"])
@api_auth_required
def api_export_session(session_id: int):
    session = db.session.get(ClassSession, session_id)
    if not session:
        return jsonify({"ok": False, "error": "Session not found."}), 404
    if session.admin_id != g.current_admin.id:
        return jsonify({"ok": False, "error": "Unauthorized attendance session."}), 403
    buf, fname_or_err = ExcelExportService.export_session_report(session)
    if buf is None:
        return jsonify({"ok": False, "error": fname_or_err}), 400
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@api_bp.route("/reports/export/class", methods=["GET"])
@api_auth_required
def api_export_class():
    f = _parse_common_filters()
    if f["errors"]:
        return jsonify({"ok": False, "error": f["errors"][0]}), 400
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
        return jsonify({"ok": False, "error": fname_or_err}), 400
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@api_bp.route("/reports/export/student/<int:student_id>", methods=["GET"])
@api_auth_required
def api_export_student(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    f = _parse_common_filters()
    if f["errors"]:
        return jsonify({"ok": False, "error": f["errors"][0]}), 400
    history_data = ReportService.get_student_history(
        student=student,
        subject_id=f["subject_id"],
        date_from=f["date_from"],
        date_to=f["date_to"],
    )
    buf, fname_or_err = ExcelExportService.export_student_history(student, history_data)
    if buf is None:
        return jsonify({"ok": False, "error": fname_or_err}), 400
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@api_bp.route("/reports/export/monthly", methods=["GET"])
@api_auth_required
def api_export_monthly():
    month_str = request.args.get("month", "").strip() or date.today().strftime("%Y-%m")
    if not _MONTH_RE.match(month_str):
        return jsonify({"ok": False, "error": "Invalid month format (expected YYYY-MM)."}), 400
    f = _parse_common_filters()
    rows = ReportService.get_monthly_report_rows(
        month_str=month_str,
        class_id=f["class_id"],
        subject_id=f["subject_id"],
    )
    buf, fname_or_err = ExcelExportService.export_monthly_report(month_str, rows)
    if buf is None:
        return jsonify({"ok": False, "error": fname_or_err}), 400
    return send_file(
        buf,
        as_attachment=True,
        download_name=fname_or_err,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
