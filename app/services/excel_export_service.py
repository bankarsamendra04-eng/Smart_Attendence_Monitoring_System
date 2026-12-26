"""Secure in-memory Excel (.xlsx) report generation using OpenPyXL."""

from datetime import date, datetime, timezone
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.models.attendance import AttendanceRecord, ClassSession
from app.models.student import Student
from app.services.attendance_service import AttendanceService
from app.services.report_service import ReportService, format_local_dt

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def sanitize_excel_cell(value):
    """Prevent spreadsheet formula injection by escaping leading formula triggers."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def safe_download_filename(name: str) -> str:
    """Return a sanitized .xlsx filename."""
    cleaned = _SAFE_FILENAME_RE.sub("_", name).strip("_")
    return cleaned or "attendance_report.xlsx"


def _style_worksheet(ws, title: str, subtitle: str, headers: list[str], rows: list[list]):
    """Apply consistent workbook title, header styling, freeze panes, filter, and widths."""
    ws.cell(row=1, column=1, value=sanitize_excel_cell(title)).font = Font(
        bold=True, size=14, color="0F172A"
    )
    ws.cell(row=2, column=1, value=sanitize_excel_cell(subtitle)).font = Font(
        size=10, color="475569"
    )

    header_row = 4
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=sanitize_excel_cell(h))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r_offset, row_vals in enumerate(rows, start=1):
        r_idx = header_row + r_offset
        for c_idx, val in enumerate(row_vals, start=1):
            ws.cell(row=r_idx, column=c_idx, value=sanitize_excel_cell(val))

    last_row = header_row + len(rows)
    last_col = get_column_letter(len(headers))
    ws.freeze_panes = f"A{header_row + 1}"
    ws.auto_filter.ref = f"A{header_row}:{last_col}{max(header_row, last_row)}"

    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = len(str(headers[col_idx - 1]))
        for r_idx in range(header_row + 1, last_row + 1):
            val = ws.cell(row=r_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max_len + 4, 42)


def _to_bytes_io(wb: Workbook) -> io.BytesIO:
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


class ExcelExportService:
    """Generates formatted, formula-safe Excel reports in memory."""

    @staticmethod
    def export_session_report(session: ClassSession) -> tuple[io.BytesIO | None, str]:
        """Export an individual session's attendance roster."""
        roster_rows = AttendanceService.get_session_roster_rows(session)
        if not roster_rows:
            return None, "No student records found for this session."

        wb = Workbook()
        ws = wb.active
        ws.title = "Session Attendance"

        headers = [
            "Enrollment No.",
            "Student Name",
            "Class",
            "Subject",
            "Session Date",
            "Attendance Status",
            "Attendance Timestamp",
            "Attendance Source",
        ]
        data_rows = []
        for item in roster_rows:
            s = item["student"]
            rec: AttendanceRecord | None = item["record"]
            data_rows.append(
                [
                    s.roll_number,
                    s.full_name,
                    session.classroom.class_code,
                    f"{session.subject.subject_code} - {session.subject.subject_name}",
                    session.session_date.isoformat(),
                    rec.status if rec else "PENDING",
                    format_local_dt(rec.marked_at) if rec else "—",
                    rec.marked_by if rec else "—",
                ]
            )

        _style_worksheet(
            ws,
            title=f"Session #{session.id} Attendance Report",
            subtitle=f"Class: {session.classroom.class_code} | Subject: {session.subject.subject_code} | Status: {session.status} | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            headers=headers,
            rows=data_rows,
        )
        fname = safe_download_filename(
            f"session_{session.id}_{session.classroom.class_code}_{session.session_date.isoformat()}.xlsx"
        )
        return _to_bytes_io(wb), fname

    @staticmethod
    def export_class_report(
        rows: list[dict],
        class_label: str = "All_Classes",
        period_label: str = "All Dates",
    ) -> tuple[io.BytesIO | None, str]:
        """Export class-wise attendance statistics."""
        if not rows:
            return None, "No student records match the selected class report filters."

        wb = Workbook()
        ws = wb.active
        ws.title = "Class Attendance"

        headers = [
            "Enrollment No.",
            "Student Name",
            "Class",
            "Eligible Sessions",
            "Present",
            "Late",
            "Absent",
            "Attendance %",
            "Warning Status",
        ]
        data_rows = [
            [
                r["student"].roll_number,
                r["student"].full_name,
                r["class_code"],
                r["eligible_sessions"],
                r["present"],
                r["late"],
                r["absent"],
                f"{r['percentage']:.1f}%",
                "Low Attendance (<75%)"
                if r["warning_status"] == "LOW"
                else ("Insufficient History" if r["warning_status"] == "NO_HISTORY" else "Good Standing"),
            ]
            for r in rows
        ]

        _style_worksheet(
            ws,
            title="Class Attendance Report",
            subtitle=f"Class: {class_label} | Period: {period_label} | Finalized Sessions Only",
            headers=headers,
            rows=data_rows,
        )
        fname = safe_download_filename(f"class_report_{class_label}.xlsx")
        return _to_bytes_io(wb), fname

    @staticmethod
    def export_student_history(student: Student, history_data: dict) -> tuple[io.BytesIO | None, str]:
        """Export an individual student's summary and session-wise history."""
        wb = Workbook()
        ws_sum = wb.active
        ws_sum.title = "Student Summary"

        sum_headers = ["Field", "Value"]
        sum_rows = [
            ["Enrollment No.", student.roll_number],
            ["Full Name", student.full_name],
            ["Class", f"{student.classroom.class_code} - {student.classroom.class_name}"],
            ["Department", student.classroom.department],
            ["Eligible Finalized Sessions", history_data["eligible_sessions"]],
            ["Present Sessions", history_data["present"]],
            ["Late Sessions", history_data["late"]],
            ["Absent Sessions", history_data["absent"]],
            ["Attendance Percentage", f"{history_data['percentage']:.1f}%"],
            ["Warning Status", history_data["warning_status"]],
        ]
        _style_worksheet(
            ws_sum,
            title=f"Student Attendance Summary — {student.roll_number}",
            subtitle=f"Student: {student.full_name} | Threshold: {history_data['threshold']}%",
            headers=sum_headers,
            rows=sum_rows,
        )

        ws_hist = wb.create_sheet("Session History")
        hist_headers = [
            "Session Date",
            "Class",
            "Subject",
            "Attendance Status",
            "Attendance Timestamp",
            "Source",
            "Manually Corrected",
        ]
        hist_rows = [
            [
                h["session_date"],
                h["class_code"],
                f"{h['subject_code']} - {h['subject_name']}",
                h["status"],
                h["marked_at"],
                h["marked_by"],
                "Yes" if h["manually_corrected"] else "No",
            ]
            for h in history_data["history"]
        ]
        _style_worksheet(
            ws_hist,
            title=f"Session-Wise History — {student.roll_number}",
            subtitle=f"Finalized Sessions Count: {len(hist_rows)}",
            headers=hist_headers,
            rows=hist_rows,
        )

        fname = safe_download_filename(f"student_{student.roll_number}_history.xlsx")
        return _to_bytes_io(wb), fname

    @staticmethod
    def export_monthly_report(month_str: str, rows: list[dict]) -> tuple[io.BytesIO | None, str]:
        """Export monthly attendance summary across classes/subjects."""
        if not rows:
            return None, f"No finalized attendance records found for {month_str}."

        wb = Workbook()
        ws = wb.active
        ws.title = "Monthly Report"

        headers = [
            "Reporting Month",
            "Class",
            "Subject",
            "Enrollment No.",
            "Student Name",
            "Present",
            "Late",
            "Absent",
            "Attendance %",
        ]
        data_rows = [
            [
                r["month"],
                r["class_code"],
                f"{r['subject_code']} - {r['subject_name']}",
                r["roll_number"],
                r["full_name"],
                r["present"],
                r["late"],
                r["absent"],
                f"{r['percentage']:.1f}%",
            ]
            for r in rows
        ]

        _style_worksheet(
            ws,
            title=f"Monthly Attendance Report — {month_str}",
            subtitle="Finalized Sessions Only",
            headers=headers,
            rows=data_rows,
        )
        fname = safe_download_filename(f"monthly_attendance_{month_str}.xlsx")
        return _to_bytes_io(wb), fname
