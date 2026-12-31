"""REST API endpoints for Classes, Subjects, and Students management."""

from datetime import date
import re

from flask import jsonify, request
from sqlalchemy.exc import IntegrityError

from app.api import api_bp
from app.api.auth import api_auth_required
from app.extensions import db
from app.models.academic import ClassRoom, ClassSubject, Subject
from app.models.attendance import ClassSession
from app.models.student import Student

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _serialize_class(c: ClassRoom, include_details: bool = False) -> dict:
    data = {
        "id": c.id,
        "class_code": c.class_code,
        "class_name": c.class_name,
        "department": c.department,
        "semester": c.semester,
        "is_active": c.is_active,
        "student_count": len(c.students),
        "subject_count": len(c.subject_links),
    }
    if include_details:
        data["assigned_subjects"] = [
            {
                "id": link.subject.id,
                "subject_code": link.subject.subject_code,
                "subject_name": link.subject.subject_name,
                "is_active": link.subject.is_active,
            }
            for link in c.subject_links
            if link.subject
        ]
    return data


def _serialize_subject(s: Subject) -> dict:
    return {
        "id": s.id,
        "subject_code": s.subject_code,
        "subject_name": s.subject_name,
        "department": s.department,
        "is_active": s.is_active,
        "assigned_classes": [
            {
                "id": link.classroom.id,
                "class_code": link.classroom.class_code,
                "class_name": link.classroom.class_name,
            }
            for link in s.class_links
            if link.classroom
        ],
        "assigned_class_ids": [link.class_id for link in s.class_links],
    }


def _serialize_student(st: Student) -> dict:
    return {
        "id": st.id,
        "roll_number": st.roll_number,
        "full_name": st.full_name,
        "email": st.email,
        "phone": st.phone,
        "class_id": st.class_id,
        "class_code": st.classroom.class_code if st.classroom else None,
        "class_name": st.classroom.class_name if st.classroom else None,
        "department": st.classroom.department if st.classroom else None,
        "enrollment_date": st.enrollment_date.isoformat() if st.enrollment_date else None,
        "is_active": st.is_active,
        "consent_given": st.consent_given,
        "embedding_count": sum(1 for e in st.embeddings if e.is_active),
        "enrollment_status": st.dataset_enrollment.enrollment_status
        if st.dataset_enrollment
        else "NOT_ENROLLED",
    }


# ---------------------------------------------------------------------------
# Classes
# ---------------------------------------------------------------------------


@api_bp.route("/classes", methods=["GET"])
@api_auth_required
def api_list_classes():
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()
    return jsonify({"ok": True, "classes": [_serialize_class(c) for c in classes]}), 200


@api_bp.route("/classes", methods=["POST"])
@api_auth_required
def api_add_class():
    payload = request.get_json(silent=True) or {}
    class_code = str(payload.get("class_code") or "").strip().upper()
    class_name = str(payload.get("class_name") or "").strip()
    department = str(payload.get("department") or "").strip()
    semester = str(payload.get("semester") or "").strip() or None

    errors = []
    if not class_code:
        errors.append("Class code is required.")
    if not class_name:
        errors.append("Class name is required.")
    if not department:
        errors.append("Department is required.")
    if class_code and ClassRoom.query.filter_by(class_code=class_code).first():
        errors.append(f"Class code '{class_code}' already exists.")
    if class_name and ClassRoom.query.filter(ClassRoom.class_name.ilike(class_name)).first():
        errors.append(f"Class name '{class_name}' already exists.")

    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    classroom = ClassRoom(
        class_code=class_code,
        class_name=class_name,
        department=department,
        semester=semester,
        is_active=True,
    )
    try:
        db.session.add(classroom)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Duplicate class code or name."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Class '{classroom.class_code}' created successfully.",
                "classroom": _serialize_class(classroom),
            }
        ),
        201,
    )


@api_bp.route("/classes/<int:class_id>", methods=["GET"])
@api_auth_required
def api_class_detail(class_id: int):
    classroom = db.session.get(ClassRoom, class_id)
    if not classroom:
        return jsonify({"ok": False, "error": "Class not found."}), 404
    students = (
        Student.query.filter_by(class_id=classroom.id)
        .order_by(Student.roll_number.asc())
        .all()
    )
    return (
        jsonify(
            {
                "ok": True,
                "classroom": _serialize_class(classroom, include_details=True),
                "students": [_serialize_student(s) for s in students],
            }
        ),
        200,
    )


@api_bp.route("/classes/<int:class_id>", methods=["PUT"])
@api_auth_required
def api_edit_class(class_id: int):
    classroom = db.session.get(ClassRoom, class_id)
    if not classroom:
        return jsonify({"ok": False, "error": "Class not found."}), 404

    payload = request.get_json(silent=True) or {}
    class_code = str(payload.get("class_code") or "").strip().upper()
    class_name = str(payload.get("class_name") or "").strip()
    department = str(payload.get("department") or "").strip()
    semester = str(payload.get("semester") or "").strip() or None
    is_active = bool(payload.get("is_active", classroom.is_active))

    errors = []
    if not class_code:
        errors.append("Class code is required.")
    if not class_name:
        errors.append("Class name is required.")
    if not department:
        errors.append("Department is required.")
    if class_code and ClassRoom.query.filter(
        ClassRoom.class_code == class_code, ClassRoom.id != classroom.id
    ).first():
        errors.append(f"Class code '{class_code}' is already in use.")
    if class_name and ClassRoom.query.filter(
        ClassRoom.class_name.ilike(class_name), ClassRoom.id != classroom.id
    ).first():
        errors.append(f"Class name '{class_name}' is already in use.")

    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    classroom.class_code = class_code
    classroom.class_name = class_name
    classroom.department = department
    classroom.semester = semester
    classroom.is_active = is_active
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Database integrity error while updating class."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Class '{classroom.class_code}' updated successfully.",
                "classroom": _serialize_class(classroom),
            }
        ),
        200,
    )


@api_bp.route("/classes/<int:class_id>/toggle-status", methods=["POST"])
@api_auth_required
def api_toggle_class_status(class_id: int):
    classroom = db.session.get(ClassRoom, class_id)
    if not classroom:
        return jsonify({"ok": False, "error": "Class not found."}), 404
    classroom.is_active = not classroom.is_active
    db.session.commit()
    state = "activated" if classroom.is_active else "deactivated"
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Class '{classroom.class_code}' has been {state}.",
                "is_active": classroom.is_active,
            }
        ),
        200,
    )


@api_bp.route("/classes/<int:class_id>", methods=["DELETE"])
@api_auth_required
def api_delete_class(class_id: int):
    classroom = db.session.get(ClassRoom, class_id)
    if not classroom:
        return jsonify({"ok": False, "error": "Class not found."}), 404
    if classroom.students or classroom.subject_links or classroom.sessions:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": (
                        f"Cannot delete class '{classroom.class_code}' because it has associated "
                        "students, subjects, or sessions. Deactivate the class instead."
                    ),
                }
            ),
            409,
        )
    try:
        code = classroom.class_code
        db.session.delete(classroom)
        db.session.commit()
        return jsonify({"ok": True, "message": f"Class '{code}' deleted successfully."}), 200
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Cannot delete class due to existing references."}), 409


# ---------------------------------------------------------------------------
# Subjects
# ---------------------------------------------------------------------------


@api_bp.route("/subjects", methods=["GET"])
@api_auth_required
def api_list_subjects():
    subjects = Subject.query.order_by(Subject.subject_code.asc()).all()
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    return (
        jsonify(
            {
                "ok": True,
                "subjects": [_serialize_subject(s) for s in subjects],
                "active_classes": [_serialize_class(c) for c in classes],
            }
        ),
        200,
    )


@api_bp.route("/subjects/<int:subject_id>", methods=["GET"])
@api_auth_required
def api_get_subject(subject_id: int):
    subject = db.session.get(Subject, subject_id)
    if not subject:
        return jsonify({"ok": False, "error": "Subject not found."}), 404
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()
    return (
        jsonify(
            {
                "ok": True,
                "subject": _serialize_subject(subject),
                "classes": [_serialize_class(c) for c in classes],
            }
        ),
        200,
    )


@api_bp.route("/subjects", methods=["POST"])
@api_auth_required
def api_add_subject():
    payload = request.get_json(silent=True) or {}
    subject_code = str(payload.get("subject_code") or "").strip().upper()
    subject_name = str(payload.get("subject_name") or "").strip()
    department = str(payload.get("department") or "").strip()
    raw_class_ids = payload.get("class_ids") or []

    errors = []
    if not subject_code:
        errors.append("Subject code is required.")
    if not subject_name:
        errors.append("Subject name is required.")
    if not department:
        errors.append("Department is required.")
    if subject_code and Subject.query.filter_by(subject_code=subject_code).first():
        errors.append(f"Subject code '{subject_code}' already exists.")

    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    subject = Subject(
        subject_code=subject_code,
        subject_name=subject_name,
        department=department,
        is_active=True,
    )
    try:
        db.session.add(subject)
        db.session.flush()
        seen_ids = set()
        for cid_raw in raw_class_ids:
            if str(cid_raw).isdigit():
                cid = int(cid_raw)
                if cid not in seen_ids and db.session.get(ClassRoom, cid):
                    seen_ids.add(cid)
                    db.session.add(ClassSubject(class_id=cid, subject_id=subject.id))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Database integrity error while creating subject."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Subject '{subject.subject_code}' created successfully.",
                "subject": _serialize_subject(subject),
            }
        ),
        201,
    )


@api_bp.route("/subjects/<int:subject_id>", methods=["PUT"])
@api_auth_required
def api_edit_subject(subject_id: int):
    subject = db.session.get(Subject, subject_id)
    if not subject:
        return jsonify({"ok": False, "error": "Subject not found."}), 404

    payload = request.get_json(silent=True) or {}
    subject_code = str(payload.get("subject_code") or "").strip().upper()
    subject_name = str(payload.get("subject_name") or "").strip()
    department = str(payload.get("department") or "").strip()
    is_active = bool(payload.get("is_active", subject.is_active))
    selected_class_ids = {
        int(x) for x in (payload.get("class_ids") or []) if str(x).isdigit()
    }
    current_assigned_ids = {link.class_id for link in subject.class_links}

    errors = []
    if not subject_code:
        errors.append("Subject code is required.")
    if not subject_name:
        errors.append("Subject name is required.")
    if not department:
        errors.append("Department is required.")
    if subject_code and Subject.query.filter(
        Subject.subject_code == subject_code, Subject.id != subject.id
    ).first():
        errors.append(f"Subject code '{subject_code}' is already in use.")

    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    warnings = []
    try:
        subject.subject_code = subject_code
        subject.subject_name = subject_name
        subject.department = department
        subject.is_active = is_active

        for cid in selected_class_ids - current_assigned_ids:
            if db.session.get(ClassRoom, cid):
                db.session.add(ClassSubject(class_id=cid, subject_id=subject.id))

        for cid in current_assigned_ids - selected_class_ids:
            has_session = ClassSession.query.filter_by(
                class_id=cid, subject_id=subject.id
            ).first()
            if has_session:
                warnings.append(
                    "Skipped removing a class assignment that already has attendance sessions."
                )
            else:
                ClassSubject.query.filter_by(class_id=cid, subject_id=subject.id).delete()

        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Database integrity error while updating subject."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Subject '{subject.subject_code}' updated successfully.",
                "warnings": warnings,
                "subject": _serialize_subject(subject),
            }
        ),
        200,
    )


@api_bp.route("/subjects/<int:subject_id>/assign-class", methods=["POST"])
@api_auth_required
def api_assign_class(subject_id: int):
    subject = db.session.get(Subject, subject_id)
    if not subject:
        return jsonify({"ok": False, "error": "Subject not found."}), 404
    payload = request.get_json(silent=True) or {}
    class_id_raw = str(payload.get("class_id") or "").strip()
    if not class_id_raw.isdigit():
        return jsonify({"ok": False, "error": "Please select a valid class."}), 400
    classroom = db.session.get(ClassRoom, int(class_id_raw))
    if not classroom:
        return jsonify({"ok": False, "error": "Selected class does not exist."}), 404
    if ClassSubject.query.filter_by(class_id=classroom.id, subject_id=subject.id).first():
        return (
            jsonify(
                {
                    "ok": False,
                    "error": f"Subject '{subject.subject_code}' is already assigned to '{classroom.class_code}'.",
                }
            ),
            409,
        )
    db.session.add(ClassSubject(class_id=classroom.id, subject_id=subject.id))
    db.session.commit()
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Assigned '{subject.subject_code}' to '{classroom.class_code}'.",
            }
        ),
        200,
    )


@api_bp.route("/subjects/<int:subject_id>/toggle-status", methods=["POST"])
@api_auth_required
def api_toggle_subject_status(subject_id: int):
    subject = db.session.get(Subject, subject_id)
    if not subject:
        return jsonify({"ok": False, "error": "Subject not found."}), 404
    subject.is_active = not subject.is_active
    db.session.commit()
    state = "activated" if subject.is_active else "deactivated"
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Subject '{subject.subject_code}' has been {state}.",
                "is_active": subject.is_active,
            }
        ),
        200,
    )


@api_bp.route("/subjects/<int:subject_id>", methods=["DELETE"])
@api_auth_required
def api_delete_subject(subject_id: int):
    subject = db.session.get(Subject, subject_id)
    if not subject:
        return jsonify({"ok": False, "error": "Subject not found."}), 404
    if subject.sessions or subject.class_links:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": (
                        f"Cannot delete subject '{subject.subject_code}' because it is assigned to "
                        "classes or has attendance sessions. Deactivate or unassign it first."
                    ),
                }
            ),
            409,
        )
    try:
        code = subject.subject_code
        db.session.delete(subject)
        db.session.commit()
        return jsonify({"ok": True, "message": f"Subject '{code}' deleted successfully."}), 200
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Cannot delete subject due to existing references."}), 409


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------


def _validate_student_payload(payload: dict, existing_student: Student | None = None):
    roll_number = str(payload.get("roll_number") or "").strip().upper()
    full_name = str(payload.get("full_name") or "").strip()
    email = str(payload.get("email") or "").strip().lower() or None
    phone = str(payload.get("phone") or "").strip() or None
    class_id_raw = str(payload.get("class_id") or "").strip()
    enrollment_date_raw = str(payload.get("enrollment_date") or "").strip()
    is_active = bool(payload.get("is_active", True))

    errors = []
    if not roll_number:
        errors.append("Enrollment / Roll number is required.")
    if not full_name:
        errors.append("Full name is required.")
    if email and not _EMAIL_RE.match(email):
        errors.append("Please enter a valid email address.")

    class_id = None
    if not class_id_raw:
        errors.append("Class selection is required.")
    else:
        try:
            class_id = int(class_id_raw)
            if not db.session.get(ClassRoom, class_id):
                errors.append("Selected class does not exist.")
        except ValueError:
            errors.append("Invalid class selection.")

    enrollment_date = date.today()
    if enrollment_date_raw:
        try:
            enrollment_date = date.fromisoformat(enrollment_date_raw)
        except ValueError:
            errors.append("Invalid enrollment date format (expected YYYY-MM-DD).")

    if roll_number:
        q = Student.query.filter_by(roll_number=roll_number)
        if existing_student is not None:
            q = q.filter(Student.id != existing_student.id)
        if q.first():
            errors.append(f"Enrollment number '{roll_number}' is already in use.")

    if email:
        q = Student.query.filter_by(email=email)
        if existing_student is not None:
            q = q.filter(Student.id != existing_student.id)
        if q.first():
            errors.append(f"Email '{email}' is already in use.")

    return {
        "roll_number": roll_number,
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "class_id": class_id,
        "enrollment_date": enrollment_date,
        "is_active": is_active,
    }, errors


@api_bp.route("/students", methods=["GET"])
@api_auth_required
def api_list_students():
    q = request.args.get("q", "").strip()
    class_id = request.args.get("class_id", "").strip()
    status = request.args.get("status", "all").strip().lower()

    query = Student.query.join(ClassRoom)
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            (Student.roll_number.ilike(like_term)) | (Student.full_name.ilike(like_term))
        )
    if class_id and class_id.isdigit():
        query = query.filter(Student.class_id == int(class_id))
    if status == "active":
        query = query.filter(Student.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(Student.is_active.is_(False))

    students = query.order_by(Student.roll_number.asc()).all()
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()
    return (
        jsonify(
            {
                "ok": True,
                "students": [_serialize_student(s) for s in students],
                "classes": [_serialize_class(c) for c in classes],
            }
        ),
        200,
    )


@api_bp.route("/students", methods=["POST"])
@api_auth_required
def api_add_student():
    payload = request.get_json(silent=True) or {}
    data, errors = _validate_student_payload(payload)
    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    student = Student(
        roll_number=data["roll_number"],
        full_name=data["full_name"],
        email=data["email"],
        phone=data["phone"],
        class_id=data["class_id"],
        enrollment_date=data["enrollment_date"],
        is_active=True,
    )
    try:
        db.session.add(student)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Duplicate enrollment number or email."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Student '{student.full_name}' ({student.roll_number}) added successfully.",
                "student": _serialize_student(student),
            }
        ),
        201,
    )


@api_bp.route("/students/<int:student_id>", methods=["GET"])
@api_auth_required
def api_student_detail(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    return jsonify({"ok": True, "student": _serialize_student(student)}), 200


@api_bp.route("/students/<int:student_id>", methods=["PUT"])
@api_auth_required
def api_edit_student(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    payload = request.get_json(silent=True) or {}
    data, errors = _validate_student_payload(payload, existing_student=student)
    if errors:
        return jsonify({"ok": False, "error": errors[0], "errors": errors}), 400

    student.roll_number = data["roll_number"]
    student.full_name = data["full_name"]
    student.email = data["email"]
    student.phone = data["phone"]
    student.class_id = data["class_id"]
    student.enrollment_date = data["enrollment_date"]
    student.is_active = data["is_active"]
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Database integrity error while updating student."}), 409

    return (
        jsonify(
            {
                "ok": True,
                "message": f"Student '{student.full_name}' updated successfully.",
                "student": _serialize_student(student),
            }
        ),
        200,
    )


@api_bp.route("/students/<int:student_id>/toggle-status", methods=["POST"])
@api_auth_required
def api_toggle_student_status(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    student.is_active = not student.is_active
    db.session.commit()
    state = "activated" if student.is_active else "deactivated"
    return (
        jsonify(
            {
                "ok": True,
                "message": f"Student '{student.full_name}' has been {state}.",
                "is_active": student.is_active,
            }
        ),
        200,
    )


@api_bp.route("/students/<int:student_id>", methods=["DELETE"])
@api_auth_required
def api_delete_student(student_id: int):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"ok": False, "error": "Student not found."}), 404
    if student.attendance_records or student.embeddings:
        return (
            jsonify(
                {
                    "ok": False,
                    "error": (
                        f"Cannot delete '{student.full_name}' because attendance or biometric records exist. "
                        "Deactivate the student instead."
                    ),
                }
            ),
            409,
        )
    try:
        name = student.full_name
        db.session.delete(student)
        db.session.commit()
        return jsonify({"ok": True, "message": f"Student '{name}' deleted successfully."}), 200
    except IntegrityError:
        db.session.rollback()
        return jsonify({"ok": False, "error": "Cannot delete student due to existing references."}), 409
