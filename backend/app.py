import os
import sys
from datetime import datetime
from pathlib import Path

from bson import ObjectId
from flask import Flask, jsonify, request

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from database import CATEGORIES, browse_listings, connect

app = Flask(__name__)


def serialize_listing(listing):
    serialized = {}
    for key, value in listing.items():
        if isinstance(value, ObjectId):
            value = str(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        serialized[key] = value
    return serialized


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.get("/api/listings")
def listings():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip() or None
    if category is not None and category not in CATEGORIES:
        return jsonify(error="Invalid category"), 404

    records = browse_listings(connect(), q=query, category=category)
    return jsonify(listings=[serialize_listing(record) for record in records])


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", 8000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
