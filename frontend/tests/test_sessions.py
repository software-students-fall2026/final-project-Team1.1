from urllib.parse import parse_qs, urlsplit

import pytest
from bson import ObjectId

from database import create_user
from test_auth import USER, post_form


def log_in(client, db, **fields):
    create_user(db, **USER)
    return post_form(client, "/login", email=USER["email"], password=USER["password"], **fields)


def session_cookie(response):
    return next(cookie for cookie in response.headers.getlist("Set-Cookie") if cookie.startswith("session="))


def test_protected_page_redirects_to_login_with_next(client):
    response = client.get("/sell")
    location = urlsplit(response.headers["Location"])
    assert response.status_code == 302
    assert location.path == "/login"
    assert parse_qs(location.query)["next"] == ["/sell"]


def test_login_page_says_why_you_were_sent_there(client):
    page = client.get("/my-listings", follow_redirects=True).get_data(as_text=True)
    assert "Please log in first." in page
    assert 'name="next" value="/my-listings"' in page


def test_protected_post_redirects_to_login_without_next(client):
    response = client.post(f"/my-listings/{ObjectId()}/delete")
    assert response.headers["Location"] == "/login"


def test_login_returns_to_next_page(client, db):
    response = log_in(client, db, next="/my-listings")
    assert response.headers["Location"] == "/my-listings"


@pytest.mark.parametrize("target", ["", "https://evil.com", "//evil.com", "/\\evil.com"])
def test_login_ignores_unsafe_next(client, db, target):
    response = log_in(client, db, next=target)
    assert response.headers["Location"] == "/"


def test_next_survives_failed_login(client):
    response = post_form(client, "/login", email="ben@nyu.edu", password="wrongpass1", next="/sell")
    assert 'name="next" value="/sell"' in response.get_data(as_text=True)


def test_remember_me_keeps_session_after_browser_closes(client, db):
    response = log_in(client, db, remember="1")
    assert "Expires=" in session_cookie(response)


def test_session_ends_with_browser_by_default(client, db):
    response = log_in(client, db)
    assert "Expires=" not in session_cookie(response)


@pytest.mark.parametrize("path", ["/login", "/signup"])
def test_logged_in_user_is_sent_home(client, path):
    with client.session_transaction() as session:
        session["user_id"] = str(ObjectId())
    response = client.get(path)
    assert response.headers["Location"] == "/"
