import os
import sys
from pathlib import Path

from flask import Flask, render_template, request, abort
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")



sys.path.insert(0, str(ROOT_DIR))

from database import connect, browse_listings, CATEGORIES

app = Flask(__name__)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip() or None

    if category is not None and category not in CATEGORIES:
        abort(404)

    db = connect()
    listings = browse_listings(db, q=query, category=category)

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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port, debug=True)
