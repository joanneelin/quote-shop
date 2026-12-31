"""Daily caps on reading drawings, because each one costs money and anyone can use the app.

Counts live in a small file that only covers today. That is exact on one server. Vercel runs
short-lived copies that each keep their own count, so there the caps are only approximate:
fine for a free AI key, but move the counts to a shared database before using a paid one.
"""

import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from quoteshop import config


class LimitReached(Exception):
    pass


def visitor(forwarded_for: str | None) -> str:
    """The address to count by. Only the last entries of X-Forwarded-For come from the host's
    proxies; anything before them is whatever the visitor claimed. The web app passes the header
    on unchanged, so until the host's proxies are configured it is ignored and everyone shares
    one count, which is the safe way to be wrong."""
    trusted = config.trusted_proxies()
    hops = [h.strip() for h in (forwarded_for or "").split(",") if h.strip()]
    return hops[-trusted] if 0 < trusted <= len(hops) else "everyone"


def count_drawing(address: str) -> None:
    """Count one drawing, or raise LimitReached without counting it."""
    each, everyone = config.daily_limits()
    day = datetime.now(timezone.utc).date().isoformat()
    who = hashlib.sha256(f"{day} {address}".encode()).hexdigest()
    with closing(sqlite3.connect(config.USAGE_PATH, timeout=10, isolation_level=None)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS used (day TEXT, who TEXT, n INTEGER, PRIMARY KEY (day, who))")
        db.execute("BEGIN IMMEDIATE")  # one at a time, so simultaneous uploads can't slip past
        db.execute("DELETE FROM used WHERE day <> ?", (day,))
        mine = db.execute("SELECT COALESCE(SUM(n), 0) FROM used WHERE who = ?", (who,)).fetchone()[0]
        total = db.execute("SELECT COALESCE(SUM(n), 0) FROM used").fetchone()[0]
        if mine < each and total < everyone:
            db.execute("INSERT INTO used VALUES (?, ?, 1) ON CONFLICT DO UPDATE SET n = n + 1", (day, who))
        db.execute("COMMIT")
    if mine >= each:
        raise LimitReached(f"You've reached today's limit of {each} drawings. Try again tomorrow.")
    if total >= everyone:
        raise LimitReached("QuoteShop has read all the drawings it can today. Try again tomorrow.")
