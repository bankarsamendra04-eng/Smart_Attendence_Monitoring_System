"""Student management CRUD, search, filter, and safe deletion routes."""

from datetime import date
import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.academic import ClassRoom
from app.models.student import Student

students_bp = Blueprint("students", __name__, url_prefix="/students")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _parse_student_form(form):
    """Extract and validate student form fields."""
    roll_number = form.get("roll_number", "").strip().upper()
    full_name = form.get("full_name", "").strip()
    email = form.get("email", "").strip().lower() or None
    phone = form.get("phone", "").strip() or None
    class_id_raw = form.get("class_id", "").strip()
    enrollment_date_raw = form.get("enrollment_date", "").strip()
    is_active = form.get("is_active") == "on"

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

    return {
        "roll_number": roll_number,
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "class_id": class_id,
        "enrollment_date": enrollment_date,
        "is_active": is_active,
    }, errors


@students_bp.route("/")
@login_required
def list_students():
    """List students with search and class/status filtering."""
    q = request.args.get("q", "").strip()
    class_id = request.args.get("class_id", "").strip()
    status = request.args.get("status", "all").strip().lower()

    query = Student.query.join(ClassRoom)

    if q:
        like_term = f"%{q}%"
        query = query.filter(
            (Student.roll_number.ilike(like_term)) | (Student.full_name.ilike(like_term))
        )

    if class_id:
        try:
            query = query.filter(Student.class_id == int(class_id))
        except ValueError:
            flash("Invalid class filter ignored.", "warning")

    if status == "active":
        query = query.filter(Student.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(Student.is_active.is_(False))

    students = query.order_by(Student.roll_number.asc()).all()
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()

    return render_template(
        "students/list.html",
        students=students,
        classes=classes,
        q=q,
        selected_class_id=class_id,
        selected_status=status,
    )


@students_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_student():
    """Register a new student."""
    classes = ClassRoom.query.filter_by(is_active=True).order_by(ClassRoom.class_code.asc()).all()

    if request.method == "POST":
        data, errors = _parse_student_form(request.form)

        if Student.query.filter_by(roll_number=data["roll_number"]).first():
            errors.append(f"Enrollment number '{data['roll_number']}' already exists.")
        if data["email"] and Student.query.filter_by(email=data["email"]).first():
            errors.append(f"Email '{data['email']}' is already registered to another student.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "students/form.html",
                mode="add",
                classes=classes,
                form_data=request.form,
                today_iso=date.today().isoformat(),
            ), 400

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
            flash(f"Student '{student.full_name}' ({student.roll_number}) added successfully.", "success")
            return redirect(url_for("students.list_students"))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error: duplicate enrollment number or email.", "danger")

    return render_template(
        "students/form.html",
        mode="add",
        classes=classes,
        form_data={},
        today_iso=date.today().isoformat(),
    )


@students_bp.route("/<int:student_id>")
@login_required
def student_detail(student_id: int):
    """Display details for a single student."""
    student = db.get_or_404(Student, student_id)
    return render_template("students/detail.html", student=student)


@students_bp.route("/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id: int):
    """Update an existing student's profile."""
    student = db.get_or_404(Student, student_id)
    classes = ClassRoom.query.order_by(ClassRoom.class_code.asc()).all()

    if request.method == "POST":
        data, errors = _parse_student_form(request.form)

        dup_roll = Student.query.filter(
            Student.roll_number == data["roll_number"], Student.id != student.id
        ).first()
        if dup_roll:
            errors.append(f"Enrollment number '{data['roll_number']}' is already in use.")

        if data["email"]:
            dup_email = Student.query.filter(
                Student.email == data["email"], Student.id != student.id
            ).first()
            if dup_email:
                errors.append(f"Email '{data['email']}' is already in use.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "students/form.html",
                mode="edit",
                student=student,
                classes=classes,
                form_data=request.form,
                today_iso=date.today().isoformat(),
            ), 400

        student.roll_number = data["roll_number"]
        student.full_name = data["full_name"]
        student.email = data["email"]
        student.phone = data["phone"]
        student.class_id = data["class_id"]
        student.enrollment_date = data["enrollment_date"]
        student.is_active = data["is_active"]

        try:
            db.session.commit()
            flash(f"Student '{student.full_name}' updated successfully.", "success")
            return redirect(url_for("students.student_detail", student_id=student.id))
        except IntegrityError:
            db.session.rollback()
            flash("Database integrity error while updating student.", "danger")

    return render_template(
        "students/form.html",
        mode="edit",
        student=student,
        classes=classes,
        form_data={},
        today_iso=date.today().isoformat(),
    )


@students_bp.route("/<int:student_id>/toggle-status", methods=["POST"])
@login_required
def toggle_student_status(student_id: int):
    """Activate or deactivate a student."""
    student = db.get_or_404(Student, student_id)
    student.is_active = not student.is_active
    db.session.commit()
    state = "activated" if student.is_active else "deactivated"
    flash(f"Student '{student.full_name}' has been {state}.", "info")
    return redirect(url_for("students.list_students"))


@students_bp.route("/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id: int):
    """Safely delete a student only if no attendance or biometric records exist."""
    student = db.get_or_404(Student, student_id)

    if student.attendance_records or student.embeddings:
        flash(
            f"Cannot delete '{student.full_name}' because attendance or biometric records exist. "
            "Deactivate the student instead.",
            "warning",
        )
        return redirect(url_for("students.student_detail", student_id=student.id))

    try:
        name = student.full_name
        db.session.delete(student)
        db.session.commit()
        flash(f"Student '{name}' deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Cannot delete student due to existing database references.", "danger")

    return redirect(url_for("students.list_students"))
