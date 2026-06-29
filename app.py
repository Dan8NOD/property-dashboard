"""
Property Dashboard — Flask app for leasing pipeline management.
Deploys to Render with PostgreSQL, runs locally with SQLite.
"""

import os
from flask import Flask, render_template, request, jsonify, redirect, url_for
from db import init_db, all_properties, get_property, upsert_property, add_weekly_update, update_property_status, property_stats

app = Flask(__name__)


@app.before_request
def ensure_db():
    """Init DB on first request."""
    if not hasattr(app, "_db_initialized"):
        init_db()
        app._db_initialized = True


@app.route("/")
def dashboard():
    return render_template("dashboard.html")


# --- API Routes ---

@app.route("/api/properties")
def api_properties():
    props = all_properties()
    stats = property_stats()
    return jsonify({"properties": props, "stats": stats})


@app.route("/api/property/<int:prop_id>")
def api_property_detail(prop_id):
    prop = get_property(prop_id)
    if not prop:
        return jsonify({"error": "Not found"}), 404
    return jsonify(prop)


@app.route("/api/property", methods=["POST"])
@app.route("/api/property/<int:prop_id>", methods=["PUT"])
def api_property_upsert(prop_id=None):
    data = request.get_json() or request.form.to_dict()

    # Clean numeric fields
    if data.get("price"):
        try:
            data["price"] = int(str(data["price"]).replace(",", ""))
        except (ValueError, TypeError):
            data.pop("price", None)

    if prop_id:
        data["id"] = prop_id
    pid = upsert_property(data)
    return jsonify({"id": pid, "success": True})


@app.route("/api/property/<int:prop_id>/status", methods=["PUT"])
def api_property_status(prop_id):
    data = request.get_json() or request.form.to_dict()
    status = data.get("status")
    if not status:
        return jsonify({"error": "status required"}), 400
    update_property_status(prop_id, status)
    return jsonify({"id": prop_id, "status": status, "success": True})


@app.route("/api/property/<int:prop_id>/update", methods=["POST"])
def api_weekly_update(prop_id):
    data = request.get_json() or request.form.to_dict()

    # Clean numeric fields
    for field in ["leads_week", "leads_total", "showings_week", "showings_total",
                  "showings_confirmed", "applications", "apps_in_progress", "price_current"]:
        if data.get(field):
            try:
                data[field] = int(str(data[field]).replace(",", ""))
            except (ValueError, TypeError):
                data.pop(field, None)

    update_id = add_weekly_update(prop_id, data)
    if update_id is None:
        return jsonify({"error": "No valid fields"}), 400
    return jsonify({"id": update_id, "property_id": prop_id, "success": True})


# --- Health check for Render ---

@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
