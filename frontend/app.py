
import json
import os
import secrets
import smtplib
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.message import EmailMessage
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from flask import (
    Flask,
    render_template,
    request,
    abort,
    redirect,
    url_for,
    session,
    flash,
)

from dotenv import load_dotenv
from bson import ObjectId
from bson.errors import InvalidId
from werkzeug.utils import secure_filename


# --------------------------------
# Project configuration
# --------------------------------

ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")

sys.path.insert(0, str(ROOT_DIR))


from database import (
    connect,
    CATEGORIES,
    get_listing,
    complete_transaction,
    transaction_history,
    get_transaction,
    create_listing,
    seller_listings,
    create_user,
    authenticate_user,
    create_password_reset,
    find_password_reset,
    use_password_reset,
)


app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)

BACKEND_URL = os.environ.get(
    "BACKEND_URL", "http://127.0.0.1:8000"
).rstrip("/")


def browse_via_backend(query="", category=None):
    params = {"q": query}
    if category:
        params["category"] = category
    url = f"{BACKEND_URL}/api/listings?{urlencode(params)}"
    try:
        with urlopen(url, timeout=5) as response:
            return json.load(response)["listings"]
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        app.logger.error("Backend listing request failed: %s", error)
        abort(502, description="Listing service is unavailable.")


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
        flash("Please log in first.", "error")
        next_url = request.full_path.rstrip("?") if request.method == "GET" else None
        abort(redirect(url_for("login", next=next_url)))

    return user_id


def safe_next_url(target):
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return url_for("home")

    return target


def log_in_user(user_id, name, remember=False):
    session.clear()
    session["user_id"] = str(user_id)
    session["user_name"] = name
    session.permanent = remember


@app.context_processor
def inject_current_user():
    if not current_user_id():
        return {"logged_in": False}

    return {
        "logged_in": True,
        "current_user_name": session.get("user_name", ""),
        "csrf_token": get_csrf_token()
    }


# --------------------------------
# CSRF protection
# --------------------------------

def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    return session["csrf_token"]


def validate_csrf():
    submitted = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")

    if not expected or not secrets.compare_digest(
        submitted,
        expected
    ):
        abort(
            403,
            description="Invalid CSRF token."
        )


# --------------------------------
# Object ID validation
# --------------------------------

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

    listings = browse_via_backend(query, category)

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

    listings = browse_via_backend(category=category)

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
        abort(
            404,
            description="Item not found."
        )

    is_owner = str(listing["seller_id"]) == user_id

    if request.method == "POST":
        validate_csrf()

        if is_owner:
            abort(
                403,
                description="Cannot buy your own item."
            )

        if listing["status"] != "available":
            abort(
                409,
                description="Item already sold."
            )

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
        db,
        listing_id,
        user_id
    )

    if listing is None:
        abort(
            404,
            description="Transaction not found."
        )

    return render_template(
        "transaction_detail.html",
        listing=listing,
        user_id=user_id
    )


# --------------------------------
# Sell an item
# --------------------------------

UPLOAD_DIR = Path(app.static_folder) / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "gif",
    "webp"
}

MAX_IMAGE_BYTES = 5 * 1024 * 1024

app.config["MAX_CONTENT_LENGTH"] = (
    MAX_IMAGE_BYTES + (1024 * 1024)
)


def _save_upload_image(file_storage):
    if file_storage is None or not file_storage.filename:
        return None

    original = secure_filename(file_storage.filename)

    ext = (
        original.rsplit(".", 1)[-1].lower()
        if "." in original
        else ""
    )

    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            "Please upload a PNG, JPG, GIF, or WebP image"
        )

    unique = f"{uuid.uuid4().hex}.{ext}"

    file_storage.save(UPLOAD_DIR / unique)

    return f"/static/uploads/{unique}"


@app.route("/sell", methods=["GET", "POST"])
def sell():
    user_id = require_login()

    if request.method == "POST":
        validate_csrf()

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        price = request.form.get("price", "").strip()
        expires_on = request.form.get("expires_on", "").strip()

        def render_error(message):
            flash(message, "error")

            return render_template(
                "sell.html",
                categories=CATEGORIES,
                csrf_token=get_csrf_token(),
                form=request.form,
            ), 400

        if not title or not description or not category or not price:
            return render_error(
                "Fill in all required fields"
            )

        if category not in CATEGORIES:
            return render_error(
                "Please choose a valid category"
            )

        try:
            price_value = float(price)

            if price_value <= 0:
                raise ValueError

        except ValueError:
            return render_error(
                "Please enter a valid price"
            )

        expires_at = None

        if expires_on:
            try:
                expires_at = datetime.strptime(
                    expires_on,
                    "%Y-%m-%d"
                ).replace(
                    tzinfo=timezone.utc,
                    hour=23,
                    minute=59,
                    second=59
                )

                if expires_at <= datetime.now(timezone.utc):
                    return render_error(
                        "Expiry date must be a future time"
                    )

            except ValueError:
                return render_error(
                    "Invalid expiry date"
                )

        try:
            image_url = _save_upload_image(
                request.files.get("image")
            )

        except ValueError as error:
            return render_error(str(error))

        db = connect()

        create_listing(
            db,
            user_id,
            title,
            description,
            category,
            price,
            image_url=image_url,
            expires_at=expires_at,
        )

        flash(
            "Listing created successfully.",
            "success"
        )

        return redirect(
            url_for("my_listings")
        )

    return render_template(
        "sell.html",
        categories=CATEGORIES,
        csrf_token=get_csrf_token(),
        form={},
    )


# ============================================
# MY LISTINGS - NEW FEATURE
# ============================================

@app.route("/my-listings")
def my_listings():
    user_id = require_login()

    db = connect()

    listings = seller_listings(
        db,
        user_id
    )

    return render_template(
        "my_listings.html",
        listings=listings,
        csrf_token=get_csrf_token()
    )


# --------------------------------
# Listing ownership verification
# --------------------------------

def owned_listing_or_404(db, listing_id, user_id):
    listing_id = valid_object_id(listing_id)

    listing = get_listing(
        db,
        listing_id
    )

    if listing is None:
        abort(
            404,
            description="Listing not found."
        )

    if str(listing.get("seller_id")) != user_id:
        abort(
            404,
            description="Listing not found."
        )

    return listing


# --------------------------------
# Edit Listing
# --------------------------------

@app.route(
    "/my-listings/<listing_id>/edit",
    methods=["GET", "POST"]
)
def edit_listing(listing_id):
    user_id = require_login()
    listing_id = valid_object_id(listing_id)

    db = connect()

    listing = owned_listing_or_404(
        db,
        listing_id,
        user_id
    )

    if listing.get("status") != "available":
        abort(
            409,
            description=(
                "Only available listings can be edited."
            )
        )

    if request.method == "POST":
        validate_csrf()

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        price = request.form.get("price", "").strip()

        error = None
        price_cents = None

        if (
            not title
            or not description
            or category not in CATEGORIES
        ):
            error = (
                "Please complete all fields "
                "and select a valid category."
            )

        elif len(title) > 150:
            error = (
                "Title must be 150 characters or fewer."
            )

        else:
            try:
                amount = Decimal(price)

                if (
                    not amount.is_finite()
                    or amount <= 0
                    or amount.as_tuple().exponent < -2
                ):
                    error = (
                        "Enter a positive price with "
                        "at most two decimal places."
                    )
                else:
                    price_cents = int(amount * 100)

            except (InvalidOperation, ValueError):
                error = "Enter a valid price."

        if error:
            return render_template(
                "edit_listing.html",
                listing=listing,
                categories=CATEGORIES,
                csrf_token=get_csrf_token(),
                form=request.form,
                error=error
            ), 400

        # Update only editable fields.
        # Existing image and expiration date
        # are preserved automatically.

        result = db.listings.update_one(
            {
                "_id": ObjectId(listing_id),
                "seller_id": ObjectId(user_id),
                "status": "available"
            },
            {
                "$set": {
                    "title": title,
                    "description": description,
                    "category": category,
                    "price_cents": price_cents,
                    "updated_at": datetime.now(timezone.utc)
                }
            }
        )

        if result.matched_count == 0:
            abort(
                409,
                description=(
                    "This listing can no longer be edited."
                )
            )

        flash(
            "Listing updated successfully.",
            "success"
        )

        return redirect(
            url_for("my_listings")
        )

    return render_template(
        "edit_listing.html",
        listing=listing,
        categories=CATEGORIES,
        csrf_token=get_csrf_token(),
        form=None,
        error=None
    )


# --------------------------------
# Delete Listing
# --------------------------------

@app.route(
    "/my-listings/<listing_id>/delete",
    methods=["POST"]
)
def remove_listing(listing_id):
    user_id = require_login()
    listing_id = valid_object_id(listing_id)

    validate_csrf()

    db = connect()

    owned_listing_or_404(
        db,
        listing_id,
        user_id
    )

    # Delete only if the user owns the item
    # and the item is still available.

    result = db.listings.delete_one(
        {
            "_id": ObjectId(listing_id),
            "seller_id": ObjectId(user_id),
            "status": "available"
        }
    )

    if result.deleted_count == 0:
        abort(
            409,
            description=(
                "Only available listings can be deleted."
            )
        )

    flash(
        "Listing deleted successfully.",
        "success"
    )

    return redirect(
        url_for("my_listings")
    )


# --------------------------------
# Login
# --------------------------------

def render_auth_page(template, status=200):
    return render_template(
        template,
        form=request.form,
        next_url=request.values.get("next", ""),
        csrf_token=get_csrf_token()
    ), status


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user_id():
        return redirect(url_for("home"))

    if request.method == "POST":
        validate_csrf()

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash(
                "Please enter both email and password",
                "error"
            )

            return render_auth_page("login.html", 400)

        db = connect()

        user = authenticate_user(
            db,
            email,
            password
        )

        if user is None:
            flash(
                "Invalid email or password",
                "error"
            )

            return render_auth_page("login.html", 401)

        log_in_user(user["_id"], user["name"], request.form.get("remember") == "1")

        return redirect(
            safe_next_url(request.form.get("next"))
        )

    return render_auth_page("login.html")


# --------------------------------
# Signup
# --------------------------------

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user_id():
        return redirect(url_for("home"))

    if request.method == "POST":
        validate_csrf()

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        terms = request.form.get("terms", "")

        if (
            not name
            or not email
            or not password
            or not confirm
        ):
            flash(
                "Please fill in all fields",
                "error"
            )

            return render_auth_page("signup.html", 400)

        db = connect()

        try:
            user_id = create_user(
                db,
                name,
                email,
                password,
                confirm,
                terms
            )

        except ValueError as error:
            flash(
                str(error),
                "error"
            )

            return render_auth_page("signup.html", 400)

        log_in_user(user_id, name)

        return redirect(
            url_for("home")
        )

    return render_auth_page("signup.html")


def send_reset_email(to_address, reset_url):
    host = os.environ.get("SMTP_HOST")

    if not host:
        app.logger.warning("Password reset link for %s: %s", to_address, reset_url)
        return

    message = EmailMessage()
    message["Subject"] = "Reset your Dorm Market password"
    message["From"] = os.environ.get("SMTP_USERNAME", "")
    message["To"] = to_address
    message.set_content(f"Reset your Dorm Market password here (the link expires in 30 minutes):\n\n{reset_url}")

    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=10) as smtp:
        smtp.starttls()

        if os.environ.get("SMTP_USERNAME"):
            smtp.login(os.environ["SMTP_USERNAME"], os.environ.get("SMTP_PASSWORD", ""))

        smtp.send_message(message)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        validate_csrf()

        email = request.form.get("email", "").strip().lower()

        if not email:
            flash("Please enter your email", "error")
            return render_auth_page("forgot_password.html", 400)

        token = create_password_reset(connect(), email)

        if token:
            try:
                send_reset_email(email, url_for("reset_password", token=token, _external=True))
            except (smtplib.SMTPException, OSError) as error:
                app.logger.error("Reset email failed: %s", error)
                flash("We couldn't send the email right now. Try again later.", "error")
                return render_auth_page("forgot_password.html", 503)

        flash("If that email has an account, a reset link is on its way.", "success")
        return redirect(url_for("login"))

    return render_auth_page("forgot_password.html")


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    db = connect()

    if find_password_reset(db, token) is None:
        flash("This reset link is invalid or has expired.", "error")
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        validate_csrf()

        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        try:
            use_password_reset(db, token, password, confirm)
        except ValueError as error:
            flash(str(error), "error")
            return render_auth_page("reset_password.html", 400)

        session.clear()
        flash("Password updated. Please log in.", "success")
        return redirect(url_for("login"))

    return render_auth_page("reset_password.html")


# --------------------------------
# Logout
# --------------------------------

@app.route("/logout", methods=["POST"])
def logout():
    validate_csrf()
    session.clear()

    return redirect(
        url_for("home")
    )


# --------------------------------
# Run application
# --------------------------------

if __name__ == "__main__":
    port = int(
        os.environ.get("PORT", 5001)
    )

    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "1") == "1"
    )
