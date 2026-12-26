"""Pytest suite for Stage 10: Analytics, percentages, warnings, and Excel exports."""

from datetime import date, datetime, timedelta, timezone
import io

from openpyxl import load_workbook

from app.extensions import db
from app.models import ClassRoom, ClassSession, ClassSubject, Student, Subject
from app.services.attendance_service import AttendanceService
from app.services.excel_export_service import sanitize_excel_cell
from app.services.report_service import ReportService


def _login(client, username="admin", password="StrongPass123!"):
    client.post(
        "/auth/login",
        data={"username": username, "password": password},
        follow_redirects=True,
    )


def _seed_reports_data(admin_id: int):
    c1 = ClassRoom(class_code="IT-10A", class_name="IT 10A", department="IT")
    c2 = ClassRoom(class_code="IT-10B", class_name="IT 10B", department="IT")
    sub1 = Subject(subject_code="IT101", subject_name="Python", department="IT")
    sub2 = Subject(subject_code="IT102", subject_name="Databases", department="IT")
    db.session.add_all([c1, c2, sub1, sub2])
    db.session.flush()
    db.session.add_all([
        ClassSubject(class_id=c1.id, subject_id=sub1.id),
        ClassSubject(class_id=c1.id, subject_id=sub2.id),
        ClassSubject(class_id=c2.id, subject_id=sub1.id),
    ])

    # Student 1: will get 1 PRESENT + 1 LATE = 100% (2/2)
    s1 = Student(roll_number="2026R1", full_name="Aarav Good", class_id=c1.id, consent_given=True)
    # Student 2: will get 1 PRESENT + 1 ABSENT = 50% (1/2 -> LOW < 75%)
    s2 = Student(roll_number="2026R2", full_name="=SUM(1,1) Malicious", class_id=c1.id, consent_given=True)
    # Student 3: in class c2 with 0 finalized sessions -> NO_HISTORY
    s3 = Student(roll_number="2026R3", full_name="Kiran NoHistory", class_id=c2.id, consent_given=True)
    db.session.add_all([s1, s2, s3])
    db.session.commit()

    # Session 1 (finalized, 2026-12-10)
    t1 = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    sess1, _ = AttendanceService.create_session(c1.id, sub1.id, admin_id)
    AttendanceService.start_session(sess1.id, admin_id, now=t1)
    AttendanceService.record_auto_attendance(sess1.id, s1.id, 0.9, admin_id, now=t1 + timedelta(minutes=5))
    AttendanceService.record_auto_attendance(sess1.id, s2.id, 0.9, admin_id, now=t1 + timedelta(minutes=5))
    AttendanceService.finalize_session(sess1.id, admin_id, now=t1 + timedelta(minutes=30))

    # Session 2 (finalized, 2026-12-20)
    t2 = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
    sess2, _ = AttendanceService.create_session(c1.id, sub2.id, admin_id)
    AttendanceService.start_session(sess2.id, admin_id, now=t2)
    AttendanceService.record_auto_attendance(sess2.id, s1.id, 0.9, admin_id, now=t2 + timedelta(minutes=20))  # LATE
    # s2 not marked -> becomes ABSENT on finalize
    AttendanceService.finalize_session(sess2.id, admin_id, now=t2 + timedelta(minutes=30))

    # Session 3 (ACTIVE, unfinalized -> MUST BE EXCLUDED from analytics!)
    sess3, _ = AttendanceService.create_session(c1.id, sub1.id, admin_id)
    AttendanceService.start_session(sess3.id, admin_id, now=t2 + timedelta(hours=2))
    AttendanceService.record_auto_attendance(sess3.id, s2.id, 0.9, admin_id, now=t2 + timedelta(hours=2))

    return c1, c2, sub1, sub2, s1, s2, s3, sess1, sess2, sess3


def test_analytics_excludes_unfinalized_and_calculates_correctly(app, admin_user):
    """Verify finalized-only counts, percentages, date/class/subject filters, and zero handling."""
    # Zero finalized sessions
    empty = ReportService.get_analytics_summary()
    assert empty["total_finalized_sessions"] == 0
    assert empty["overall_percentage"] == 0.0

    c1, c2, sub1, sub2, s1, s2, s3, *_ = _seed_reports_data(admin_user.id)

    summary = ReportService.get_analytics_summary()
    # Only sess1 & sess2 are finalized (sess3 is ACTIVE and excluded)
    assert summary["total_finalized_sessions"] == 2
    assert summary["present_count"] == 2
    assert summary["late_count"] == 1
    assert summary["absent_count"] == 1
    assert summary["overall_percentage"] == 75.0  # (2 + 1) / 4 * 100
    assert summary["low_attendance_count"] == 1  # s2 at 50%

    # Subject filter (sub1 only -> sess1: both s1 & s2 PRESENT -> 100%)
    sub1_sum = ReportService.get_analytics_summary(subject_id=sub1.id)
    assert sub1_sum["total_finalized_sessions"] == 1
    assert sub1_sum["overall_percentage"] == 100.0

    # Date filter (2026-12-15 to 2026-12-31 -> sess2 only)
    date_sum = ReportService.get_analytics_summary(
        date_from=date(2026, 12, 15), date_to=date(2026, 12, 31)
    )
    assert date_sum["total_finalized_sessions"] == 1
    assert date_sum["late_count"] == 1 and date_sum["absent_count"] == 1

    # Class filter for c2 -> 0 finalized sessions
    c2_sum = ReportService.get_analytics_summary(class_id=c2.id)
    assert c2_sum["total_finalized_sessions"] == 0


def test_class_report_student_history_and_low_attendance_distinction(app, admin_user):
    """Verify class roster, student history, and NO_HISTORY vs LOW warning distinction."""
    c1, _, _, _, s1, s2, s3, *_ = _seed_reports_data(admin_user.id)

    rows = ReportService.get_class_report_rows()
    by_roll = {r["student"].roll_number: r for r in rows}

    assert by_roll["2026R1"]["percentage"] == 100.0
    assert by_roll["2026R1"]["warning_status"] == "OK"

    assert by_roll["2026R2"]["percentage"] == 50.0
    assert by_roll["2026R2"]["warning_status"] == "LOW"

    # Student with 0 finalized sessions is NO_HISTORY, NOT LOW
    assert by_roll["2026R3"]["eligible_sessions"] == 0
    assert by_roll["2026R3"]["warning_status"] == "NO_HISTORY"

    hist = ReportService.get_student_history(s2)
    assert hist["eligible_sessions"] == 2
    assert hist["present"] == 1 and hist["absent"] == 1
    assert hist["percentage"] == 50.0


def test_excel_exports_formula_injection_and_auth(client, app, admin_user):
    """Verify all 4 Excel exports, formula escaping, workbook contents, and auth guards."""
    for path in (
        "/reports/",
        "/reports/classes",
        "/reports/students",
        "/reports/monthly",
        "/reports/export/class",
        "/reports/export/monthly",
    ):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]

    assert sanitize_excel_cell("=CMD()") == "'=CMD()"
    assert sanitize_excel_cell("+1+1") == "'+1+1"
    assert sanitize_excel_cell("-1") == "'-1"
    assert sanitize_excel_cell("@SUM") == "'@SUM"

    c1, _, sub1, _, s1, s2, _, sess1, _, _ = _seed_reports_data(admin_user.id)
    _login(client)

    # 1. Session Excel export
    r_sess = client.get(f"/reports/export/session/{sess1.id}")
    assert r_sess.status_code == 200
    assert "spreadsheetml" in r_sess.content_type
    wb_sess = load_workbook(io.BytesIO(r_sess.data))
    ws_sess = wb_sess["Session Attendance"]
    assert ws_sess.cell(4, 1).value == "Enrollment No."
    # Verify formula injection escaped for s2 ("=SUM(1,1) Malicious")
    names = [ws_sess.cell(r, 2).value for r in range(5, ws_sess.max_row + 1)]
    assert "'=SUM(1,1) Malicious" in names

    # 2. Class Excel export
    r_cls = client.get(f"/reports/export/class?class_id={c1.id}")
    assert r_cls.status_code == 200
    wb_cls = load_workbook(io.BytesIO(r_cls.data))
    assert "Class Attendance" in wb_cls.sheetnames

    # 3. Student History Excel export
    r_stu = client.get(f"/reports/export/student/{s1.id}")
    assert r_stu.status_code == 200
    wb_stu = load_workbook(io.BytesIO(r_stu.data))
    assert "Student Summary" in wb_stu.sheetnames
    assert "Session History" in wb_stu.sheetnames

    # 4. Monthly Excel export
    r_mon = client.get("/reports/export/monthly?month=2026-12")
    assert r_mon.status_code == 200
    wb_mon = load_workbook(io.BytesIO(r_mon.data))
    assert "Monthly Report" in wb_mon.sheetnames

    # Empty monthly export redirects with warning instead of crashing
    r_empty = client.get("/reports/export/monthly?month=2025-01", follow_redirects=True)
    assert r_empty.status_code == 200
    assert b"No finalized attendance records" in r_empty.data

    # Invalid filter handling on analytics
    r_bad = client.get("/reports/?date_from=2026-12-30&date_to=2026-12-01")
    assert r_bad.status_code == 200
    assert b"Start date cannot be after end date" in r_bad.data
