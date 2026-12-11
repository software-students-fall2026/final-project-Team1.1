
import os
import sys
import secrets
from pathlib import Path

from flask import (
    Flask, render_template, request,
    abort, redirect, url_for, session
)
from dotenv import load_dotenv
from bson import ObjectId
from bson.errors import InvalidId

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
sys.path.insert(0, str(ROOT_DIR))

from database import (
    connect,
    browse_listings,
    CATEGORIES,
    get_listing,
    complete_transaction,
    transaction_history,
    get_transaction,
)

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


# --------------------------------
# Authentication helpers
# --------------------------------

def current_user_id():
    if not app.config["SECRET_KEY"]:
        return None

    user_id = session.get("user_id")

    if not user_id:
        return None

    try:
        return str(ObjectId(user_id))
    except (InvalidId, TypeError):
        return None


def require_login():
    user_id = current_user_id()

    if not user_id:
        abort(401, description="Please log in first.")

    return user_id


def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    return session["csrf_token"]


def validate_csrf():
    submitted = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")

    if not expected or not secrets.compare_digest(
        submitted, expected
    ):
        abort(403, description="Invalid CSRF token.")


def valid_object_id(value):
    try:
        return str(ObjectId(value))
    except (InvalidId, TypeError):
        abort(404)


# --------------------------------
# Homepage
# --------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# --------------------------------
# Browse & Search
# --------------------------------

@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip() or None

    if category is not None and category not in CATEGORIES:
        abort(404)

    db = connect()
    listings = browse_listings(
        db, q=query, category=category
    )

    return render_template(
        "search.html",
        listings=listings,
        query=query,
        selected_category=category,
        categories=CATEGORIES
    )


@app.route("/category/<category>")
def category_page(category):
    if category not in CATEGORIES:
        abort(404)

    db = connect()
    listings = browse_listings(db, category=category)

    return render_template(
        "search.html",
        listings=listings,
        query="",
        selected_category=category,
        categories=CATEGORIES
    )


# --------------------------------
# Purchase confirmation
# --------------------------------

@app.route(
    "/transaction/<listing_id>",
    methods=["GET", "POST"]
)
def transaction_page(listing_id):
    user_id = require_login()
    listing_id = valid_object_id(listing_id)

    db = connect()
    listing = get_listing(db, listing_id)

    if listing is None:
        abort(404, description="Item not found.")

    is_owner = str(listing["seller_id"]) == user_id

    if request.method == "POST":
        validate_csrf()

        if is_owner:
            abort(403, description="Cannot buy your own item.")

        if listing["status"] != "available":
            abort(409, description="Item already sold.")

        result = complete_transaction(
            db,
            listing_id,
            user_id,
            listing["price_cents"]
        )

        if result is None:
            abort(
                409,
                description="Item is no longer available."
            )

        return redirect(
            url_for(
                "transaction_detail",
                listing_id=listing_id
            )
        )

    return render_template(
        "transaction.html",
        listing=listing,
        is_owner=is_owner,
        csrf_token=get_csrf_token()
    )


# --------------------------------
# Transaction history
# --------------------------------

@app.route("/transactions")
def transactions():
    user_id = require_login()

    db = connect()
    listings = transaction_history(db, user_id)

    return render_template(
        "transactions.html",
        listings=listings,
        user_id=user_id
    )


# --------------------------------
# Transaction details
# --------------------------------

@app.route("/transactions/<listing_id>")
def transaction_detail(listing_id):
    user_id = require_login()
    listing_id = valid_object_id(listing_id)

    db = connect()
    listing = get_transaction(
        db, listing_id, user_id
    )

    if listing is None:
        abort(404, description="Transaction not found.")

    return render_template(
        "transaction_detail.html",
        listing=listing,
        user_id=user_id
    )


# --------------------------------
# Run application
# --------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))

    app.run(
        host="127.0.0.1",
        port=port,
        debug=True
    )
