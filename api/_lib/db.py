"""Shared Postgres (Neon) connection.

One module-level connection, reused across warm invocations of the same
serverless function container the way api/_lib/redis_client.py's module-level
Redis client is in the Cold Email Sequencer. Reconnects automatically if the
connection has gone stale (idle serverless containers can have their DB
connection dropped underneath them). Use the pooled Neon connection string
- see .env.example - so many short-lived function invocations don't exhaust
Postgres's own connection limit.
"""
import os

import psycopg2
import psycopg2.extras

_conn = None


def _database_url():
    # DATABASE_URL if Neon was connected directly; POSTGRES_URL/POSTGRES_PRISMA_URL
    # if connected through Vercel's own Neon/Postgres Marketplace integration,
    # which doesn't always use the DATABASE_URL name - same reasoning as
    # redis_client.py falling back to Vercel's legacy KV_REST_API_* names.
    for name in ("DATABASE_URL", "POSTGRES_URL", "POSTGRES_PRISMA_URL"):
        value = os.environ.get(name)
        if value:
            return value
    raise RuntimeError(
        "No Postgres connection string found. Set DATABASE_URL (or POSTGRES_URL / "
        "POSTGRES_PRISMA_URL if connected via Vercel's Marketplace integration)."
    )


def get_conn():
    global _conn
    if _conn is not None:
        try:
            with _conn.cursor() as cur:
                cur.execute("select 1")
            return _conn
        except Exception:
            try:
                _conn.close()
            except Exception:
                pass
            _conn = None
    _conn = psycopg2.connect(_database_url())
    _conn.autocommit = True
    return _conn


def query(sql, params=None, fetch="all"):
    """fetch: "all" | "one" | "none" -> list[dict] | dict|None | None"""
    conn = get_conn()
    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params or ())
        if fetch == "none":
            return None
        if fetch == "one":
            row = cur.fetchone()
            return dict(row) if row else None
        return [dict(row) for row in cur.fetchall()]
