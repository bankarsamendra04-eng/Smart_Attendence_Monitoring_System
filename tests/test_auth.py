"""Tests for administrator authentication and protected dashboard routes."""


def test_dashboard_requires_login(client):
    """Unauthenticated requests to /dashboard redirect to login."""
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_login_and_logout_flow(client, admin_user):
    """Valid admin credentials grant access to dashboard and logout clears session."""
    bad_resp = client.post(
        "/auth/login",
        data={"username": "admin", "password": "WrongPassword"},
        follow_redirects=True,
    )
    assert b"Invalid username or password." in bad_resp.data

    ok_resp = client.post(
        "/auth/login",
        data={"username": "admin", "password": "StrongPass123!"},
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    assert b"System Dashboard" in ok_resp.data
    assert b"0.42" in ok_resp.data

    logout_resp = client.post("/auth/logout", follow_redirects=True)
    assert logout_resp.status_code == 200
    assert b"Administrator Login" in logout_resp.data


def test_open_redirect_blocked(client, admin_user):
    """External or protocol-relative ?next= URLs are ignored on login."""
    for malicious_next in ("//evil.com", "https://evil.com/phish"):
        resp = client.post(
            f"/auth/login?next={malicious_next}",
            data={"username": "admin", "password": "StrongPass123!"},
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/dashboard")
        client.post("/auth/logout")
