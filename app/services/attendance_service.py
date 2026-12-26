"""Attendance session lifecycle, automatic recording, manual correction, and finalization."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.academic import ClassRoom, ClassSubject, Subject
from app.models.attendance import AttendanceAuditLog, AttendanceRecord, ClassSession
from app.models.student import Student
from app.services.live_recognition_service import live_session_store


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _local_session_date(utc_dt: datetime):
    tz_name = current_app.config.get("APP_TIMEZONE", "UTC")
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = timezone.utc
    return _ensure_utc(utc_dt).astimezone(tz).date()


class AttendanceService:
    """Manages attendance sessions, auto-marking, duplicates, corrections, and finalization."""

    VALID_MANUAL_STATUSES = {"PRESENT", "LATE", "ABSENT", "EXCUSED"}

    @staticmethod
    def create_session(
        class_id: int,
        subject_id: int,
        admin_id: int,
        late_threshold_minutes: int | None = None,
    ) -> tuple[ClassSession | None, str | None]:
        """Create a new attendance session in CREATED state after validating assignments."""
        classroom = db.session.get(ClassRoom, class_id)
        if not classroom or not classroom.is_active:
            return None, "Selected class does not exist or is inactive."

        subject = db.session.get(Subject, subject_id)
        if not subject or not subject.is_active:
            return None, "Selected subject does not exist or is inactive."

        assigned = ClassSubject.query.filter_by(
            class_id=classroom.id, subject_id=subject.id
        ).first()
        if not assigned:
            return None, f"Subject '{subject.subject_code}' is not assigned to class '{classroom.class_code}'."

        existing_open = ClassSession.query.filter(
            ClassSession.class_id == classroom.id,
            ClassSession.subject_id == subject.id,
            ClassSession.status.in_(["CREATED", "ACTIVE"]),
        ).first()
        if existing_open:
            return (
                None,
                f"An open session (#{existing_open.id}, {existing_open.status}) already exists for "
                f"{classroom.class_code} - {subject.subject_code}.",
            )

        if late_threshold_minutes is None:
            late_threshold_minutes = int(
                current_app.config.get("LATE_THRESHOLD_MINUTES", 15)
            )
        if late_threshold_minutes < 0 or late_threshold_minutes > 180:
            return None, "Late threshold must be between 0 and 180 minutes."

        now = _utc_now()
        session = ClassSession(
            class_id=classroom.id,
            subject_id=subject.id,
            admin_id=admin_id,
            session_date=_local_session_date(now),
            start_time=now,
            late_threshold_minutes=late_threshold_minutes,
            status="CREATED",
        )
        db.session.add(session)
        db.session.commit()
        return session, None

    @staticmethod
    def start_session(
        session_id: int, admin_id: int, now: datetime | None = None
    ) -> tuple[ClassSession | None, str | None]:
        """Transition a CREATED session to ACTIVE and set authoritative start_time."""
        session = db.session.get(ClassSession, session_id)
        if not session:
            return None, "Attendance session not found."
        if session.admin_id != admin_id:
            return None, "You are not authorized to manage this session."
        if session.status != "CREATED":
            return None, f"Cannot start session from '{session.status}' state."

        ts = _ensure_utc(now) if now else _utc_now()
        session.status = "ACTIVE"
        session.start_time = ts
        session.session_date = _local_session_date(ts)
        db.session.commit()
        return session, None

    @staticmethod
    def record_auto_attendance(
        session_id: int,
        student_id: int,
        confidence_score: float | None,
        admin_id: int,
        now: datetime | None = None,
    ) -> dict:
        """Record PRESENT or LATE for a 3-of-5 confirmed student in an ACTIVE session."""
        session = db.session.get(ClassSession, session_id)
        if not session:
            return {"recorded": False, "reason": "Attendance session not found."}
        if session.admin_id != admin_id:
            return {"recorded": False, "reason": "Unauthorized session access."}
        if session.status != "ACTIVE":
            return {
                "recorded": False,
                "reason": f"Session is '{session.status}'; automatic attendance requires ACTIVE.",
            }

        student = db.session.get(Student, student_id)
        if not student or not student.is_active:
            return {"recorded": False, "reason": "Student is inactive or not found."}
        if not student.consent_given:
            return {"recorded": False, "reason": "Student has not recorded biometric consent."}
        if student.class_id != session.class_id:
            return {"recorded": False, "reason": "Student does not belong to this session's class."}

        existing = AttendanceRecord.query.filter_by(
            session_id=session.id, student_id=student.id
        ).first()
        if existing:
            return {
                "recorded": False,
                "duplicate": True,
                "status": existing.status,
                "record": existing,
                "reason": "Attendance already recorded for this session (timestamp preserved).",
            }

        ts = _ensure_utc(now) if now else _utc_now()
        start_utc = _ensure_utc(session.start_time)
        elapsed_minutes = (ts - start_utc).total_seconds() / 60.0
        status = "LATE" if elapsed_minutes > session.late_threshold_minutes else "PRESENT"

        record = AttendanceRecord(
            session_id=session.id,
            student_id=student.id,
            status=status,
            marked_by="AUTO_FACE",
            confidence_score=confidence_score,
            marked_at=ts,
        )
        try:
            db.session.add(record)
            db.session.commit()
            return {
                "recorded": True,
                "duplicate": False,
                "status": status,
                "student_id": student.id,
                "roll_number": student.roll_number,
                "full_name": student.full_name,
                "record": record,
                "reason": f"Marked {status} via confirmed face recognition.",
            }
        except IntegrityError:
            db.session.rollback()
            existing_after = AttendanceRecord.query.filter_by(
                session_id=session.id, student_id=student.id
            ).first()
            return {
                "recorded": False,
                "duplicate": True,
                "status": existing_after.status if existing_after else None,
                "record": existing_after,
                "reason": "Duplicate attendance prevented by database constraint.",
            }

    @classmethod
    def manual_correct_attendance(
        cls,
        session_id: int,
        student_id: int,
        new_status: str,
        reason: str,
        admin_id: int,
        now: datetime | None = None,
    ) -> tuple[AttendanceRecord | None, str | None]:
        """Manually mark or correct a student's attendance with an immutable audit log."""
        status_norm = (new_status or "").strip().upper()
        if status_norm not in cls.VALID_MANUAL_STATUSES:
            return None, f"Invalid attendance status '{new_status}'."

        clean_reason = (reason or "").strip()
        if not clean_reason:
            return None, "A correction reason is required."

        session = db.session.get(ClassSession, session_id)
        if not session:
            return None, "Attendance session not found."
        if session.admin_id != admin_id:
            return None, "You are not authorized to modify this session."
        if session.status not in {"ACTIVE", "FINALIZED"}:
            return None, "Session must be ACTIVE or FINALIZED to record manual attendance."

        student = db.session.get(Student, student_id)
        if not student or not student.is_active:
            return None, "Student is inactive or does not exist."
        if student.class_id != session.class_id:
            return None, "Student does not belong to this session's class."

        ts = _ensure_utc(now) if now else _utc_now()
        record = AttendanceRecord.query.filter_by(
            session_id=session.id, student_id=student.id
        ).first()

        try:
            if record is None:
                prev_status = None
                record = AttendanceRecord(
                    session_id=session.id,
                    student_id=student.id,
                    status=status_norm,
                    marked_by="MANUAL",
                    marked_at=ts,
                    updated_at=ts,
                    updated_by_admin_id=admin_id,
                    remarks=clean_reason[:255],
                )
                db.session.add(record)
                db.session.flush()
            else:
                prev_status = record.status
                # Preserve original marked_at timestamp!
                record.status = status_norm
                record.marked_by = "MANUAL"
                record.updated_at = ts
                record.updated_by_admin_id = admin_id
                record.remarks = clean_reason[:255]

            audit = AttendanceAuditLog(
                attendance_record_id=record.id,
                session_id=session.id,
                student_id=student.id,
                admin_id=admin_id,
                previous_status=prev_status,
                new_status=status_norm,
                reason=clean_reason[:255],
                changed_at=ts,
            )
            db.session.add(audit)
            db.session.commit()
            return record, None
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def finalize_session(
        session_id: int,
        admin_id: int,
        live_session_id: str | None = None,
        now: datetime | None = None,
    ) -> tuple[dict | None, str | None]:
        """Finalize an ACTIVE session and mark remaining eligible students ABSENT."""
        session = db.session.get(ClassSession, session_id)
        if not session:
            return None, "Attendance session not found."
        if session.admin_id != admin_id:
            return None, "You are not authorized to finalize this session."
        if session.status == "FINALIZED":
            return None, "Session is already finalized."
        if session.status != "ACTIVE":
            return None, "Only an ACTIVE session can be finalized."

        if live_session_id:
            live_session_store.reset(admin_id, live_session_id)

        ts = _ensure_utc(now) if now else _utc_now()
        try:
            eligible_students = Student.query.filter_by(
                class_id=session.class_id, is_active=True
            ).all()
            existing_ids = {
                r.student_id
                for r in AttendanceRecord.query.filter_by(session_id=session.id).all()
            }

            absent_created = 0
            for student in eligible_students:
                if student.id not in existing_ids:
                    db.session.add(
                        AttendanceRecord(
                            session_id=session.id,
                            student_id=student.id,
                            status="ABSENT",
                            marked_by="SYSTEM_FINALIZE",
                            marked_at=ts,
                        )
                    )
                    absent_created += 1

            session.status = "FINALIZED"
            session.end_time = ts
            db.session.commit()
            return {"absent_created": absent_created, "session": session}, None
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def get_session_summary(session: ClassSession) -> dict:
        """Compute real DB attendance summary for a session."""
        total_eligible = Student.query.filter_by(
            class_id=session.class_id, is_active=True
        ).count()
        records = AttendanceRecord.query.filter_by(session_id=session.id).all()

        present = sum(1 for r in records if r.status.upper() == "PRESENT")
        late = sum(1 for r in records if r.status.upper() == "LATE")
        absent = sum(1 for r in records if r.status.upper() == "ABSENT")
        excused = sum(1 for r in records if r.status.upper() == "EXCUSED")
        pending = max(0, total_eligible - len(records))
        attended = present + late
        pct = round((attended / total_eligible) * 100.0, 1) if total_eligible > 0 else 0.0

        return {
            "total_eligible": total_eligible,
            "present": present,
            "late": late,
            "absent": absent,
            "excused": excused,
            "pending": pending,
            "attendance_percentage": pct,
        }

    @staticmethod
    def get_session_roster_rows(
        session: ClassSession, query_text: str = ""
    ) -> list[dict]:
        """Return active class roster merged with current session attendance records."""
        q = Student.query.filter_by(class_id=session.class_id, is_active=True)
        if query_text:
            like = f"%{query_text.strip()}%"
            q = q.filter(
                (Student.roll_number.ilike(like)) | (Student.full_name.ilike(like))
            )
        students = q.order_by(Student.roll_number.asc()).all()

        records_by_student = {
            r.student_id: r
            for r in AttendanceRecord.query.filter_by(session_id=session.id).all()
        }
        rows = []
        for s in students:
            rows.append({"student": s, "record": records_by_student.get(s.id)})
        return rows
