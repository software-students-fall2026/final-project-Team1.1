import smtplib
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

import frontend.app as frontend_app
from database import authenticate_user, create_password_reset, create_user, find_password_reset
from test_auth import USER, post_form


@pytest.fixture
def sent_emails(monkeypatch):
    emails = []
    monkeypatch.setattr(frontend_app, "send_reset_email", lambda to, url: emails.append((to, url)))
    return emails


def reset_token(db):
    create_user(db, **USER)
    return create_password_reset(db, USER["email"])


def test_forgot_password_emails_reset_link(client, db, sent_emails):
    create_user(db, **USER)
    response = post_form(client, "/forgot-password", email="Ben@NYU.edu")
    [(to, url)] = sent_emails
    token = url.rsplit("/", 1)[1]
    assert response.headers["Location"] == "/login"
    assert to == "ben@nyu.edu"
    assert url.startswith("http://localhost/reset-password/")
    assert db.password_resets.find_one({"token_hash": token}) is None
    assert find_password_reset(db, token) is not None


def test_forgot_password_looks_the_same_for_unknown_email(client, sent_emails):
    response = post_form(client, "/forgot-password", email="nobody@nyu.edu")
    assert response.headers["Location"] == "/login"
    assert "a reset link is on its way" in client.get("/login").get_data(as_text=True)
    assert sent_emails == []


def test_forgot_password_requires_email(client):
    assert post_form(client, "/forgot-password", email="").status_code == 400


def test_forgot_password_shows_error_when_email_fails(client, db, monkeypatch):
    def fail(to, url):
        raise smtplib.SMTPException("server down")

    monkeypatch.setattr(frontend_app, "send_reset_email", fail)
    create_user(db, **USER)
    response = post_form(client, "/forgot-password", email="ben@nyu.edu")
    assert response.status_code == 503
    assert "Try again later" in response.get_data(as_text=True)


def test_reset_link_changes_password_once(client, db):
    token = reset_token(db)
    response = post_form(client, f"/reset-password/{token}", password="newpass123", confirm_password="newpass123")
    assert response.headers["Location"] == "/login"
    assert authenticate_user(db, USER["email"], "newpass123") is not None
    assert authenticate_user(db, USER["email"], USER["password"]) is None
    assert client.get(f"/reset-password/{token}").headers["Location"] == "/forgot-password"


def test_reset_rejects_weak_password(client, db):
    token = reset_token(db)
    response = post_form(client, f"/reset-password/{token}", password="weak", confirm_password="weak")
    assert response.status_code == 400
    assert "at least 8" in response.get_data(as_text=True)
    assert find_password_reset(db, token) is not None


def test_expired_or_unknown_link_goes_back_to_forgot_password(client, db):
    token = reset_token(db)
    expired = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.password_resets.update_many({}, {"$set": {"expires_at": expired}})
    for path in [f"/reset-password/{token}", "/reset-password/made-up"]:
        assert client.get(path).headers["Location"] == "/forgot-password"


def test_new_reset_request_replaces_old_link(db):
    old_token = reset_token(db)
    assert find_password_reset(db, create_password_reset(db, USER["email"])) is not None
    assert find_password_reset(db, old_token) is None


def test_reset_link_is_logged_without_smtp(monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    frontend_app.send_reset_email("ben@nyu.edu", "http://localhost/reset-password/abc")
    assert "http://localhost/reset-password/abc" in caplog.text


def test_reset_email_goes_through_smtp_when_configured(monkeypatch):
    smtp = MagicMock()
    monkeypatch.setattr(frontend_app.smtplib, "SMTP", smtp)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USERNAME", "market@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "test-password")
    frontend_app.send_reset_email("ben@nyu.edu", "http://localhost/reset-password/abc")
    server = smtp.return_value.__enter__.return_value
    message = server.send_message.call_args.args[0]
    smtp.assert_called_once_with("smtp.example.com", 587, timeout=10)
    server.login.assert_called_once_with("market@example.com", "test-password")
    assert message["To"] == "ben@nyu.edu"
    assert "http://localhost/reset-password/abc" in message.get_content()
