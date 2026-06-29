"""
Properties Database — PostgreSQL for Render, SQLite fallback for local dev.
Auto-detects based on DATABASE_URL env var.
"""

import os
import json
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    IS_POSTGRES = True
else:
    import sqlite3
    IS_POSTGRES = False

DB_PATH = os.path.join(os.path.dirname(__file__), "properties.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id              SERIAL PRIMARY KEY,
    address         TEXT NOT NULL,
    unit            TEXT,
    city            TEXT DEFAULT 'Chicago',
    state           TEXT DEFAULT 'IL',
    zip             TEXT,
    bed_bath        TEXT,
    price           INTEGER,
    status          TEXT DEFAULT 'EXECUTE',
    available       TEXT,
    mls             TEXT,
    w360_thread     TEXT,
    listing_agent   TEXT,
    showmojo_name   TEXT,
    notes           TEXT,
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS weekly_updates (
    id              SERIAL PRIMARY KEY,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    week_start      TEXT NOT NULL DEFAULT (to_char(NOW(), 'YYYY-MM-DD')),
    leads_week      INTEGER DEFAULT 0,
    leads_total     INTEGER DEFAULT 0,
    showings_week   INTEGER DEFAULT 0,
    showings_total  INTEGER DEFAULT 0,
    showings_confirmed INTEGER DEFAULT 0,
    applications    INTEGER DEFAULT 0,
    apps_in_progress INTEGER DEFAULT 0,
    price_current   INTEGER,
    status_at_time  TEXT,
    update_text     TEXT,
    report_url      TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS showings_log (
    id              SERIAL PRIMARY KEY,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    date_scheduled  TEXT,
    prospect_name   TEXT,
    prospect_phone  TEXT,
    prospect_email  TEXT,
    status          TEXT DEFAULT 'pending',
    feedback        TEXT,
    source          TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS applications_log (
    id              SERIAL PRIMARY KEY,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    applicant_name  TEXT,
    status          TEXT DEFAULT 'in_progress',
    co_signer       INTEGER DEFAULT 0,
    notes           TEXT,
    created_at      TIMESTAMP DEFAULT NOW()
);
"""

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS properties (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    address         TEXT NOT NULL,
    unit            TEXT,
    city            TEXT DEFAULT 'Chicago',
    state           TEXT DEFAULT 'IL',
    zip             TEXT,
    bed_bath        TEXT,
    price           INTEGER,
    status          TEXT DEFAULT 'EXECUTE',
    available       TEXT,
    mls             TEXT,
    w360_thread     TEXT,
    listing_agent   TEXT,
    showmojo_name   TEXT,
    notes           TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS weekly_updates (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    week_start      TEXT NOT NULL DEFAULT (date('now')),
    leads_week      INTEGER DEFAULT 0,
    leads_total     INTEGER DEFAULT 0,
    showings_week   INTEGER DEFAULT 0,
    showings_total  INTEGER DEFAULT 0,
    showings_confirmed INTEGER DEFAULT 0,
    applications    INTEGER DEFAULT 0,
    apps_in_progress INTEGER DEFAULT 0,
    price_current   INTEGER,
    status_at_time  TEXT,
    update_text     TEXT,
    report_url      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS showings_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    date_scheduled  TEXT,
    prospect_name   TEXT,
    prospect_phone  TEXT,
    prospect_email  TEXT,
    status          TEXT DEFAULT 'pending',
    feedback        TEXT,
    source          TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS applications_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id     INTEGER NOT NULL REFERENCES properties(id),
    applicant_name  TEXT,
    status          TEXT DEFAULT 'in_progress',
    co_signer       INTEGER DEFAULT 0,
    notes           TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);
"""


def get_db():
    if IS_POSTGRES:
        conn = psycopg2.connect(DATABASE_URL)
        conn.cursor_factory = RealDictCursor
        conn.autocommit = True
        return conn
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn


def init_db():
    schema = SCHEMA if IS_POSTGRES else SCHEMA_SQLITE
    # For SQLite, default(NOW()) doesn't work, use SQLite syntax
    if not IS_POSTGRES:
        schema = SCHEMA_SQLITE
    with get_db() as conn:
        if IS_POSTGRES:
            conn.executescript(schema)
        else:
            conn.executescript(schema)
    return f"Database initialized ({'PostgreSQL' if IS_POSTGRES else 'SQLite'})"


def _placeholder(n):
    """Return correct placeholder for current DB."""
    if IS_POSTGRES:
        return ", ".join(["%s"] * n)
    return ", ".join(["?"] * n)


def _fmt_ph(*args):
    """Return (placeholder_string, values) for IN-style clauses."""
    if IS_POSTGRES:
        return ", ".join(["%s"] * len(args)), list(args)
    return ", ".join(["?"] * len(args)), list(args)


def all_properties():
    query = """
        SELECT p.*,
            (SELECT MAX(week_start) FROM weekly_updates WHERE property_id = p.id) as last_update_week,
            (SELECT update_text FROM weekly_updates WHERE property_id = p.id ORDER BY week_start DESC LIMIT 1) as last_update_text,
            (SELECT leads_week FROM weekly_updates WHERE property_id = p.id ORDER BY week_start DESC LIMIT 1) as last_leads,
            (SELECT showings_week FROM weekly_updates WHERE property_id = p.id ORDER BY week_start DESC LIMIT 1) as last_showings,
            (SELECT applications FROM weekly_updates WHERE property_id = p.id ORDER BY week_start DESC LIMIT 1) as last_apps
        FROM properties p
        ORDER BY
            CASE p.status
                WHEN 'EXECUTE' THEN 1
                WHEN 'SHOW' THEN 2
                WHEN 'FOR APPROVAL' THEN 3
                WHEN 'CMA' THEN 4
                WHEN 'APPROVED APPLICANT' THEN 5
                WHEN 'RENTED' THEN 6
                WHEN 'WAIT' THEN 7
                ELSE 8
            END,
            p.updated_at DESC
    """
    with get_db() as conn:
        rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]


def get_property(prop_id):
    with get_db() as conn:
        ph = "%s" if IS_POSTGRES else "?"
        row = conn.execute(
            f"SELECT * FROM properties WHERE id = {ph}", (prop_id,)
        ).fetchone()
        if not row:
            return None
        prop = dict(row)
        prop["updates"] = [
            dict(r) for r in conn.execute(
                f"SELECT * FROM weekly_updates WHERE property_id = {ph} ORDER BY week_start DESC LIMIT 10",
                (prop_id,)
            ).fetchall()
        ]
        prop["showings"] = [
            dict(r) for r in conn.execute(
                f"SELECT * FROM showings_log WHERE property_id = {ph} ORDER BY date_scheduled DESC LIMIT 20",
                (prop_id,)
            ).fetchall()
        ]
        return prop


def upsert_property(data):
    fields = ["address", "unit", "city", "state", "zip", "bed_bath", "price",
              "status", "available", "mls", "w360_thread", "listing_agent",
              "showmojo_name", "notes"]
    ph = "%s" if IS_POSTGRES else "?"

    with get_db() as conn:
        # If ID is provided, update that record directly
        if data.get("id"):
            sets = ", ".join(f"{f} = {ph}" for f in fields if f in data)
            vals = [data[f] for f in fields if f in data]
            if sets:
                if IS_POSTGRES:
                    sets += ', updated_at = NOW()'
                else:
                    sets += ", updated_at = datetime('now')"
                conn.execute(
                    f"UPDATE properties SET {sets} WHERE id = {ph}",
                    vals + [data["id"]]
                )
            return data["id"]

        # Otherwise, find by address + unit
        existing = conn.execute(
            f"SELECT id FROM properties WHERE address = {ph} AND (unit = {ph} OR unit IS NULL)",
            (data.get("address", ""), data.get("unit", ""))
        ).fetchone()
        if existing:
            sets = ", ".join(f"{f} = {ph}" for f in fields if f in data)
            vals = [data[f] for f in fields if f in data]
            if sets:
                if IS_POSTGRES:
                    sets += ', updated_at = NOW()'
                else:
                    sets += ", updated_at = datetime('now')"
                conn.execute(
                    f"UPDATE properties SET {sets} WHERE id = {ph}",
                    vals + [existing["id"]]
                )
            prop_id = existing["id"]
        else:
            cols = [f for f in fields if f in data]
            vals = [data[f] for f in fields if f in data]
            placeholders = _placeholder(len(cols))
            if IS_POSTGRES:
                cur = conn.execute(
                    f"INSERT INTO properties ({', '.join(cols)}) VALUES ({placeholders}) RETURNING id",
                    vals
                )
                prop_id = cur.fetchone()["id"]
            else:
                cur = conn.execute(
                    f"INSERT INTO properties ({', '.join(cols)}) VALUES ({placeholders})",
                    vals
                )
                prop_id = cur.lastrowid
        return prop_id


def add_weekly_update(prop_id, data):
    fields = ["week_start", "leads_week", "leads_total", "showings_week",
              "showings_total", "showings_confirmed", "applications",
              "apps_in_progress", "price_current", "status_at_time", "update_text"]
    cols = [f for f in fields if f in data and data[f] is not None]
    if not cols:
        return None
    vals = [data[f] for f in cols]
    placeholders = _placeholder(len(cols))
    ph = "%s" if IS_POSTGRES else "?"

    with get_db() as conn:
        cur = conn.execute(
            f"INSERT INTO weekly_updates (property_id, {', '.join(cols)}) VALUES ({ph}, {placeholders})",
            [prop_id] + vals
        )
        if IS_POSTGRES:
            return cur.fetchone()["id"] if cur.description else None
        return cur.lastrowid


def update_property_status(prop_id, status):
    ph = "%s" if IS_POSTGRES else "?"
    with get_db() as conn:
        if IS_POSTGRES:
            conn.execute(
                f"UPDATE properties SET status = {ph}, updated_at = NOW() WHERE id = {ph}",
                (status, prop_id)
            )
        else:
            conn.execute(
                f"UPDATE properties SET status = {ph}, updated_at = datetime('now') WHERE id = {ph}",
                (status, prop_id)
            )


def property_stats():
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM properties").fetchone()["c"]
        active = conn.execute(
            "SELECT COUNT(*) as c FROM properties WHERE status IN ('EXECUTE','SHOW','FOR APPROVAL','CMA')"
        ).fetchone()["c"]
        rented = conn.execute(
            "SELECT COUNT(*) as c FROM properties WHERE status IN ('RENTED','APPROVED APPLICANT')"
        ).fetchone()["c"]

        if IS_POSTGRES:
            new_q = "SELECT COUNT(*) as c FROM properties WHERE created_at >= NOW() - INTERVAL '7 days'"
            leads_q = "SELECT COALESCE(SUM(leads_week), 0) as c FROM weekly_updates WHERE week_start >= to_char(NOW() - INTERVAL '7 days', 'YYYY-MM-DD')"
        else:
            new_q = "SELECT COUNT(*) as c FROM properties WHERE created_at >= datetime('now', '-7 days')"
            leads_q = "SELECT COALESCE(SUM(leads_week), 0) as c FROM weekly_updates WHERE week_start >= date('now', '-7 days')"

        new_this_week = conn.execute(new_q).fetchone()["c"]
        total_leads = conn.execute(leads_q).fetchone()["c"]

        return {
            "total": total,
            "active": active,
            "rented": rented,
            "new_this_week": new_this_week,
            "leads_this_week": total_leads
        }
