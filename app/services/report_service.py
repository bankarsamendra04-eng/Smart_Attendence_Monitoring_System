"""Analytics, class reports, student history, and low-attendance calculation service."""

from collections import defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app
from sqlalchemy.orm import joinedload

from app.models.academic import ClassRoom, Subject
from app.models.attendance import AttendanceRecord, ClassSession
from app.models.student import Student


def _get_app_tz():
    tz_name = current_app.config.get("APP_TIMEZONE", "UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def format_local_dt(dt: datetime | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """Format a UTC datetime in the configured application timezone."""
    if dt is None:
        return "—"
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return aware.astimezone(_get_app_tz()).strftime(fmt)


def compute_attendance_percentage(present: int, late: int, eligible_sessions: int) -> float:
    """Canonical formula: (Present + Late) / Eligible Finalized Sessions * 100."""
    if eligible_sessions <= 0:
        return 0.0
    return round(((present + late) / eligible_sessions) * 100.0, 1)


def classify_warning(eligible_sessions: int, percentage: float, threshold: float) -> str:
    """Distinguish insufficient history from genuine below-threshold attendance."""
    if eligible_sessions <= 0:
        return "NO_HISTORY"
    if percentage < threshold:
        return "LOW"
    return "OK"


class ReportService:
    """Provides database-driven finalized attendance analytics and reports."""

    @staticmethod
    def _finalized_sessions_query(
        class_id: int | None = None,
        subject_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ):
        q = ClassSession.query.options(
            joinedload(ClassSession.classroom),
            joinedload(ClassSession.subject),
        ).filter(ClassSession.status == "FINALIZED")

        if class_id is not None:
            q = q.filter(ClassSession.class_id == class_id)
        if subject_id is not None:
            q = q.filter(ClassSession.subject_id == subject_id)
        if date_from is not None:
            q = q.filter(ClassSession.session_date >= date_from)
        if date_to is not None:
            q = q.filter(ClassSession.session_date <= date_to)
        return q

    @classmethod
    def get_analytics_summary(
        cls,
        class_id: int | None = None,
        subject_id: int | None = None,
        student_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        """Compute analytics dashboard KPIs and chart series from finalized sessions."""
        threshold = float(current_app.config.get("LOW_ATTENDANCE_THRESHOLD", 75.0))
        sessions = cls._finalized_sessions_query(
            class_id=class_id, subject_id=subject_id, date_from=date_from, date_to=date_to
        ).all()
        session_ids = [s.id for s in sessions]

        records_q = AttendanceRecord.query.options(
            joinedload(AttendanceRecord.session).joinedload(ClassSession.classroom),
            joinedload(AttendanceRecord.session).joinedload(ClassSession.subject),
        )
        if session_ids:
            records_q = records_q.filter(AttendanceRecord.session_id.in_(session_ids))
            if student_id is not None:
                records_q = records_q.filter(AttendanceRecord.student_id == student_id)
            records = records_q.all()
        else:
            records = []

        present = sum(1 for r in records if r.status.upper() == "PRESENT")
        late = sum(1 for r in records if r.status.upper() == "LATE")
        absent = sum(1 for r in records if r.status.upper() == "ABSENT")
        total_records = len(records)
        overall_pct = compute_attendance_percentage(present, late, present + late + absent)

        # Class-wise, Subject-wise, and Monthly aggregations
        by_class = defaultdict(lambda: {"label": "", "present": 0, "late": 0, "absent": 0})
        by_subject = defaultdict(lambda: {"label": "", "present": 0, "late": 0, "absent": 0})
        by_month = defaultdict(lambda: {"present": 0, "late": 0, "absent": 0})

        for r in records:
            st = r.status.upper()
            if st not in {"PRESENT", "LATE", "ABSENT"}:
                continue
            key_map = {"PRESENT": "present", "LATE": "late", "ABSENT": "absent"}[st]
            sess = r.session
            by_class[sess.class_id]["label"] = sess.classroom.class_code
            by_class[sess.class_id][key_map] += 1

            by_subject[sess.subject_id]["label"] = sess.subject.subject_code
            by_subject[sess.subject_id][key_map] += 1

            m_key = sess.session_date.strftime("%Y-%m")
            by_month[m_key][key_map] += 1

        class_chart = [
            {
                "label": v["label"],
                "percentage": compute_attendance_percentage(
                    v["present"], v["late"], v["present"] + v["late"] + v["absent"]
                ),
            }
            for v in by_class.values()
        ]
        subject_chart = [
            {
                "label": v["label"],
                "percentage": compute_attendance_percentage(
                    v["present"], v["late"], v["present"] + v["late"] + v["absent"]
                ),
            }
            for v in by_subject.values()
        ]
        monthly_chart = [
            {
                "month": m,
                "present": by_month[m]["present"],
                "late": by_month[m]["late"],
                "absent": by_month[m]["absent"],
                "percentage": compute_attendance_percentage(
                    by_month[m]["present"],
                    by_month[m]["late"],
                    by_month[m]["present"] + by_month[m]["late"] + by_month[m]["absent"],
                ),
            }
            for m in sorted(by_month.keys())
        ]

        # Low-attendance student summary using the exact same filters
        class_rows = cls.get_class_report_rows(
            class_id=class_id,
            subject_id=subject_id,
            student_id=student_id,
            date_from=date_from,
            date_to=date_to,
        )
        low_students = [r for r in class_rows if r["warning_status"] == "LOW"]

        return {
            "total_finalized_sessions": len(sessions),
            "total_records": total_records,
            "present_count": present,
            "late_count": late,
            "absent_count": absent,
            "overall_percentage": overall_pct,
            "active_classes": ClassRoom.query.filter_by(is_active=True).count(),
            "active_students": Student.query.filter_by(is_active=True).count(),
            "low_attendance_count": len(low_students),
            "low_students": low_students,
            "threshold": threshold,
            "class_chart": class_chart,
            "subject_chart": subject_chart,
            "monthly_chart": monthly_chart,
        }

    @classmethod
    def get_class_report_rows(
        cls,
        class_id: int | None = None,
        subject_id: int | None = None,
        student_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        q: str = "",
        warning_filter: str = "all",
    ) -> list[dict]:
        """Compute per-student attendance statistics for finalized sessions."""
        threshold = float(current_app.config.get("LOW_ATTENDANCE_THRESHOLD", 75.0))

        students_q = Student.query.options(joinedload(Student.classroom)).filter(
            Student.is_active.is_(True)
        )
        if class_id is not None:
            students_q = students_q.filter(Student.class_id == class_id)
        if student_id is not None:
            students_q = students_q.filter(Student.id == student_id)
        if q:
            like = f"%{q.strip()}%"
            students_q = students_q.filter(
                (Student.roll_number.ilike(like)) | (Student.full_name.ilike(like))
            )
        students = students_q.order_by(Student.roll_number.asc()).all()
        if not students:
            return []

        sessions = cls._finalized_sessions_query(
            class_id=class_id, subject_id=subject_id, date_from=date_from, date_to=date_to
        ).all()
        session_ids = [s.id for s in sessions]

        stats_by_student: dict[int, dict] = defaultdict(
            lambda: {"present": 0, "late": 0, "absent": 0, "eligible": 0}
        )
        if session_ids:
            s_ids = [s.id for s in students]
            records = AttendanceRecord.query.filter(
                AttendanceRecord.session_id.in_(session_ids),
                AttendanceRecord.student_id.in_(s_ids),
            ).all()
            for r in records:
                st = r.status.upper()
                if st == "PRESENT":
                    stats_by_student[r.student_id]["present"] += 1
                    stats_by_student[r.student_id]["eligible"] += 1
                elif st == "LATE":
                    stats_by_student[r.student_id]["late"] += 1
                    stats_by_student[r.student_id]["eligible"] += 1
                elif st == "ABSENT":
                    stats_by_student[r.student_id]["absent"] += 1
                    stats_by_student[r.student_id]["eligible"] += 1

        rows: list[dict] = []
        for s in students:
            st = stats_by_student[s.id]
            pct = compute_attendance_percentage(st["present"], st["late"], st["eligible"])
            warn = classify_warning(st["eligible"], pct, threshold)
            if warning_filter == "low" and warn != "LOW":
                continue
            if warning_filter == "ok" and warn != "OK":
                continue
            if warning_filter == "no_history" and warn != "NO_HISTORY":
                continue

            rows.append(
                {
                    "student": s,
                    "class_code": s.classroom.class_code,
                    "class_name": s.classroom.class_name,
                    "eligible_sessions": st["eligible"],
                    "present": st["present"],
                    "late": st["late"],
                    "absent": st["absent"],
                    "percentage": pct,
                    "warning_status": warn,
                    "threshold": threshold,
                }
            )
        return rows

    @classmethod
    def get_student_history(
        cls,
        student: Student,
        subject_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        """Return individual student finalized-session attendance summary and history."""
        threshold = float(current_app.config.get("LOW_ATTENDANCE_THRESHOLD", 75.0))

        q = (
            AttendanceRecord.query.join(ClassSession)
            .options(
                joinedload(AttendanceRecord.session).joinedload(ClassSession.classroom),
                joinedload(AttendanceRecord.session).joinedload(ClassSession.subject),
                joinedload(AttendanceRecord.audit_logs),
            )
            .filter(
                AttendanceRecord.student_id == student.id,
                ClassSession.status == "FINALIZED",
            )
        )
        if subject_id is not None:
            q = q.filter(ClassSession.subject_id == subject_id)
        if date_from is not None:
            q = q.filter(ClassSession.session_date >= date_from)
        if date_to is not None:
            q = q.filter(ClassSession.session_date <= date_to)

        records = q.order_by(ClassSession.session_date.desc(), ClassSession.start_time.desc()).all()

        present = sum(1 for r in records if r.status.upper() == "PRESENT")
        late = sum(1 for r in records if r.status.upper() == "LATE")
        absent = sum(1 for r in records if r.status.upper() == "ABSENT")
        eligible = present + late + absent
        pct = compute_attendance_percentage(present, late, eligible)
        warn = classify_warning(eligible, pct, threshold)

        history = []
        for r in records:
            history.append(
                {
                    "session_id": r.session.id,
                    "session_date": r.session.session_date.isoformat(),
                    "class_code": r.session.classroom.class_code,
                    "subject_code": r.session.subject.subject_code,
                    "subject_name": r.session.subject.subject_name,
                    "status": r.status,
                    "marked_at": format_local_dt(r.marked_at),
                    "marked_by": r.marked_by,
                    "manually_corrected": r.marked_by == "MANUAL" or len(r.audit_logs) > 0,
                }
            )

        return {
            "student": student,
            "eligible_sessions": eligible,
            "present": present,
            "late": late,
            "absent": absent,
            "percentage": pct,
            "warning_status": warn,
            "threshold": threshold,
            "history": history,
        }

    @classmethod
    def get_monthly_report_rows(
        cls,
        month_str: str,
        class_id: int | None = None,
        subject_id: int | None = None,
    ) -> list[dict]:
        """Aggregate finalized attendance by student and subject for a YYYY-MM month."""
        year_s, mon_s = month_str.split("-")
        year_i, mon_i = int(year_s), int(mon_s)
        start_d = date(year_i, mon_i, 1)
        if mon_i == 12:
            end_d = date(year_i, 12, 31)
        else:
            from datetime import timedelta

            end_d = date(year_i, mon_i + 1, 1) - timedelta(days=1)

        sessions = cls._finalized_sessions_query(
            class_id=class_id, subject_id=subject_id, date_from=start_d, date_to=end_d
        ).all()
        if not sessions:
            return []

        session_ids = [s.id for s in sessions]
        records = (
            AttendanceRecord.query.options(
                joinedload(AttendanceRecord.student),
                joinedload(AttendanceRecord.session).joinedload(ClassSession.classroom),
                joinedload(AttendanceRecord.session).joinedload(ClassSession.subject),
            )
            .filter(AttendanceRecord.session_id.in_(session_ids))
            .all()
        )

        grouped: dict[tuple[int, int], dict] = {}
        for r in records:
            if not r.student or not r.student.is_active:
                continue
            key = (r.student_id, r.session.subject_id)
            if key not in grouped:
                grouped[key] = {
                    "month": month_str,
                    "class_code": r.session.classroom.class_code,
                    "subject_code": r.session.subject.subject_code,
                    "subject_name": r.session.subject.subject_name,
                    "roll_number": r.student.roll_number,
                    "full_name": r.student.full_name,
                    "present": 0,
                    "late": 0,
                    "absent": 0,
                }
            st = r.status.upper()
            if st == "PRESENT":
                grouped[key]["present"] += 1
            elif st == "LATE":
                grouped[key]["late"] += 1
            elif st == "ABSENT":
                grouped[key]["absent"] += 1

        rows = []
        for item in sorted(
            grouped.values(), key=lambda x: (x["class_code"], x["subject_code"], x["roll_number"])
        ):
            elig = item["present"] + item["late"] + item["absent"]
            item["percentage"] = compute_attendance_percentage(
                item["present"], item["late"], elig
            )
            rows.append(item)
        return rows
