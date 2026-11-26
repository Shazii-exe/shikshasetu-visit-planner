"""SQLite storage for the demo: approvals, visits, follow-up checks and settings.

The children and schools themselves live in data.py and never change.
What changes (who was approved, who was visited, new attendance) lives here.
"""

import contextvars
import json
import os
import sqlite3
from datetime import date, timedelta

import scoring

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Storage: with DATABASE_URL (a Postgres address, e.g. from Neon) the demo is saved in a real
# hosted database, so it survives Vercel starting fresh copies of the app. Without it, the demo
# uses a local SQLite file (fine on a laptop; on Vercel it would only live in temporary /tmp).
DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
IS_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
_DEFAULT_DIR = "/tmp" if os.environ.get("VERCEL") else os.path.join(BASE_DIR, "instance")
DB_PATH = os.environ.get("SHIKSHASETU_DB", os.path.join(_DEFAULT_DIR, "shikshasetu.db"))

# Every visitor gets their own private demo (their own approvals, visits and settings),
# so two people trying the site at once never see each other's clicks.
_demo = contextvars.ContextVar("demo_id", default="local")


def use_demo(demo_id):
    _demo.set(demo_id)


_AUTO = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS settings (
        demo_id TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
        PRIMARY KEY (demo_id, key))""",
    """CREATE TABLE IF NOT EXISTS approvals (
        demo_id TEXT NOT NULL, student_id TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('approved', 'rejected')),
        decided_on TEXT NOT NULL,
        PRIMARY KEY (demo_id, student_id))""",
    f"""CREATE TABLE IF NOT EXISTS visits (
        id {_AUTO}, demo_id TEXT NOT NULL, student_id TEXT NOT NULL, school INTEGER NOT NULL,
        visit_date TEXT NOT NULL, found_home INTEGER NOT NULL, reason TEXT NOT NULL,
        action_taken TEXT NOT NULL, follow_up INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '')""",
    f"""CREATE TABLE IF NOT EXISTS checks (
        id {_AUTO}, demo_id TEXT NOT NULL, student_id TEXT NOT NULL, check_date TEXT NOT NULL,
        before_attendance INTEGER NOT NULL, after_attendance INTEGER NOT NULL)""",
]

DEFAULT_SETTINGS = {
    "weights": scoring.BASELINE_WEIGHTS,
    "distance_cap": scoring.DEFAULT_DISTANCE_CAP,
    "cutoffs": scoring.DEFAULT_CUTOFFS,
    "day_offset": 0,  # moved forward by "Simulate 4 weeks later"
}

_ready = False


class _Conn:
    """One tiny wrapper so the rest of the file writes the same SQL for SQLite and Postgres."""

    def __init__(self, raw):
        self.raw = raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.raw.commit()
        else:
            self.raw.rollback()
        self.raw.close()

    def execute(self, sql, args=()):
        if IS_PG:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, args)


def connect():
    if IS_PG:
        import psycopg
        from psycopg.rows import dict_row
        # prepare_threshold=None keeps it working with Neon's pooled connections.
        return _Conn(psycopg.connect(DATABASE_URL, row_factory=dict_row, prepare_threshold=None))
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    raw = sqlite3.connect(DB_PATH)
    raw.row_factory = sqlite3.Row
    return _Conn(raw)


def _create_tables():
    with connect() as conn:
        if not IS_PG:
            # An older demo file (before per-visitor demos) has no demo_id column: start it fresh.
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(settings)").fetchall()]
            if cols and "demo_id" not in cols:
                for table in ("settings", "approvals", "visits", "checks"):
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
        for statement in SCHEMA:
            conn.execute(statement)


def ensure():
    """Create the tables the first time the app runs in this process."""
    global _ready
    if not _ready:
        _create_tables()
        _ready = True


def reset():
    """Wipe this visitor's demo and start fresh (no visits, baseline settings)."""
    ensure()
    with connect() as conn:
        for table in ("settings", "approvals", "visits", "checks"):
            conn.execute(f"DELETE FROM {table} WHERE demo_id = ?", (_demo.get(),))


# Settings -------------------------------------------------------------------

def get_settings():
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings WHERE demo_id = ?", (_demo.get(),)).fetchall()
    out = dict(DEFAULT_SETTINGS)
    out.update({r["key"]: json.loads(r["value"]) for r in rows})
    return out


def set_setting(key, value):
    with connect() as conn:
        conn.execute("INSERT INTO settings (demo_id, key, value) VALUES (?, ?, ?) "
                     "ON CONFLICT (demo_id, key) DO UPDATE SET value = excluded.value",
                     (_demo.get(), key, json.dumps(value)))


def today():
    """The demo's 'today': the real date plus any simulated weeks."""
    return date.today() + timedelta(days=int(get_settings()["day_offset"]))


# Approvals ------------------------------------------------------------------

def get_approvals():
    with connect() as conn:
        rows = conn.execute("SELECT student_id, status, decided_on FROM approvals WHERE demo_id = ?",
                            (_demo.get(),)).fetchall()
    return {r["student_id"]: dict(r) for r in rows}


def set_approval(student_id, status, on):
    with connect() as conn:
        if status is None:
            conn.execute("DELETE FROM approvals WHERE demo_id = ? AND student_id = ?", (_demo.get(), student_id))
        else:
            conn.execute("INSERT INTO approvals (demo_id, student_id, status, decided_on) VALUES (?, ?, ?, ?) "
                         "ON CONFLICT (demo_id, student_id) DO UPDATE SET status = excluded.status, "
                         "decided_on = excluded.decided_on",
                         (_demo.get(), student_id, status, on.isoformat()))


# Visits ---------------------------------------------------------------------

def add_visit(student_id, school, visit_date, found_home, reason, action_taken, follow_up, note):
    """Save a visit. The approval is used up, so the next visit needs a new one."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO visits (demo_id, student_id, school, visit_date, found_home, reason, action_taken, "
            "follow_up, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_demo.get(), student_id, school, visit_date.isoformat(), int(found_home), reason, action_taken, int(follow_up), note))
        conn.execute("DELETE FROM approvals WHERE demo_id = ? AND student_id = ?", (_demo.get(), student_id))


def get_visits(school=None, reason=None):
    sql = "SELECT * FROM visits WHERE demo_id = ?"
    args = [_demo.get()]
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
        conn.execute("INSERT INTO checks (demo_id, student_id, check_date, before_attendance, after_attendance) "
                     "VALUES (?, ?, ?, ?, ?)", (_demo.get(), student_id, check_date.isoformat(), int(before), int(after)))


def get_checks():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM checks WHERE demo_id = ? ORDER BY check_date DESC, id DESC",
                                                (_demo.get(),)).fetchall()]
