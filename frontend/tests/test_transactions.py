from datetime import datetime, timezone
from bson import ObjectId

from test_auth import post_form
from test_sessions import log_in

def make_listing(db, **overrides):
    now = datetime.now(timezone.utc)
    doc = {
        "seller_id": ObjectId(),
        "title": "Chair",
        "description": "Nice chair",
        "category": "furniture",
        "price_cents": 2000,
        "status": "available",
        "created_at": now,
        "updated_at": now,
    }
    doc.update(overrides)
    return db.listings.insert_one(doc).inserted_id

def test_transaction_requires_login(client):
    assert client.get(f"/transaction/{ObjectId()}").status_code == 302

def test_transaction_page_renders(client, db):
    log_in(client, db)
    lid = make_listing(db)
    r = client.get(f"/transaction/{lid}")
    assert r.status_code == 200
    assert b"Confirm Purchase" in r.data
    assert b"Chair" in r.data

def test_transaction_owner_sees_notice(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, seller_id = ObjectId(uid))
    r = client.get(f"/transaction/{lid}")
    assert b"cannot purchase your own item" in r.data.lower()

def test_transaction_sold_item_notice(client, db):
    log_in(client, db)
    lid = make_listing(db, status="sold")
    r = client.get(f"/transaction/{lid}")
    assert b"no longer available" in r.data.lower()

def test_transactions_not_found(client, db):
    log_in(client, db)
    assert client.get(f"/transaction/{ObjectId()}").status_code == 404

def test_transaction_post_completes_sale(client, db):
    log_in(client, db)
    lid = make_listing(db)
    r = post_form(client, f"/transaction/{lid}")
    assert r.status_code == 302
    doc = db.listings.find_one({"_id": lid})
    assert doc["status"] == "sold"
    assert doc["sale"]["buyer_id"] is not None

def test_transaction_post_own_item(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    lid = make_listing(db, seller_id = ObjectId(uid))
    r = post_form(client, f"/transaction/{lid}")
    assert r.status_code == 403

def test_transaction_post_sold(client, db):
    log_in(client, db)
    lid = make_listing(db, status="sold")
    r = post_form(client, f"/transaction/{lid}")
    assert r.status_code == 409

def test_transactions_history_requires_login(client):
    assert client.get("/transactions").status_code == 302

def test_transactions_history_empty(client, db):
    log_in(client, db)
    r = client.get("/transactions")
    assert r.status_code == 200
    assert b"No transactions yet" in r.data

def test_transactions_history_shows_sold(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    now = datetime.now(timezone.utc)
    make_listing(
        db,
        seller_id = ObjectId(uid),
        status = "sold",
        sale = {"buyer_id": ObjectId(), "completed_at": now}
    )
    r = client.get("/transactions")
    assert r.status_code == 200
    assert b"Chair" in r.data

def test_transaction_detail_requires_login(client):
    assert client.get(f"/transactions/{ObjectId()}").status_code == 302

def test_transaction_detail_visible_to_seller(client, db):
    log_in(client, db)
    uid = str(db.users.find_one()["_id"])
    now = datetime.now(timezone.utc)
    lid = make_listing(
        db,
        seller_id=ObjectId(uid),
        status = "sold",
        sale = {"buyer_id": ObjectId(), "completed_at": now},
    )
    r = client.get(f"/transactions/{lid}")
    assert r.status_code == 200
    assert b"Transaction Details" in r.data

def test_transaction_detail_for_non_participant(client, db):
    log_in(client, db)
    now = datetime.now(timezone.utc)
    lid = make_listing(
        db,
        seller_id = ObjectId(),
        status = "sold",
        sale = {"buyer_id": ObjectId(), "completed_at": now},
    )
    r = client.get(f"/transactions/{lid}")
    assert r.status_code == 404