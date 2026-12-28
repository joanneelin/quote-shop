"""One signed-in user's view of the database.

Requests go to Supabase with the user's own login token, so the database's rules
(supabase/migrations) decide what they can see. This app holds no key that could
get around them, and never filters by shop itself.
"""

import re
from datetime import date

import httpx2

from quoteshop import config
from quoteshop.schema import Quote

NUMBER = re.compile(r"Q-\d{8}-\d{3,}")
HISTORY_LIMIT = 100


class DbError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


class DuplicateQuote(DbError):
    pass


class ShopDb:
    def __init__(self, token: str, transport: httpx2.BaseTransport | None = None):
        self._token = token
        self._transport = transport

    def _call(self, method: str, table: str, params: dict | None = None, body: dict | None = None) -> list[dict]:
        url, key = config.supabase()
        if not url or not key:
            raise DbError("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY aren't set in .env.", 500)
        headers = {"apikey": key, "Authorization": f"Bearer {self._token}"}
        try:
            with httpx2.Client(timeout=15, transport=self._transport) as client:
                res = client.request(method, f"{url}/rest/v1/{table}", params=params, json=body, headers=headers)
        except httpx2.HTTPError:
            raise DbError("Couldn't reach the database. Try again in a moment.") from None
        if res.status_code == 401:
            raise DbError("Your login has expired. Log in again.", 401)
        if res.status_code == 403:
            raise DbError("You don't have access to do that.", 403)
        if res.status_code == 409:
            raise DuplicateQuote("That quote number is taken.", 409)
        if res.status_code >= 400:
            raise DbError("The database couldn't finish that. Try again in a moment.")
        return res.json() if res.content else []

    def settings(self) -> dict | None:
        rows = self._call("GET", "shops", {"select": "settings"})
        return rows[0]["settings"] if rows else None

    def save_settings(self, settings: dict) -> None:
        # The rules limit this to the user's own shop; PostgREST just wants some filter.
        self._call("PATCH", "shops", {"id": "not.is.null"}, {"settings": settings})

    def next_quote_number(self, today: date) -> str:
        prefix = f"Q-{today:%Y%m%d}-"
        rows = self._call("GET", "quotes", {"select": "number", "number": f"like.{prefix}*"})
        return f"{prefix}{max((int(r['number'][len(prefix):]) for r in rows), default=0) + 1:03d}"

    def add_quote(self, quote: Quote) -> None:
        self._call("POST", "quotes", body={"number": quote.quote_number, "data": quote.model_dump(mode="json")})

    def quotes(self) -> list[Quote]:
        rows = self._call("GET", "quotes", {"select": "data", "order": "created_at.desc,number.desc", "limit": str(HISTORY_LIMIT)})
        return [Quote.model_validate(r["data"]) for r in rows]

    def quote(self, number: str) -> Quote | None:
        if not NUMBER.fullmatch(number):
            return None
        rows = self._call("GET", "quotes", {"select": "data", "number": f"eq.{number}"})
        return Quote.model_validate(rows[0]["data"]) if rows else None
