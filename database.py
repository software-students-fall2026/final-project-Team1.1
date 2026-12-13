import hashlib
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from dotenv import load_dotenv
from bson import ObjectId
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv(Path(__file__).with_name(".env"), override=False)

CATEGORIES = (
    "furniture",
    "appliances",
    "bedding",
    "desk-tech",
    "storage",
    "decor",
    "cleaning",
)
PUBLIC_LISTING = {"sale": 0}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
RESET_LINK_LIFETIME = timedelta(minutes=30)


def connect():
    client = MongoClient(os.environ["MONGO_URI"],
                         tz_aware=True, serverSelectionTimeoutMS=5000)
    db = client[os.getenv("MONGO_DB", "dorm_market")]
    initialize(db)
    return db


def initialize(db):
    db.users.create_index("email", unique=True)
    db.listings.create_index([("status", 1), ("created_at", -1)])
    db.listings.create_index([("seller_id", 1), ("created_at", -1)])
    db.listings.create_index([("sale.buyer_id", 1), ("sale.completed_at", -1)])
    db.password_resets.create_index("token_hash", unique=True)
    db.password_resets.create_index("expires_at", expireAfterSeconds=0)


def validate_password(password, confirm_password):
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must include a letter and a number.")
    if password != confirm_password:
        raise ValueError("Passwords must match.")


def validate_signup(name, email, password, confirm_password, terms):
    if not 2 <= len(name) <= 40:
        raise ValueError("Name must be between 2 and 40 characters.")
    if not EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address.")
    validate_password(password, confirm_password)
    if terms != "1":
        raise ValueError("Accept the terms to create an account.")


def create_user(db, name, email, password, confirm_password, terms):
    name = name.strip()
    email = email.strip().lower()
    validate_signup(name, email, password, confirm_password, terms)
    user = {"name": name, "email": email,
            "password_hash": generate_password_hash(password),
            "created_at": datetime.now(timezone.utc)}
    try:
        return db.users.insert_one(user).inserted_id
    except DuplicateKeyError as error:
        raise ValueError("An account already uses that email.") from error


def authenticate_user(db, email, password):
    user = db.users.find_one({"email": email.strip().lower()})
    if user and check_password_hash(user["password_hash"], password):
        return {"_id": user["_id"], "name": user["name"], "email": user["email"]}
    return None


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_password_reset(db, email):
    user = db.users.find_one({"email": email.strip().lower()})
    if user is None:
        return None
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.password_resets.delete_many({"user_id": user["_id"]})
    db.password_resets.insert_one({"user_id": user["_id"], "token_hash": hash_token(token),
                                   "created_at": now, "expires_at": now + RESET_LINK_LIFETIME})
    return token


def find_password_reset(db, token):
    return db.password_resets.find_one({"token_hash": hash_token(token),
                                        "expires_at": {"$gt": datetime.now(timezone.utc)}})


def use_password_reset(db, token, password, confirm_password):
    reset = find_password_reset(db, token)
    if reset is None:
        raise ValueError("This reset link is invalid or has expired.")
    validate_password(password, confirm_password)
    db.users.update_one({"_id": reset["user_id"]},
                        {"$set": {"password_hash": generate_password_hash(password)}})
    db.password_resets.delete_many({"user_id": reset["user_id"]})


def listing_fields(title, description, category, price, image_url=None, expires_at=None):
    title = title.strip()
    amount = Decimal(str(price))
    fields = {"title": title, "description": description.strip(), "category": category,
            "price_cents": int(amount * 100)}
    if image_url:
        fields["image_url"] = image_url
    if expires_at:
        fields["expires_at"] = expires_at
    return fields


def create_listing(db, seller_id, title, description, category, price, image_url=None, expires_at=None):
    seller = ObjectId(seller_id)
    fields = listing_fields(title, description, category, price, image_url, expires_at)
    now = datetime.now(timezone.utc)
    fields.update(seller_id=seller, status="available", created_at=now, updated_at=now)
    return db.listings.insert_one(fields).inserted_id


def browse_listings(db, q="", category=None):
    query = {"status": "available"}
    if category is not None:
        query["category"] = category
    if q.strip():
        term = {"$regex": re.escape(q.strip()), "$options": "i"}
        query["$or"] = [{"title": term}, {"description": term}]
    now = datetime.now(timezone.utc)
    query["$and"] = [{"$or": [
        {"expires_at": {"$exists": False}},
        {"expires_at": None},
        {"expires_at": {"$gt": now}},
    ]}]
    return list(db.listings.find(query, PUBLIC_LISTING).sort("created_at", -1))


def get_listing(db, listing_id):
    return db.listings.find_one({"_id": ObjectId(listing_id)}, PUBLIC_LISTING)


def seller_listings(db, seller_id):
    return list(db.listings.find({"seller_id": ObjectId(seller_id)}, PUBLIC_LISTING)
                .sort("created_at", -1))


def available_owned_listing(listing_id, seller_id):
    return {"_id": ObjectId(listing_id), "seller_id": ObjectId(seller_id), "status": "available"}


def update_listing(db, listing_id, seller_id, title, description, category, price):
    fields = listing_fields(title, description, category, price)
    fields["updated_at"] = datetime.now(timezone.utc)
    result = db.listings.update_one(available_owned_listing(listing_id, seller_id),
                                    {"$set": fields})
    return result.matched_count == 1


def delete_listing(db, listing_id, seller_id):
    result = db.listings.delete_one(available_owned_listing(listing_id, seller_id))
    return result.deleted_count == 1


def complete_transaction(db, listing_id, buyer_id, expected_price_cents):
    buyer = ObjectId(buyer_id)
    query = {"_id": ObjectId(listing_id), "status": "available", "seller_id": {"$ne": buyer},
             "price_cents": expected_price_cents}
    now = datetime.now(timezone.utc)
    return db.listings.find_one_and_update(
        query, {"$set": {"status": "sold", "updated_at": now,
                         "sale": {"buyer_id": buyer, "completed_at": now}}},
        return_document=ReturnDocument.AFTER,
    )


def participant_query(user_id):
    user = ObjectId(user_id)
    return {"status": "sold", "$or": [{"seller_id": user}, {"sale.buyer_id": user}]}


def transaction_history(db, user_id):
    return list(db.listings.find(participant_query(user_id)).sort("sale.completed_at", -1))


def get_transaction(db, listing_id, user_id):
    query = participant_query(user_id)
    query["_id"] = ObjectId(listing_id)
    return db.listings.find_one(query)


if __name__ == "__main__":
    database = connect()
    print(f"Initialized {database.name}: users, listings")
