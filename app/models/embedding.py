"""Biometric facial embedding and dataset enrollment metadata models."""

from datetime import datetime, timezone
from app.extensions import db


class FaceEmbedding(db.Model):
    """Stores SFace 128-D feature vectors linked to a student."""

    __tablename__ = "face_embeddings"
    __table_args__ = (
        db.UniqueConstraint("student_id", "image_hash", name="uq_student_embedding_hash"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    embedding_vector = db.Column(db.LargeBinary, nullable=False)
    embedding_dim = db.Column(db.Integer, nullable=False, default=128)
    model_name = db.Column(
        db.String(100), nullable=False, default="face_recognition_sface_2021dec"
    )
    source_image_ref = db.Column(db.String(255), nullable=True)
    image_hash = db.Column(db.String(64), nullable=True)
    quality_score = db.Column(db.Float, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(
        db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    student = db.relationship("Student", back_populates="embeddings")

    def __repr__(self) -> str:
        return f"<FaceEmbedding id={self.id} student_id={self.student_id}>"


class DatasetEnrollment(db.Model):
    """Tracks per-student dataset validation, consent, and enrollment status."""

    __tablename__ = "dataset_enrollments"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    model_version = db.Column(
        db.String(100), nullable=False, default="face_recognition_sface_2021dec"
    )
    found_count = db.Column(db.Integer, nullable=False, default=0)
    accepted_count = db.Column(db.Integer, nullable=False, default=0)
    rejected_count = db.Column(db.Integer, nullable=False, default=0)
    enrollment_status = db.Column(
        db.String(30), nullable=False, default="NOT_ENROLLED"
    )
    consent_confirmed = db.Column(db.Boolean, nullable=False, default=False)
    consent_timestamp = db.Column(db.DateTime, nullable=True)
    raw_cleaned = db.Column(db.Boolean, nullable=False, default=False)
    processing_notes = db.Column(db.Text, nullable=True)
    enrolled_at = db.Column(db.DateTime, nullable=True)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    student = db.relationship("Student", back_populates="dataset_enrollment")

    def __repr__(self) -> str:
        return f"<DatasetEnrollment student_id={self.student_id} status={self.enrollment_status}>"
