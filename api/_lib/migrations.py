"""Lightweight migration runner.

Tracks which migrations/*.sql files have already run (via a
schema_migrations table each migration file also self-registers into, so
this stays correct even for migrations applied by hand in Neon's SQL
Editor) and applies whichever ones haven't. Exists so that adding a new
migrations/NNN_*.sql file to the repo and deploying is enough - an admin
clicks "Run pending migrations" in Settings > Admin instead of copy-pasting
SQL into a database console by hand.

vercel.json includes migrations/** in the function bundle (includeFiles)
so these files are readable at runtime, not just at build/dev time.
"""
from pathlib import Path

from .db import get_conn

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def _ensure_tracking_table(conn):
    with conn.cursor() as cur:
        cur.execute(
            """create table if not exists schema_migrations (
                 filename text primary key,
                 applied_at timestamptz not null default now()
               )"""
        )


def _list_files():
    return sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))


def _applied_filenames(conn):
    _ensure_tracking_table(conn)
    with conn.cursor() as cur:
        cur.execute("select filename from schema_migrations")
        return {row[0] for row in cur.fetchall()}


def status():
    conn = get_conn()
    applied = _applied_filenames(conn)
    return [{"filename": f, "applied": f in applied} for f in _list_files()]


def run_pending():
    """Applies migrations in filename order, stopping at the first failure
    so later ones never run out of order against a half-migrated schema."""
    conn = get_conn()
    applied = _applied_filenames(conn)
    results = []
    for filename in _list_files():
        if filename in applied:
            continue
        sql = (MIGRATIONS_DIR / filename).read_text()
        try:
            with conn.cursor() as cur:
                cur.execute(sql)
                cur.execute(
                    "insert into schema_migrations (filename) values (%s) on conflict do nothing",
                    (filename,),
                )
            results.append({"filename": filename, "status": "applied"})
        except Exception as e:
            results.append({"filename": filename, "status": "error", "error": str(e)})
            break
    return results
