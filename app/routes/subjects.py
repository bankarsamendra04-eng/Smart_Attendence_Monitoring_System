"""Subject management CRUD and class-assignment routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.academic import ClassRoom, ClassSubject, Subject
from app.models.attendance import ClassSession

subjects_bp = Blueprint("subjects", __name__, url_prefix="/subjects")


def _parse_subject_form(form):
    """Extract and validate subject form fields."""
    subject_code = form.get("subject_code", "").strip().upper()
    subject_name = form.get("subject_name", "").strip()
    department = form.get("department", "").strip()
    is_active = form.get("is_active") == "on"

    errors = []
    if not subject_code:
        errors.append("Subject code is required.")
    if not subject_name:
        errors.append("Subject name is required.")
    if not department:
        errors.append("Department is required.")

    return {
        "subject_code": subject_code,
        "subject_name": subject_name,
        "department": department,
        "is_active": is_active,
    }, errors


@subjects_bp.route("/")
@login_required
def list_subjects():
    """List all subjects and their assigned classes."""
    subjects = Subject.query.order_by(Subject.subject_code.asc()).all()
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()
    return render_template("subjects/list.html", subjects=subjects, classes=classes)


@subjects_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_subject():
    """Create a new subject and optionally assign it to classes in one transaction."""
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()

    if request.method == "POST":
        data, errors = _parse_subject_form(request.form)
        selected_class_ids = request.form.getlist("class_ids")

        if Subject.query.filter_by(subject_code=data["subject_code"]).first():
            errors.append(f"Subject code '{data['subject_code']}' already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "subjects/form.html",
                mode="add",
                classes=classes,
                assigned_class_ids={int(x) for x in selected_class_ids if x.isdigit()},
                form_data=request.form,
            ), 400

        subject = Subject(
            subject_code=data["subject_code"],
            subject_name=data["subject_name"],
            department=data["department"],
            is_active=True,
        )
        try:
            db.session.add(subject)
            db.session.flush()

            seen_ids = set()
            for cid_raw in selected_class_ids:
                if cid_raw.isdigit():
                    cid = int(cid_raw)
                    if cid not in seen_ids and db.session.get(ClassRoom, cid):
                        seen_ids.add(cid)
                        db.session.add(ClassSubject(class_id=cid, subject_id=subject.id))

            db.session.commit()
            flash(f"Subject '{subject.subject_code}' created successfully.", "success")
            return redirect(url_for("subjects.list_subjects"))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error while creating subject.", "danger")

    return render_template(
        "subjects/form.html",
        mode="add",
        classes=classes,
        assigned_class_ids=set(),
        form_data={},
    )


@subjects_bp.route("/<int:subject_id>/edit", methods=["GET", "POST"])
@login_required
def edit_subject(subject_id: int):
    """Edit subject details and update class assignments."""
    subject = db.get_or_404(Subject, subject_id)
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()
    current_assigned_ids = {link.class_id for link in subject.class_links}

    if request.method == "POST":
        data, errors = _parse_subject_form(request.form)
        selected_class_ids = {
            int(x) for x in request.form.getlist("class_ids") if x.isdigit()
        }

        if Subject.query.filter(
            Subject.subject_code == data["subject_code"], Subject.id != subject.id
        ).first():
            errors.append(f"Subject code '{data['subject_code']}' is already in use.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "subjects/form.html",
                mode="edit",
                subject=subject,
                classes=classes,
                assigned_class_ids=selected_class_ids,
                form_data=request.form,
            ), 400

        try:
            subject.subject_code = data["subject_code"]
            subject.subject_name = data["subject_name"]
            subject.department = data["department"]
            subject.is_active = data["is_active"]

            # Add new assignments
            for cid in selected_class_ids - current_assigned_ids:
                if db.session.get(ClassRoom, cid):
                    db.session.add(ClassSubject(class_id=cid, subject_id=subject.id))

            # Remove deselected assignments only if no ClassSession depends on them
            for cid in current_assigned_ids - selected_class_ids:
                has_session = ClassSession.query.filter_by(
                    class_id=cid, subject_id=subject.id
                ).first()
                if has_session:
                    flash(
                        "Skipped removing a class assignment that already has attendance sessions.",
                        "warning",
                    )
                else:
                    ClassSubject.query.filter_by(
                        class_id=cid, subject_id=subject.id
                    ).delete()

            db.session.commit()
            flash(f"Subject '{subject.subject_code}' updated successfully.", "success")
            return redirect(url_for("subjects.list_subjects"))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error while updating subject.", "danger")

    return render_template(
        "subjects/form.html",
        mode="edit",
        subject=subject,
        classes=classes,
        assigned_class_ids=current_assigned_ids,
        form_data={},
    )


@subjects_bp.route("/<int:subject_id>/assign-class", methods=["POST"])
@login_required
def assign_class(subject_id: int):
    """Assign a subject to a class, rejecting duplicate assignments."""
    subject = db.get_or_404(Subject, subject_id)
    class_id_raw = request.form.get("class_id", "").strip()

    if not class_id_raw.isdigit():
        flash("Please select a valid class.", "danger")
        return redirect(url_for("subjects.list_subjects"))

    classroom = db.session.get(ClassRoom, int(class_id_raw))
    if not classroom:
        flash("Selected class does not exist.", "danger")
        return redirect(url_for("subjects.list_subjects"))

    if ClassSubject.query.filter_by(
        class_id=classroom.id, subject_id=subject.id
    ).first():
        flash(
            f"Subject '{subject.subject_code}' is already assigned to '{classroom.class_code}'.",
            "warning",
        )
        return redirect(url_for("subjects.list_subjects"))

    db.session.add(ClassSubject(class_id=classroom.id, subject_id=subject.id))
    db.session.commit()
    flash(
        f"Assigned '{subject.subject_code}' to '{classroom.class_code}'.",
        "success",
    )
    return redirect(url_for("subjects.list_subjects"))


@subjects_bp.route("/<int:subject_id>/toggle-status", methods=["POST"])
@login_required
def toggle_subject_status(subject_id: int):
    """Activate or deactivate a subject."""
    subject = db.get_or_404(Subject, subject_id)
    subject.is_active = not subject.is_active
    db.session.commit()
    state = "activated" if subject.is_active else "deactivated"
    flash(f"Subject '{subject.subject_code}' has been {state}.", "info")
    return redirect(url_for("subjects.list_subjects"))


@subjects_bp.route("/<int:subject_id>/delete", methods=["POST"])
@login_required
def delete_subject(subject_id: int):
    """Prevent unsafe deletion if class assignments or sessions depend on the subject."""
    subject = db.get_or_404(Subject, subject_id)

    if subject.sessions or subject.class_links:
        flash(
            f"Cannot delete subject '{subject.subject_code}' because it is assigned to "
            "classes or has attendance sessions. Deactivate or unassign it first.",
            "warning",
        )
        return redirect(url_for("subjects.list_subjects"))

    try:
        code = subject.subject_code
        db.session.delete(subject)
        db.session.commit()
        flash(f"Subject '{code}' deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Cannot delete subject due to existing database references.", "danger")

    return redirect(url_for("subjects.list_subjects"))
