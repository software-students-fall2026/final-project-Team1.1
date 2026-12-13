from test_auth import USER, csrf_token, post_form
from test_sessions import log_in


def test_home_shows_login_links_when_logged_out(client):
    page = client.get("/").get_data(as_text=True)
    assert 'href="/login"' in page
    assert 'href="/signup"' in page
    assert "Log Out" not in page


def test_home_shows_account_links_when_logged_in(client, db):
    log_in(client, db)
    page = client.get("/").get_data(as_text=True)
    assert "Hi, Ben" in page
    assert 'href="/my-listings"' in page
    assert 'href="/transactions"' in page
    assert 'action="/logout"' in page
    assert 'href="/login"' not in page


def test_signup_logs_new_user_in(client, db):
    post_form(client, "/signup", **USER)
    with client.session_transaction() as session:
        assert session["user_id"] == str(db.users.find_one()["_id"])
        assert session["user_name"] == "Ben"


def test_logout_clears_session(client, db):
    log_in(client, db)
    response = client.post("/logout", data={"csrf_token": csrf_token(client, "/")})
    assert response.headers["Location"] == "/"
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_logout_rejects_get_and_bad_token(client, db):
    log_in(client, db)
    assert client.get("/logout").status_code == 405
    assert client.post("/logout", data={"csrf_token": "forged"}).status_code == 403
    with client.session_transaction() as session:
        assert "user_id" in session


def test_my_listings_logout_is_a_form(client, db):
    log_in(client, db)
    page = client.get("/my-listings").get_data(as_text=True)
    assert 'action="/logout"' in page
    assert 'href="/logout"' not in page
