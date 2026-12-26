import pytest

from app.core.config import settings
from tests.conftest import PASSWORD, auth

COOKIE = settings.REFRESH_COOKIE_NAME


def _login(client, username, password=PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


def test_login_sets_httponly_refresh_cookie_and_no_refresh_token_in_body(client, hospital_a):
    r = _login(client, hospital_a.admin_username)
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"] and "refresh_token" not in body
    assert body["permissions"] and body["role"] == "ADMIN"
    set_cookie = r.headers["set-cookie"].lower()
    assert f"{COOKIE}=" in set_cookie and "httponly" in set_cookie and "path=/auth" in set_cookie


def test_refresh_rotates_and_reused_token_revokes_the_whole_login(client, hospital_a):
    _login(client, hospital_a.admin_username)
    first = client.cookies.get(COOKIE)

    r = client.post("/auth/refresh")
    assert r.status_code == 200 and r.json()["access_token"]
    second = client.cookies.get(COOKIE)
    assert second and second != first

    # Replaying the already-rotated token looks like theft: it fails, and so does the newer one.
    client.cookies.set(COOKIE, first, path="/auth")
    assert client.post("/auth/refresh").status_code == 401
    client.cookies.set(COOKIE, second, path="/auth")
    assert client.post("/auth/refresh").status_code == 401


def test_logout_ends_the_session(client, hospital_a):
    _login(client, hospital_a.admin_username)
    token = client.cookies.get(COOKIE)
    assert client.post("/auth/logout").status_code == 204
    client.cookies.set(COOKIE, token, path="/auth")
    assert client.post("/auth/refresh").status_code == 401


def test_token_types_cannot_be_swapped(client, hospital_a):
    r = _login(client, hospital_a.admin_username)
    access = r.json()["access_token"]
    refresh = client.cookies.get(COOKIE)
    client.cookies.clear()

    assert client.get("/auth/me", headers=auth(refresh)).status_code == 401
    client.cookies.set(COOKIE, access, path="/auth")
    assert client.post("/auth/refresh").status_code == 401


def test_tampered_or_garbage_token_is_rejected_without_details(client):
    r = client.get("/auth/me", headers=auth("not-a-jwt"))
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid or expired token"


def test_account_locks_after_repeated_failures(client, hospital_a):
    for _ in range(settings.MAX_FAILED_LOGINS):
        assert _login(client, hospital_a.admin_username, "wrong-password").status_code == 401
    # Even the right password is refused while locked.
    r = _login(client, hospital_a.admin_username)
    assert r.status_code == 429


def test_unknown_user_and_wrong_password_look_identical(client, hospital_a):
    a = _login(client, "nobody-here", "whatever-pass")
    b = _login(client, hospital_a.admin_username, "wrong-password")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_deactivated_user_is_locked_out_immediately(client, hospital_a):
    nurse = hospital_a.add_staff("NURSE")
    nurse_headers = hospital_a.login(nurse["username"])
    assert client.get("/auth/me", headers=nurse_headers).status_code == 200

    r = client.put(f"/admin/users/{nurse['user_id']}", headers=hospital_a.admin, json={"is_active": False})
    assert r.status_code == 200
    # The still-unexpired access token stops working at once.
    assert client.get("/auth/me", headers=nurse_headers).status_code == 401


def test_role_change_takes_effect_immediately_and_ends_sessions(client, hospital_a):
    staff = hospital_a.add_staff("TRIAGE")
    _login(client, staff["username"])
    staff_refresh = client.cookies.get(COOKIE)
    client.cookies.clear()
    r = client.put(f"/admin/users/{staff['user_id']}/role", headers=hospital_a.admin, json={"role": "LAB_TECHNICIAN"})
    assert r.status_code == 200
    client.cookies.set(COOKIE, staff_refresh, path="/auth")
    assert client.post("/auth/refresh").status_code == 401


def test_admin_cannot_demote_or_deactivate_themselves(client, hospital_a):
    me = client.get("/auth/me", headers=hospital_a.admin).json()
    r = client.put(f"/admin/users/{me['user_id']}", headers=hospital_a.admin, json={"is_active": False})
    assert r.status_code == 400


def test_legacy_header_impersonation_route_is_gone(client):
    r = client.get("/users/", headers={"X-User-Id": "x", "X-User-Role": "ADMIN"})
    assert r.status_code == 404
    r = client.post("/users/", headers={"X-User-Id": "x", "X-User-Role": "ADMIN"}, json={"username": "evil"})
    assert r.status_code == 404


def test_every_non_public_route_requires_a_token(app, client):
    """Guard against new endpoints being added without authentication."""
    public = {"/", "/health", "/auth/login", "/auth/badge-login", "/auth/refresh", "/auth/logout", "/admin/login", "/admin/signup", "/admin/signup/email-code",
              "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect",
              # The second sign-in step: protected by the short-lived mfa_token in the body instead.
              "/auth/mfa/setup", "/auth/mfa/enable", "/auth/mfa/verify",
              # Anyone holding a training certificate can check it (shows only what the certificate prints).
              "/training/verify/{code}",
              # The Welbody logo shown in emails.
              "/email/logo.png"}
    from tests.conftest import all_routes
    unprotected = []
    for route in all_routes(app):
        path = getattr(route, "path", None)
        if not path or path in public:
            continue
        for method in getattr(route, "methods", set()) - {"HEAD", "OPTIONS"}:
            url = path.replace("{", "").replace("}", "")  # fill path params with their own names
            r = client.request(method, url)
            if r.status_code not in (401, 403):
                unprotected.append((method, path, r.status_code))
    assert unprotected == []


@pytest.mark.parametrize("secret", ["", "change-this-in-production", "short"])
def test_app_refuses_to_start_with_weak_secret(monkeypatch, secret):
    from app.core.config import ConfigError, Settings
    monkeypatch.setenv("JWT_SECRET_KEY", secret)
    with pytest.raises(ConfigError):
        Settings()
