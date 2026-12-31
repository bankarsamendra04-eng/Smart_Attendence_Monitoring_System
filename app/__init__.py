"""Flask application factory and initialization."""

import os
import click
from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine

from app.config import config_by_name
from app.extensions import csrf, db, login_manager

_INSECURE_SECRET_KEYS = {
    "",
    "dev-fallback-secret-key",
    "change-this-to-a-random-secret-key",
}


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    """Enable SQLite foreign key constraints on SQLite connections only."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "default")

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_by_name.get(config_name, config_by_name["default"]))

    if config_name == "production":
        secret_key = (app.config.get("SECRET_KEY") or "").strip()
        if secret_key in _INSECURE_SECRET_KEYS:
            raise RuntimeError(
                "SECRET_KEY environment variable must be set to a secure value in production."
            )

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    cors_origins = app.config.get("CORS_ORIGINS") or []
    if cors_origins:
        CORS(
            app,
            resources={
                r"/api/*": {
                    "origins": cors_origins,
                    "allow_headers": ["Content-Type", "Authorization"],
                    "expose_headers": ["Content-Disposition"],
                }
            },
            supports_credentials=False,
        )

    from app import models  # noqa: F401
    from app.models.admin import Admin

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(Admin, int(user_id))

    from app.routes.attendance import attendance_bp
    from app.routes.auth import auth_bp
    from app.routes.classes import classes_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.enrollment import enrollment_bp
    from app.routes.recognition import recognition_bp
    from app.routes.reports import reports_bp
    from app.routes.students import students_bp
    from app.routes.subjects import subjects_bp
    from app.services.report_service import format_local_dt

    app.register_blueprint(attendance_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(classes_bp)
    app.register_blueprint(subjects_bp)
    app.register_blueprint(enrollment_bp)
    app.register_blueprint(recognition_bp)
    app.register_blueprint(reports_bp)

    from app.api import api_bp

    csrf.exempt(api_bp)
    app.register_blueprint(api_bp)

    @app.template_filter("local_dt")
    def local_dt_filter(dt, fmt="%Y-%m-%d %H:%M"):
        return format_local_dt(dt, fmt)

    @app.after_request
    def _add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.route("/health", methods=["GET"])
    def health_check():
        """Return service and database health status without exposing internals."""
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": "connected"}), 200
        except Exception:
            db.session.rollback()
            return jsonify({"status": "degraded", "database": "unavailable"}), 503

    with app.app_context():
        db.create_all()
        if db.engine.dialect.name == "sqlite":
            _apply_safe_sqlite_migrations()

    _register_cli_commands(app)
    return app


def _apply_safe_sqlite_migrations() -> None:
    """Non-destructively add Stage 4 columns to existing SQLite tables if missing."""
    inspector = inspect(db.engine)
    migrations = {
        "classes": ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        "subjects": ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
        "students": ("enrollment_date", "DATE"),
    }
    for table_name, (col_name, col_def) in migrations.items():
        if inspector.has_table(table_name):
            cols = {c["name"] for c in inspector.get_columns(table_name)}
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                )
                if table_name == "students" and col_name == "enrollment_date":
                    db.session.execute(
                        text("UPDATE students SET enrollment_date = DATE('now') WHERE enrollment_date IS NULL")
                    )
                db.session.commit()

    extra_cols = [
        ("students", "consent_timestamp", "DATETIME"),
        ("face_embeddings", "image_hash", "VARCHAR(64)"),
    ]
    for table_name, col_name, col_def in extra_cols:
        if inspector.has_table(table_name):
            cols = {c["name"] for c in inspector.get_columns(table_name)}
            if col_name not in cols:
                db.session.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                )
                db.session.commit()

    if inspector.has_table("face_embeddings"):
        db.session.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_student_embedding_hash "
                "ON face_embeddings (student_id, image_hash)"
            )
        )
        db.session.commit()

    # Stage 7: Make recognition_logs.session_id nullable for standalone test logs
    if inspector.has_table("recognition_logs"):
        cols = {c["name"]: c for c in inspector.get_columns("recognition_logs")}
        if "session_id" in cols and not cols["session_id"].get("nullable", True):
            db.session.execute(text("PRAGMA foreign_keys=OFF"))
            db.session.execute(
                text(
                    """
                    CREATE TABLE recognition_logs_new (
                        id INTEGER PRIMARY KEY,
                        session_id INTEGER REFERENCES class_sessions(id) ON DELETE CASCADE,
                        student_id INTEGER REFERENCES students(id) ON DELETE SET NULL,
                        event_type VARCHAR(30) NOT NULL,
                        confidence_score FLOAT,
                        message VARCHAR(255),
                        detected_at DATETIME NOT NULL
                    )
                    """
                )
            )
            db.session.execute(
                text(
                    "INSERT INTO recognition_logs_new "
                    "SELECT id, session_id, student_id, event_type, confidence_score, message, detected_at "
                    "FROM recognition_logs"
                )
            )
            db.session.execute(text("DROP TABLE recognition_logs"))
            db.session.execute(text("ALTER TABLE recognition_logs_new RENAME TO recognition_logs"))
            db.session.execute(
                text("CREATE INDEX IF NOT EXISTS ix_recognition_logs_session_id ON recognition_logs (session_id)")
            )
            db.session.execute(
                text("CREATE INDEX IF NOT EXISTS ix_recognition_logs_detected_at ON recognition_logs (detected_at)")
            )
            db.session.commit()
            db.session.execute(text("PRAGMA foreign_keys=ON"))
            db.session.commit()


def _register_cli_commands(app: Flask) -> None:
    """Register Flask CLI helper commands."""

    @app.cli.command("init-db")
    def init_db_command():
        """Initialize database tables."""
        db.create_all()
        click.echo("Initialized the SQLite database.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True, help="Admin login username")
    @click.option("--full-name", prompt=True, help="Admin full name")
    @click.option("--email", prompt=True, help="Admin email address")
    @click.option(
        "--password",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="Admin password",
    )
    def create_admin_command(username: str, full_name: str, email: str, password: str):
        """Create a new administrator account."""
        from app.models.admin import Admin

        if Admin.query.filter(
            (Admin.username == username) | (Admin.email == email)
        ).first():
            click.echo("Error: An admin with that username or email already exists.")
            return

        admin = Admin(username=username, full_name=full_name, email=email)
        admin.set_password(password)
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Admin '{username}' created successfully.")
