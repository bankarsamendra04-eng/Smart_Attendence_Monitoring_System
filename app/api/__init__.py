"""Modular REST API blueprint package for decoupled frontend clients."""

from flask import Blueprint

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Register route modules onto api_bp
from app.api import academics, attendance, auth, dashboard, enrollment, recognition, reports  # noqa: E402, F401
