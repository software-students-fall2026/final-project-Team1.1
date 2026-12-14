import re

import pytest

from database import authenticate_user, create_user

USER = {
    "name": "Ben",
    "email": "ben@nyu.edu",
    "password": "dormlife1",
    "confirm_password": "dormlife1",
    "terms": "1",
}


def csrf_token(client, path):
    page = client.get(path).get_data(as_text=True)
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', page)
    if match:
        return match.group(1)
    page = client.get("/").get_data(as_text=True)
    return re.search(r'name="csrf_token"\s+value="([^"]+)"', page).group(1)


def post_form(client, path, **fields):
    fields.setdefault("csrf_token", csrf_token(client, path))
    return client.post(path, data=fields)


def test_create_user_hashes_password_and_lowercases_email(db):
    create_user(db, **dict(USER, email="  Ben@NYU.edu "))
    user = db.users.find_one()
    assert user["email"] == "ben@nyu.edu"
    assert user["password_hash"] != USER["password"]
    assert authenticate_user(db, "BEN@nyu.edu", "dormlife1")["name"] == "Ben"


@pytest.mark.parametrize("field, value, message", [
    ("name", "B", "between 2 and 40"),
    ("email", "ben@nyu", "valid email"),
    ("password", "short1", "at least 8"),
    ("password", "onlyletters", "a letter and a number"),
    ("confirm_password", "different1", "must match"),
    ("terms", "", "Accept the terms"),
])
def test_create_user_rejects_bad_input(db, field, value, message):
    with pytest.raises(ValueError, match=message):
        create_user(db, **dict(USER, **{field: value}))
    assert db.users.count_documents({}) == 0


def test_signup_creates_account(client, db):
    response = post_form(client, "/signup", **USER)
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert db.users.count_documents({"email": "ben@nyu.edu"}) == 1


def test_signup_rejects_duplicate_email(client, db):
    create_user(db, **USER)
    response = post_form(client, "/signup", **USER)
    assert response.status_code == 400
    assert "already uses that email" in response.get_data(as_text=True)


def test_signup_keeps_typed_values_after_error(client):
    response = post_form(client, "/signup", **dict(USER, confirm_password="nope12345"))
    page = response.get_data(as_text=True)
    assert response.status_code == 400
    assert 'value="Ben"' in page
    assert 'value="ben@nyu.edu"' in page
    assert "dormlife1" not in page


def test_signup_requires_all_fields(client, db):
    response = post_form(client, "/signup", **dict(USER, name=""))
    assert response.status_code == 400
    assert db.users.count_documents({}) == 0


@pytest.mark.parametrize("path", ["/signup", "/login"])
def test_forms_reject_bad_csrf_token(client, db, path):
    response = post_form(client, path, csrf_token="forged", **USER)
    assert response.status_code == 403
    assert db.users.count_documents({}) == 0


def test_login_with_valid_credentials(client, db):
    create_user(db, **USER)
    response = post_form(client, "/login", email="BEN@nyu.edu", password="dormlife1")
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["user_id"] == str(db.users.find_one()["_id"])


def test_login_rejects_wrong_password(client, db):
    create_user(db, **USER)
    response = post_form(client, "/login", email="ben@nyu.edu", password="wrongpass1")
    page = response.get_data(as_text=True)
    assert response.status_code == 401
    assert "Invalid email or password" in page
    assert 'value="ben@nyu.edu"' in page


def test_login_requires_email_and_password(client):
    response = post_form(client, "/login", email="ben@nyu.edu", password="")
    assert response.status_code == 400
