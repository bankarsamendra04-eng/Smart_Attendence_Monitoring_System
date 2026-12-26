"""Pytest fixtures for Stage 3 foundation tests."""

import pytest

from app import create_app
from app.extensions import db
from app.models.admin import Admin


@pytest.fixture()
def app():
    """Create a fresh Flask app with an in-memory SQLite database."""
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


@pytest.fixture()
def admin_user(app):
    """Create and persist a sample administrator account."""
    admin = Admin(
        username="admin",
        full_name="Test Administrator",
        email="admin@example.com",
    )
    admin.set_password("StrongPass123!")
    db.session.add(admin)
    db.session.commit()
    return admin
