from datetime import datetime, timedelta, timezone
from bson import ObjectId


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_empty_listings(client):
    response = client.get("/api/listings")
    assert response.status_code == 200
    assert response.get_json() == {"listings": []}


def test_listing_json(client, db):
    listing_id = ObjectId()
    seller_id = ObjectId()
    created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db.listings.insert_one({
        "_id": listing_id,
        "seller_id": seller_id,
        "title": "Desk lamp",
        "price_cents": 1200,
        "status": "available",
        "created_at": created_at,
    })
    response = client.get("/api/listings")
    assert response.status_code == 200
    assert response.get_json()["listings"] == [{
        "_id": str(listing_id),
        "seller_id": str(seller_id),
        "title": "Desk lamp",
        "price_cents": 1200,
        "status": "available",
        "created_at": created_at.isoformat(),
    }]


def test_search_filters_by_keyword_and_category(client, db):
    db.listings.insert_many([
        {"title": "Desk lamp", "category": "desk-tech", "status": "available"},
        {"title": "Monitor", "category": "desk-tech", "status": "available"},
        {"title": "Floor lamp", "category": "decor", "status": "available"},
    ])
    response = client.get("/api/listings", query_string={"q": " LAMP ", "category": " desk-tech "})
    assert response.status_code == 200
    assert [item["title"] for item in response.get_json()["listings"]] == ["Desk lamp"]


def test_invalid_category(client):
    response = client.get("/api/listings", query_string={"category": "unknown"})
    assert response.status_code == 404
    assert response.get_json() == {"error": "Invalid category"}


def test_browse_excludes_sold_and_expired_listings(client, db):
    yesterday = datetime.now(timezone.utc) - timedelta(days=1)
    db.listings.insert_many([
        {"title": "Available chair", "status": "available"},
        {"title": "Sold chair", "status": "sold"},
        {"title": "Expired chair", "status": "available", "expires_at": yesterday},
    ])
    response = client.get("/api/listings")
    assert response.status_code == 200
    assert [item["title"] for item in response.get_json()["listings"]] == ["Available chair"]
