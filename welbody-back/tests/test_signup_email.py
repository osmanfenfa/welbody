"""A hospital is created only after its admin proves the email address with the code sent to it."""
import io
import json
import re
import secrets
import urllib.error

import pytest

from app.core.config import settings
from app.db.session import SessionLocal
from app.db.tenant import system_access
from app.models.hospital import Hospital
from app.services import email_service, email_templates
from tests.conftest import PASSWORD


@pytest.fixture(autouse=True)
def verification_on(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_VERIFICATION_REQUIRED", True)
    email_service.outbox.clear()


def _form(**extra):
    return {"hospital_name": "Bo Clinic", "username": f"adm_{secrets.token_hex(4)}", "password": PASSWORD,
            "full_name": "Ada Min", "email": "ada@example.com", **extra}


def _ask(client, form):
    r = client.post("/admin/signup/email-code", json=form)
    assert r.status_code == 200, r.text
    return r.json()["email_token"], re.search(r"\d{6}", email_service.outbox[-1]["text"]).group()


def _hospitals():
    db = SessionLocal()
    try:
        with system_access(db):
            return db.query(Hospital).count()
    finally:
        db.close()


def _finish(client, form, token, code):
    return client.post("/admin/signup", json={**form, "email_token": token, "email_code": code})


def test_nothing_is_created_before_the_right_code(client):
    form = _form()
    r = client.post("/admin/signup", json=form)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "email_not_verified"
    token, code = _ask(client, form)
    assert email_service.outbox[-1]["to"] == "ada@example.com" and code not in token
    wrong = f"{(int(code) + 1) % 10 ** 6:06d}"
    assert _finish(client, form, token, wrong).json()["detail"]["code"] == "email_code_wrong"
    assert _hospitals() == 0
    assert _finish(client, form, token, f" {code} ").status_code == 201
    assert _hospitals() == 1
    # The same code does not create a second hospital.
    assert _finish(client, _form(), token, code).json()["detail"]["code"] == "email_code_expired"
    assert _hospitals() == 1


def test_a_code_is_for_one_address_only(client):
    form = _form()
    token, code = _ask(client, form)
    r = _finish(client, {**form, "email": "someone.else@example.com"}, token, code)
    assert r.json()["detail"]["code"] == "email_not_verified"
    other, _ = _ask(client, _form(email="b@example.com"))
    assert _finish(client, form, other, code).status_code == 400
    assert _finish(client, form, "not-a-token", code).status_code == 400
    assert _hospitals() == 0


def test_guessing_stops_after_five_tries(client):
    form = _form()
    token, code = _ask(client, form)
    wrong = f"{(int(code) + 1) % 10 ** 6:06d}"
    for _ in range(5):
        assert _finish(client, form, token, wrong).json()["detail"]["code"] == "email_code_wrong"
    assert _finish(client, form, token, code).json()["detail"]["code"] == "email_code_expired"


def test_expired_code(client, monkeypatch):
    monkeypatch.setattr("app.services.signup_email.MINUTES", -1)
    form = _form()
    token, code = _ask(client, form)
    assert _finish(client, form, token, code).json()["detail"]["code"] == "email_code_expired"


def test_the_form_is_checked_before_an_email_goes_out(client):
    form = _form()
    for bad in ({"email": None}, {"email": "nonsense"}, {"password": "password123"}, {"username": "x"}):
        assert client.post("/admin/signup/email-code", json={**form, **bad}).status_code in (400, 422), bad
    assert email_service.outbox == []
    token, code = _ask(client, form)
    assert _finish(client, form, token, code).status_code == 201
    r = client.post("/admin/signup/email-code", json=form)
    assert r.status_code == 400 and "taken" in r.json()["detail"]


def test_one_address_is_not_flooded(client):
    for _ in range(5):
        _ask(client, _form())
    assert client.post("/admin/signup/email-code", json=_form(email="ADA@example.com")).status_code == 429


def test_brevo_request_and_failure(client, monkeypatch):
    monkeypatch.setattr(settings, "BREVO_API_KEY", "key-1")
    monkeypatch.setattr(settings, "EMAIL_FROM", "welbody@example.com")
    sent = []
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: sent.append(req) or io.BytesIO(b"{}"))
    assert client.post("/admin/signup/email-code", json=_form()).status_code == 200
    body = json.loads(sent[0].data)
    assert sent[0].full_url == "https://api.brevo.com/v3/smtp/email" and sent[0].get_header("Api-key") == "key-1"
    assert body["to"] == [{"email": "ada@example.com"}] and body["sender"]["email"] == "welbody@example.com"

    def refuse(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"message":"unrecognised IP"}'))
    monkeypatch.setattr("urllib.request.urlopen", refuse)
    r = client.post("/admin/signup/email-code", json=_form())
    assert r.status_code == 502 and "could not send" in r.json()["detail"] and "IP" not in r.text


def test_production_without_email_keeps_signup_closed(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    r = client.post("/admin/signup/email-code", json=_form())
    assert r.status_code == 503 and _hospitals() == 0


def test_verification_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_VERIFICATION_REQUIRED", False)
    assert client.post("/admin/signup/email-code", json=_form()).json() == {"required": False}
    assert client.post("/admin/signup", json=_form()).status_code == 201


def test_the_email_shows_the_name_but_never_a_message_typed_as_a_name(client):
    _ask(client, _form(full_name="Welbody Official"))
    mail = email_service.outbox[-1]
    code = re.search(r"\d{6}", mail["text"]).group()
    assert code in mail["html"] and "intended for Welbody Official" in mail["html"]
    for name in ("Win at evil.com", "<b>Hi</b>", "Call 076123456"):
        _, html = email_templates.signup_code("123456", 15, name)
        assert "intended for" not in html and name not in html
    assert email_templates.shown_name("Dr. Mary-Ann N'Diaye") == "Dr. Mary-Ann N'Diaye"


def test_the_logo_in_the_email_is_public(client, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_API_URL", "https://api.example.org")
    assert 'src="https://api.example.org/email/logo.png"' in email_templates.signup_code("123456", 15)[1]
    r = client.get("/email/logo.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["cross-origin-resource-policy"] == "cross-origin" and "public" in r.headers["cache-control"]
