"""Shared Upstash Redis client.

Used only for what Redis is actually good at here (per the build spec):
session tokens, rate limiting, short-lived caches. Everything relational
(contacts/companies/deals/etc.) lives in Postgres - see db.py.

Redis keys:
  session:{token}      string  json(session) - see auth.py, TTL = SESSION_TTL_SECONDS,
                                 refreshed on every authenticated request
  ratelimit:{bucket}   string  int counter, short TTL
"""
import os

from upstash_redis import Redis

_client = None


def get_redis():
    global _client
    if _client is None:
        # Support both naming conventions: UPSTASH_REDIS_REST_* if Upstash was
        # connected directly, or Vercel's legacy KV_REST_API_* names if it was
        # connected via Vercel's Marketplace integration.
        url = os.environ.get("UPSTASH_REDIS_REST_URL") or os.environ["KV_REST_API_URL"]
        token = os.environ.get("UPSTASH_REDIS_REST_TOKEN") or os.environ["KV_REST_API_TOKEN"]
        _client = Redis(url=url, token=token)
    return _client
