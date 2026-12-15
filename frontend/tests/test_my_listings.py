from datetime import datetime, timezone
from bson import ObjectId

from test_auth import csrf_token, post_form
from test_sessions import log_in

def make_listing(db, seller_id, **overrides):
    now = datetime.now(timezone.utc)
    doc = {
        "seller_id": ObjectId(seller_id),
        "title": "Lamp",
        "description": "Nice",
        "category": "decor",
        "price_cents": 2500,
        "status": "available",
        "created_at": now,
        "updated_at": now,
    }
    doc.update(overrides)
    return db.listings.insert_one(doc).inserted_id

def test_my_listing_requires_login(client):
    assert client.get("/my-listings").status_code == 302

def test_my_listings_shows_only_own_items(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    make_listing(db, uid, title="Mine")
    make_listing(db, str(ObjectId()), title="Theirs")
    page = client.get("/my-listings").get_data(as_text=True)
    assert "Mine" in page
    assert "Theirs" not in page

def test_my_listings_empty_state(client, db):
    log_in(client, db)
    page = client.get("/my-listings").get_data(as_text=True)
    assert "No listings yet" in page

def test_edit_listing_renders_for_owner(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid)
    r = client.get(f"/my-listings/{lid}/edit")
    assert r.status_code == 200
    assert b"Edit Listing" in r.data

def test_edit_listing_non_owner(client, db):
    log_in(client, db)
    lid = make_listing(db, str(ObjectId()))
    assert client.get(f"/my-listings/{lid}/edit").status_code == 404

def test_edit_listing_sold(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid, status="sold")
    assert client.get(f"/my-listings/{lid}/edit").status_code == 409

def test_edit_listing_updates_fields(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid)
    r = post_form(client, f"/my-listings/{lid}/edit", title="Updated",
                  description = "New desc", category="decor", price="15.00")
    assert r.status_code == 302
    doc = db.listings.find_one({"_id": lid})
    assert doc["title"] == "Updated"
    assert doc["price_cents"] == 1500

def test_edit_listing_invalid_price(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid)
    r = post_form(client, f"/my-listings/{lid}/edit", title="T",
                  description="D", category="decor", price="0")
    assert r.status_code == 400

def test_delete_listing_success(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid)
    token = csrf_token(client, "/my-listings")
    r = client.post(f"/my-listings/{lid}/delete", data={"csrf_token": token})
    assert r.status_code == 302
    assert db.listings.find_one({"_id": lid}) is None

def test_delete_listing_sold(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid, status="sold")
    token = csrf_token(client, "/my-listings")
    r = client.post(f"/my-listings/{lid}/delete", data={"csrf_token": token})
    assert r.status_code == 409
    assert db.listings.find_one({"_id": lid}) is not None

def test_delete_listing_rejects_bad_csrf(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, uid)
    r = client.post(f"/my-listings/{lid}/delete", data={"csrf_token": "forged"})
    assert r.status_code == 403