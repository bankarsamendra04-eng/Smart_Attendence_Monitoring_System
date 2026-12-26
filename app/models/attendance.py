"""Attendance session, record, and recognition log models."""

from datetime import datetime, timezone
from app.extensions import db


class ClassSession(db.Model):
    """Represents a single attendance-taking session for a class and subject."""

    __tablename__ = "class_sessions"

    id = db.Column(db.Integer, primary_key=True)
    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    subject_id = db.Column(
        db.Integer,
        db.ForeignKey("subjects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id", ondelete="RESTRICT"),
        nullable=False,
    )
    session_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    end_time = db.Column(db.DateTime, nullable=True)
    late_threshold_minutes = db.Column(db.Integer, nullable=False, default=15)
    status = db.Column(db.String(20), nullable=False, default="ACTIVE")
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    classroom = db.relationship("ClassRoom", back_populates="sessions")
    subject = db.relationship("Subject", back_populates="sessions")
    admin = db.relationship("Admin", back_populates="sessions")
    attendance_records = db.relationship(
        "AttendanceRecord",
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy=True,
    )
    recognition_logs = db.relationship(
        "RecognitionLog",
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy=True,
    )

    def __repr__(self) -> str:
        return f"<ClassSession id={self.id} status={self.status}>"


class AttendanceRecord(db.Model):
    """Attendance record for a student in a specific class session."""

    __tablename__ = "attendance_records"
    __table_args__ = (
        db.UniqueConstraint(
            "session_id", "student_id", name="uq_attendance_session_student"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = db.Column(db.String(20), nullable=False)
    marked_by = db.Column(db.String(20), nullable=False)
    confidence_score = db.Column(db.Float, nullable=True)
    marked_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(db.DateTime, nullable=True)
    updated_by_admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True,
    )
    remarks = db.Column(db.String(255), nullable=True)

    session = db.relationship("ClassSession", back_populates="attendance_records")
    student = db.relationship("Student", back_populates="attendance_records")
    updated_by_admin = db.relationship("Admin", foreign_keys=[updated_by_admin_id])
    audit_logs = db.relationship(
        "AttendanceAuditLog",
        back_populates="attendance_record",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AttendanceAuditLog.changed_at.desc()",
        lazy=True,
    )

    def __repr__(self) -> str:
        return (
            f"<AttendanceRecord session={self.session_id} "
            f"student={self.student_id} status={self.status}>"
        )


class AttendanceAuditLog(db.Model):
    """Immutable audit trail for manual attendance corrections."""

    __tablename__ = "attendance_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    attendance_record_id = db.Column(
        db.Integer,
        db.ForeignKey("attendance_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
    )
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True,
    )
    previous_status = db.Column(db.String(20), nullable=True)
    new_status = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    changed_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    attendance_record = db.relationship("AttendanceRecord", back_populates="audit_logs")
    admin = db.relationship("Admin")
    student = db.relationship("Student")

    def __repr__(self) -> str:
        return f"<AttendanceAuditLog record={self.attendance_record_id} {self.previous_status}->{self.new_status}>"


class RecognitionLog(db.Model):
    """Diagnostic/audit log of face recognition events during a session."""

    __tablename__ = "recognition_logs"

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(
        db.Integer,
        db.ForeignKey("class_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type = db.Column(db.String(30), nullable=False)
    confidence_score = db.Column(db.Float, nullable=True)
    message = db.Column(db.String(255), nullable=True)
    detected_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True
    )

    session = db.relationship("ClassSession", back_populates="recognition_logs")

    def __repr__(self) -> str:
        return f"<RecognitionLog id={self.id} type={self.event_type}>"
