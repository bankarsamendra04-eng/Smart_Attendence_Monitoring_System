"""JWT authentication helpers and /api/auth endpoints."""

from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from flask import current_app, g, jsonify, request

from app.api import api_bp
from app.extensions import db
from app.models.admin import Admin


def serialize_admin(admin: Admin) -> dict:
    """Return safe public administrator fields."""
    return {
        "id": admin.id,
        "username": admin.username,
        "full_name": admin.full_name,
        "email": admin.email,
    }


def create_access_token(admin: Admin) -> str:
    """Sign a short-lived HS256 JWT for the authenticated administrator."""
    minutes = int(current_app.config.get("JWT_EXPIRATION_MINUTES", 60))
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(admin.id),
        "username": admin.username,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    """Decode and verify a Bearer JWT, returning payload or None."""
    try:
        return jwt.decode(
            token,
            current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
        )
    except jwt.PyJWTError:
        return None


def api_auth_required(fn):
    """Require a valid Bearer JWT and active Admin account."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "").strip()
        if not auth_header.startswith("Bearer "):
            return jsonify({"ok": False, "error": "Authentication required."}), 401
        token = auth_header[7:].strip()
        payload = decode_access_token(token)
        if not payload or "sub" not in payload:
            return jsonify({"ok": False, "error": "Invalid or expired token."}), 401

        try:
            admin_id = int(payload["sub"])
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid token subject."}), 401

        admin = db.session.get(Admin, admin_id)
        if not admin or not admin.is_active:
            return jsonify({"ok": False, "error": "Administrator account inactive or not found."}), 401

        g.current_admin = admin
        return fn(*args, **kwargs)

    return wrapper


@api_bp.route("/auth/login", methods=["POST"])
def api_login():
    """Authenticate an administrator and return a Bearer JWT."""
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")

    if not username or not password:
        return jsonify({"ok": False, "error": "Username and password are required."}), 400

    admin = Admin.query.filter_by(username=username).first()
    if not admin or not admin.is_active or not admin.check_password(password):
        return jsonify({"ok": False, "error": "Invalid username or password."}), 401

    token = create_access_token(admin)
    return (
        jsonify(
            {
                "ok": True,
                "access_token": token,
                "token_type": "Bearer",
                "admin": serialize_admin(admin),
            }
        ),
        200,
    )


@api_bp.route("/auth/logout", methods=["POST"])
@api_auth_required
def api_logout():
    """Acknowledge client-side JWT discard."""
    return jsonify({"ok": True, "message": "Logged out successfully."}), 200


@api_bp.route("/auth/me", methods=["GET"])
@api_auth_required
def api_me():
    """Return the currently authenticated administrator profile."""
    return jsonify({"ok": True, "admin": serialize_admin(g.current_admin)}), 200
