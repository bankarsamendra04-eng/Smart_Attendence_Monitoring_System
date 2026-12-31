"""REST API endpoints for biometric enrollment, consent, and embedding management."""

from flask import current_app, jsonify, request
from werkzeug.utils import secure_filename

from app.api import api_bp
from app.api.auth import api_auth_required
from app.extensions import db
from app.models.embedding import FaceEmbedding
from app.models.student import Student
from app.services.dataset_service import DatasetService
from app.services.enrollment_service import EnrollmentService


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


def _serialize_meta(meta):
    if not meta:
        return None
    return {
        "enrollment_status": meta.enrollment_status,
        "found_count": meta.found_count,
        "accepted_count": meta.accepted_count,
        "rejected_count": meta.rejected_count,
        "consent_confirmed": meta.consent_confirmed,
        "raw_cleaned": meta.raw_cleaned,
        "processing_notes": meta.processing_notes,
    }


@api_bp.route("/enrollment", methods=["GET"])
@api_auth_required
def api_enrollment_index():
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
                "student": {
                    "id": student.id,
                    "roll_number": student.roll_number,
                    "full_name": student.full_name,
                    "class_code": student.classroom.class_code if student.classroom else None,
                    "is_active": student.is_active,
                    "consent_given": student.consent_given,
                },
                "folder_exists": raw_dir.is_dir(),
                "raw_count": len(raw_images),
                "embedding_count": emb_count,
                "meta": _serialize_meta(student.dataset_enrollment),
            }
        )
    return jsonify({"ok": True, "rows": rows}), 200


@api_bp.route("/enrollment/<int:student_id>", methods=["GET"])
@api_auth_required
def api_enrollment_detail(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    ds, _ = _build_services()
    raw_dir = ds.get_student_raw_dir(student.roll_number)
    raw_images = ds.discover_student_images(student.roll_number)
    emb_count = FaceEmbedding.query.filter_by(
        student_id=student.id, is_active=True
    ).count()

    return (
        jsonify(
            {
                "ok": True,
                "student": {
                    "id": student.id,
                    "roll_number": student.roll_number,
                    "full_name": student.full_name,
                    "class_code": student.classroom.class_code if student.classroom else None,
                    "department": student.classroom.department if student.classroom else None,
                    "consent_given": student.consent_given,
                    "consent_timestamp": student.consent_timestamp.strftime("%Y-%m-%d %H:%M UTC")
                    if student.consent_timestamp
                    else None,
                },
                "folder_exists": raw_dir.is_dir(),
                "raw_images": [p.name for p in raw_images],
                "embedding_count": emb_count,
                "meta": _serialize_meta(student.dataset_enrollment),
            }
        ),
        200,
    )


@api_bp.route("/enrollment/<int:student_id>/consent", methods=["POST"])
@api_auth_required
def api_record_consent(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    ds, es = _build_services()
    ds.ensure_student_raw_dir(student.roll_number)
    es.record_consent(student)
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Informed consent recorded for '{student.full_name}'.",
            }
        ),
        200,
    )


@api_bp.route("/enrollment/<int:student_id>/upload", methods=["POST"])
@api_auth_required
def api_upload_photos(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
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

    if saved == 0 and rejected_ext == 0:
        return jsonify({"ok": False, "error": "Please select at least one image file to upload."}), 400

    return (
        jsonify(
            {
                "ok": True,
                "saved": saved,
                "rejected_ext": rejected_ext,
                "message": f"Uploaded {saved} photograph(s)."
                + (f" Skipped {rejected_ext} unsupported file(s)." if rejected_ext else ""),
            }
        ),
        200,
    )


@api_bp.route("/enrollment/<int:student_id>/process", methods=["POST"])
@api_auth_required
def api_process_enrollment(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    _, es = _build_services()
    payload = request.get_json(silent=True) or {}
    force_reenroll = bool(payload.get("force_reenroll", False))

    result = es.process_student_enrollment(student, force_reenroll=force_reenroll)
    return (
        jsonify(
            {
                "ok": result.status != "CONSENT_REQUIRED",
                "status": result.status,
                "found_count": result.found_count,
                "accepted_count": result.accepted_count,
                "rejected_count": result.rejected_count,
                "skipped_duplicates": result.skipped_duplicates,
                "raw_cleaned": result.raw_cleaned,
                "message": result.message,
            }
        ),
        200 if result.status != "CONSENT_REQUIRED" else 409,
    )


@api_bp.route("/enrollment/<int:student_id>/embeddings", methods=["DELETE"])
@api_auth_required
def api_delete_embeddings(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    _, es = _build_services()
    removed = es.withdraw_consent_and_delete(student)
    return (
        jsonify(
            {
                "ok": True,
                "removed": removed,
                "message": f"Consent withdrawn and {removed} biometric embedding(s) deleted for '{student.full_name}'.",
            }
        ),
        200,
    )
