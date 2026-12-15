import io

from test_auth import csrf_token, post_form
from test_sessions import log_in

SELL_FORM = {
    "title": "Desk Lamp",
    "description": "brand new",
    "category": "desk-tech",
    "price": "25.00",
    "expires_on": "",
}

def test_sell_redirects(client):
    r = client.get("/sell")
    assert r.status_code == 302

def test_sell_form_renders(client, db):
    log_in(client, db)
    r = client.get("/sell")
    assert r.status_code == 200
    assert b"Sell an Item" in r.data

def test_sell_creates_listing(client, db):
    log_in(client, db)
    r = post_form(client, "/sell", **SELL_FORM)
    assert r.status_code == 302
    assert r.headers["Location"] == "/my-listings"
    listing = db.listings.find_one({"title": "Desk Lamp"})
    assert listing is not None
    assert listing["price_cents"] == 2500
    assert listing["status"] == "available"

def test_sell_missing_fields_rejected(client, db):
    log_in(client, db)
    r = post_form(client, "/sell", title="Lamp")
    assert r.status_code == 400
    assert db.listing.count_documents({}) == 0

def test_sell_invalid_category_rejected(client, db):
    log_in(client, db)
    r= post_form(client, "/sell", **{**SELL_FORM, "category": "bogus"})
    assert r.status_code == 400

def test_sell_negative_price_rejected(client, db):
    log_in(client, db)
    r = post_form(client, "/sell", **{**SELL_FORM, "price": "-5"})
    assert r.status_code == 400

def test_sell_past_expiry_rejected(client, db):
    log_in(client, db)
    r = post_form(client, "/sell", **{**SELL_FORM, "expires_on": "2025-01-01"})
    assert r.status_code == 400

def test_sell_future_expiry_accepted(client, db):
    log_in(client, db)
    r = post_form(client, "/sell", **{**SELL_FORM, "expires_on": "2050-01-01"})
    assert r.status_code == 302
    assert db.listings.find_one({"title": "Desk Lamp"})["expires_at"] is not None

def test_sell_rejects_bad_image_extension(client, db, upload_files):
    log_in(client, db)
    data = dict(SELL_FORM)
    data["csrf_token"] = csrf_token(client, "/sell")
    data["image"] = (io.BytesIO(b"not an image"), "evil.exe")
    r = client.post("/sell", data=data, content_type="multipart/form-data")
    assert r.status_code == 400
    assert db.listings.count_documents({}) == 0

def test_sell_accepts_png_image(client, db, upload_files):
    log_in(client, db)
    data = dict(SELL_FORM)
    data["csrf_token"] = csrf_token(client, "/sell")
    data["image"] = (io.BytesIO(b"\x89PNG\r\n\x1a\n"), "lamp.png")
    r = client.post("/sell", data=data, content_type="multipart/form-data")
    assert r.status_code == 302
    assert len(list(upload_files.iterdir())) == 1
    listing = db.listings.find_one({"title": "Desk Lamp"})
    assert listing["image_url"].startswith("/static/uploads")