"""Class management CRUD and student-roster routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.academic import ClassRoom
from app.models.student import Student

classes_bp = Blueprint("classes", __name__, url_prefix="/classes")


def _parse_class_form(form):
    """Extract and validate class form fields."""
    class_code = form.get("class_code", "").strip().upper()
    class_name = form.get("class_name", "").strip()
    department = form.get("department", "").strip()
    semester = form.get("semester", "").strip() or None
    is_active = form.get("is_active") == "on"

    errors = []
    if not class_code:
        errors.append("Class code is required.")
    if not class_name:
        errors.append("Class name is required.")
    if not department:
        errors.append("Department is required.")

    return {
        "class_code": class_code,
        "class_name": class_name,
        "department": department,
        "semester": semester,
        "is_active": is_active,
    }, errors


@classes_bp.route("/")
@login_required
def list_classes():
    """List all academic classes."""
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()
    return render_template("classes/list.html", classes=classes)


@classes_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_class():
    """Create a new class."""
    if request.method == "POST":
        data, errors = _parse_class_form(request.form)

        if ClassRoom.query.filter_by(class_code=data["class_code"]).first():
            errors.append(f"Class code '{data['class_code']}' already exists.")
        if ClassRoom.query.filter(ClassRoom.class_name.ilike(data["class_name"])).first():
            errors.append(f"Class name '{data['class_name']}' already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("classes/form.html", mode="add", form_data=request.form), 400

        classroom = ClassRoom(
            class_code=data["class_code"],
            class_name=data["class_name"],
            department=data["department"],
            semester=data["semester"],
            is_active=True,
        )
        try:
            db.session.add(classroom)
            db.session.commit()
            flash(f"Class '{classroom.class_code}' created successfully.", "success")
            return redirect(url_for("classes.list_classes"))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error: duplicate class code or name.", "danger")

    return render_template("classes/form.html", mode="add", form_data={})


@classes_bp.route("/<int:class_id>")
@login_required
def class_detail(class_id: int):
    """View class details, enrolled students, and assigned subjects."""
    classroom = db.get_or_404(ClassRoom, class_id)
    students = (
        Student.query.filter_by(class_id=classroom.id)
        .order_by(Student.roll_number.asc())
        .all()
    )
    return render_template(
        "classes/detail.html", classroom=classroom, students=students
    )


@classes_bp.route("/<int:class_id>/edit", methods=["GET", "POST"])
@login_required
def edit_class(class_id: int):
    """Edit an existing class."""
    classroom = db.get_or_404(ClassRoom, class_id)

    if request.method == "POST":
        data, errors = _parse_class_form(request.form)

        if ClassRoom.query.filter(
            ClassRoom.class_code == data["class_code"], ClassRoom.id != classroom.id
        ).first():
            errors.append(f"Class code '{data['class_code']}' is already in use.")

        if ClassRoom.query.filter(
            ClassRoom.class_name.ilike(data["class_name"]), ClassRoom.id != classroom.id
        ).first():
            errors.append(f"Class name '{data['class_name']}' is already in use.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "classes/form.html", mode="edit", classroom=classroom, form_data=request.form
            ), 400

        classroom.class_code = data["class_code"]
        classroom.class_name = data["class_name"]
        classroom.department = data["department"]
        classroom.semester = data["semester"]
        classroom.is_active = data["is_active"]

        try:
            db.session.commit()
            flash(f"Class '{classroom.class_code}' updated successfully.", "success")
            return redirect(url_for("classes.class_detail", class_id=classroom.id))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error while updating class.", "danger")

    return render_template(
        "classes/form.html", mode="edit", classroom=classroom, form_data={}
    )


@classes_bp.route("/<int:class_id>/toggle-status", methods=["POST"])
@login_required
def toggle_class_status(class_id: int):
    """Activate or deactivate a class."""
    classroom = db.get_or_404(ClassRoom, class_id)
    classroom.is_active = not classroom.is_active
    db.session.commit()
    state = "activated" if classroom.is_active else "deactivated"
    flash(f"Class '{classroom.class_code}' has been {state}.", "info")
    return redirect(url_for("classes.list_classes"))


@classes_bp.route("/<int:class_id>/delete", methods=["POST"])
@login_required
def delete_class(class_id: int):
    """Prevent unsafe deletion if students, subject links, or sessions depend on the class."""
    classroom = db.get_or_404(ClassRoom, class_id)

    if classroom.students or classroom.subject_links or classroom.sessions:
        flash(
            f"Cannot delete class '{classroom.class_code}' because it has associated "
            "students, subjects, or sessions. Deactivate the class instead.",
            "warning",
        )
        return redirect(url_for("classes.list_classes"))

    try:
        code = classroom.class_code
        db.session.delete(classroom)
        db.session.commit()
        flash(f"Class '{code}' deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Cannot delete class due to existing database references.", "danger")

    return redirect(url_for("classes.list_classes"))
