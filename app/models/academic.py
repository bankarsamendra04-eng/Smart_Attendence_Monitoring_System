"""Academic structure models: ClassRoom, Subject, and ClassSubject."""

from datetime import datetime, timezone
from app.extensions import db


class ClassRoom(db.Model):
    """Academic class / batch (maps to `classes` table)."""

    __tablename__ = "classes"

    id = db.Column(db.Integer, primary_key=True)
    class_code = db.Column(db.String(30), unique=True, nullable=False, index=True)
    class_name = db.Column(db.String(100), unique=True, nullable=False)
    department = db.Column(db.String(80), nullable=False)
    semester = db.Column(db.String(20), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    students = db.relationship(
        "Student", back_populates="classroom", lazy=True, passive_deletes=True
    )
    sessions = db.relationship(
        "ClassSession", back_populates="classroom", lazy=True, passive_deletes=True
    )
    subject_links = db.relationship(
        "ClassSubject",
        back_populates="classroom",
        lazy=True,
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<ClassRoom {self.class_code}>"


class Subject(db.Model):
    """Academic subject / course."""

    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    subject_code = db.Column(db.String(30), unique=True, nullable=False, index=True)
    subject_name = db.Column(db.String(100), nullable=False)
    department = db.Column(db.String(80), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    sessions = db.relationship(
        "ClassSession", back_populates="subject", lazy=True, passive_deletes=True
    )
    class_links = db.relationship(
        "ClassSubject",
        back_populates="subject",
        lazy=True,
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return f"<Subject {self.subject_code}>"


class ClassSubject(db.Model):
    """Association between a ClassRoom and a Subject (prevents duplicates)."""

    __tablename__ = "class_subjects"
    __table_args__ = (
        db.UniqueConstraint("class_id", "subject_id", name="uq_class_subject"),
    )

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
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    classroom = db.relationship("ClassRoom", back_populates="subject_links")
    subject = db.relationship("Subject", back_populates="class_links")

    def __repr__(self) -> str:
        return f"<ClassSubject class={self.class_id} subject={self.subject_id}>"
