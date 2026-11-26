"""SQLite storage for the demo: approvals, visits, follow-up checks and settings.

The children and schools themselves live in data.py and never change.
What changes (who was approved, who was visited, new attendance) lives here.
"""

import json
import os
import sqlite3
from datetime import date, timedelta

import scoring

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# On Vercel the code folder is read-only, so the demo database lives in /tmp there.
# It is temporary: Vercel may start a fresh copy of the app, and then the demo starts clean.
_DEFAULT_DIR = "/tmp" if os.environ.get("VERCEL") else os.path.join(BASE_DIR, "instance")
DB_PATH = os.environ.get("SHIKSHASETU_DB", os.path.join(_DEFAULT_DIR, "shikshasetu.db"))

SCHEMA = """
DROP TABLE IF EXISTS settings;
DROP TABLE IF EXISTS approvals;
DROP TABLE IF EXISTS visits;
DROP TABLE IF EXISTS checks;

CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE approvals (
    student_id TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('approved', 'rejected')),
    decided_on TEXT NOT NULL
);

CREATE TABLE visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    school INTEGER NOT NULL,
    visit_date TEXT NOT NULL,
    found_home INTEGER NOT NULL,
    reason TEXT NOT NULL,
    action_taken TEXT NOT NULL,
    follow_up INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    check_date TEXT NOT NULL,
    before_attendance INTEGER NOT NULL,
    after_attendance INTEGER NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "weights": scoring.BASELINE_WEIGHTS,
    "distance_cap": scoring.DEFAULT_DISTANCE_CAP,
    "cutoffs": scoring.DEFAULT_CUTOFFS,
    "day_offset": 0,  # moved forward by "Simulate 4 weeks later"
}


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def reset():
    """Wipe everything and start the demo fresh (no visits, baseline settings)."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))


def ensure():
    """Create the database the first time the app runs."""
    if not os.path.exists(DB_PATH):
        reset()


# Settings -------------------------------------------------------------------

def get_settings():
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    out = dict(DEFAULT_SETTINGS)
    out.update({r["key"]: json.loads(r["value"]) for r in rows})
    return out


def set_setting(key, value):
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))


def today():
    """The demo's 'today': the real date plus any simulated weeks."""
    return date.today() + timedelta(days=int(get_settings()["day_offset"]))


# Approvals ------------------------------------------------------------------

def get_approvals():
    with connect() as conn:
        rows = conn.execute("SELECT student_id, status, decided_on FROM approvals").fetchall()
    return {r["student_id"]: dict(r) for r in rows}


def set_approval(student_id, status, on):
    with connect() as conn:
        if status is None:
            conn.execute("DELETE FROM approvals WHERE student_id = ?", (student_id,))
        else:
            conn.execute("INSERT OR REPLACE INTO approvals (student_id, status, decided_on) VALUES (?, ?, ?)",
                         (student_id, status, on.isoformat()))


# Visits ---------------------------------------------------------------------

def add_visit(student_id, school, visit_date, found_home, reason, action_taken, follow_up, note):
    """Save a visit. The approval is used up, so the next visit needs a new one."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO visits (student_id, school, visit_date, found_home, reason, action_taken, follow_up, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (student_id, school, visit_date.isoformat(), int(found_home), reason, action_taken, int(follow_up), note))
        conn.execute("DELETE FROM approvals WHERE student_id = ?", (student_id,))


def get_visits(school=None, reason=None):
    sql = "SELECT * FROM visits WHERE 1=1"
    args = []
    if school:
        sql += " AND school = ?"
        args.append(int(school))
    if reason:
        sql += " AND reason = ?"
        args.append(reason)
    sql += " ORDER BY visit_date DESC, id DESC"
    with connect() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


# Follow-up checks -----------------------------------------------------------

def add_check(student_id, check_date, before, after):
    with connect() as conn:
        conn.execute("INSERT INTO checks (student_id, check_date, before_attendance, after_attendance) "
                     "VALUES (?, ?, ?, ?)", (student_id, check_date.isoformat(), int(before), int(after)))


def get_checks():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM checks ORDER BY check_date DESC, id DESC").fetchall()]
