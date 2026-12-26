"""Administrator routes for dataset enrollment, consent, and embedding management."""

from pathlib import Path
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import login_required
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.embedding import FaceEmbedding
from app.models.student import Student
from app.services.dataset_service import ALLOWED_EXTENSIONS, DatasetService
from app.services.enrollment_service import EnrollmentService

enrollment_bp = Blueprint("enrollment", __name__, url_prefix="/enrollment")


def _build_services() -> tuple[DatasetService, EnrollmentService]:
    ds = DatasetService(current_app.config["DATASET_RAW_DIR"])
    es = EnrollmentService(
        yunet_model_path=current_app.config["YUNET_MODEL_PATH"],
        sface_model_path=current_app.config["SFACE_MODEL_PATH"],
        dataset_service=ds,
        delete_raw_after_verification=current_app.config[
            "DELETE_RAW_AFTER_VERIFICATION"
        ],
    )
    return ds, es


@enrollment_bp.route("/")
@login_required
def index():
    """List all students with their dataset, consent, and enrollment status."""
    ds, _ = _build_services()
    students = Student.query.order_by(Student.roll_number.asc()).all()

    rows = []
    for student in students:
        raw_dir = ds.get_student_raw_dir(student.roll_number)
        raw_images = ds.discover_student_images(student.roll_number)
        emb_count = FaceEmbedding.query.filter_by(
            student_id=student.id, is_active=True
        ).count()
        rows.append(
            {
                "student": student,
                "folder_exists": raw_dir.is_dir(),
                "raw_count": len(raw_images),
                "embedding_count": emb_count,
                "meta": student.dataset_enrollment,
            }
        )

    return render_template("enrollment/index.html", rows=rows)


@enrollment_bp.route("/<int:student_id>")
@login_required
def detail(student_id: int):
    """View detailed dataset and validation status for one student."""
    student = db.get_or_404(Student, student_id)
    ds, _ = _build_services()
    raw_dir = ds.get_student_raw_dir(student.roll_number)
    raw_images = ds.discover_student_images(student.roll_number)
    emb_count = FaceEmbedding.query.filter_by(
        student_id=student.id, is_active=True
    ).count()

    return render_template(
        "enrollment/detail.html",
        student=student,
        folder_exists=raw_dir.is_dir(),
        raw_images=[p.name for p in raw_images],
        embedding_count=emb_count,
        meta=student.dataset_enrollment,
    )


@enrollment_bp.route("/<int:student_id>/consent", methods=["POST"])
@login_required
def record_consent(student_id: int):
    """Record informed biometric consent for a student."""
    student = db.get_or_404(Student, student_id)
    ds, es = _build_services()
    ds.ensure_student_raw_dir(student.roll_number)
    es.record_consent(student)
    flash(f"Informed consent recorded for '{student.full_name}'.", "success")
    return redirect(url_for("enrollment.detail", student_id=student.id))


@enrollment_bp.route("/<int:student_id>/upload", methods=["POST"])
@login_required
def upload_photos(student_id: int):
    """Upload one or more photos into the student's temporary raw dataset folder."""
    student = db.get_or_404(Student, student_id)
    ds, _ = _build_services()
    target_dir = ds.ensure_student_raw_dir(student.roll_number)

    files = request.files.getlist("photos")
    saved = 0
    rejected_ext = 0
    for f in files:
        if not f or not f.filename:
            continue
        safe_name = secure_filename(f.filename)
        temp_path = target_dir / f".upload_{safe_name}"
        f.save(str(temp_path))
        actual_fmt = ds.detect_image_format(temp_path)
        if actual_fmt is None:
            temp_path.unlink(missing_ok=True)
            rejected_ext += 1
            continue
        norm_name = ds.normalize_filename(safe_name, actual_format=actual_fmt)
        final_path = target_dir / norm_name
        if final_path.exists():
            final_path.unlink()
        temp_path.rename(final_path)
        saved += 1

    if saved > 0:
        flash(f"Uploaded {saved} photograph(s) to dataset/raw/{student.roll_number}/.", "success")
    if rejected_ext > 0:
        flash(f"Skipped {rejected_ext} file(s) with unsupported extension.", "warning")
    if saved == 0 and rejected_ext == 0:
        flash("Please select at least one image file to upload.", "warning")

    return redirect(url_for("enrollment.detail", student_id=student.id))


@enrollment_bp.route("/<int:student_id>/process", methods=["POST"])
@login_required
def process_enrollment(student_id: int):
    """Validate raw photos and generate SFace embeddings for a student."""
    student = db.get_or_404(Student, student_id)
    _, es = _build_services()
    force_reenroll = request.form.get("force_reenroll") == "1"

    result = es.process_student_enrollment(student, force_reenroll=force_reenroll)
    if result.status == "CONSENT_REQUIRED":
        flash(result.message, "warning")
    elif result.accepted_count > 0:
        flash(result.message, "success")
    elif result.rejected_count > 0:
        flash(result.message, "danger")
    else:
        flash(result.message, "info")

    return redirect(url_for("enrollment.detail", student_id=student.id))


@enrollment_bp.route("/<int:student_id>/delete-embeddings", methods=["POST"])
@login_required
def delete_embeddings(student_id: int):
    """Withdraw consent and delete all stored embeddings and raw photos for a student."""
    student = db.get_or_404(Student, student_id)
    _, es = _build_services()
    removed = es.withdraw_consent_and_delete(student)
    flash(
        f"Consent withdrawn and {removed} biometric embedding(s) deleted for '{student.full_name}'.",
        "info",
    )
    return redirect(url_for("enrollment.detail", student_id=student.id))
