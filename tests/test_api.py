import json
from datetime import date

import httpx2
import pytest
from fastapi.testclient import TestClient

from quoteshop import config
from quoteshop.api import MAX_UPLOAD, app, get_db
from quoteshop.quote_store import create_quote
from quoteshop.schema import Quote
from quoteshop.settings_store import default_settings, save_settings
from quoteshop.shop_db import DbError, DuplicateQuote, ShopDb

PDF = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
BLANK = {"materials": []}


class FakeDb:
    """Stands in for Supabase. The real rules are tested in web/tests and end to end."""

    def __init__(self):
        self.data, self.saved = {"shop_name": "Test Shop", "customized": ["shop_name"]}, {}

    def settings(self):
        return self.data

    def save_settings(self, settings):
        self.data = json.loads(json.dumps(settings))

    def next_quote_number(self, today):
        return f"Q-{today:%Y%m%d}-{len(self.saved) + 1:03d}"

    def add_quote(self, quote):
        if quote.quote_number in self.saved:
            raise DuplicateQuote("taken", 409)
        self.saved[quote.quote_number] = quote.model_dump_json()

    def quotes(self):
        return [Quote.model_validate_json(q) for q in reversed(self.saved.values())]

    def quote(self, number):
        return Quote.model_validate_json(self.saved[number]) if number in self.saved else None


@pytest.fixture
def db():
    return FakeDb()


@pytest.fixture
def api(monkeypatch, tmp_path, db):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(config, "QUOTES_DIR", tmp_path / "quotes")
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def spec(api):
    r = api.post("/api/extract", files={"file": ("b.pdf", PDF)})
    assert r.status_code == 200 and r.json()["mock"]
    return r.json()["spec"]


def test_extract_then_price_matches_the_streamlit_app(api, spec):
    price = api.post("/api/price", json={"spec": spec}).json()["price"]
    row = next(r for r in price["rows"] if r["quantity"] == 25)
    assert (row["unit"], row["total"]) == (64.79, 1619.75)
    assert price["steps"][0][0] == "Part size"


def test_missing_specs_are_named(api, spec):
    r = api.post("/api/price", json={"spec": {**spec, "stock_y": None, "material_key": None}}).json()
    assert r["price"] is None and set(r["missing"]) == {"Material", "Width"}


def test_bad_uploads(api):
    assert "Unsupported" in api.post("/api/extract", files={"file": ("a.step", b"x")}).json()["detail"]
    big = api.post("/api/extract", files={"file": ("a.pdf", b"0" * (MAX_UPLOAD + 1))})
    assert big.status_code == 413


def test_settings_round_trip(api, spec, db):
    first = api.get("/api/settings").json()
    assert first["values"]["hourly_rate"] is None and first["examples"]["hourly_rate"] == 95
    assert "Hourly rate" in first["using_examples"]
    row = {"label": "Brass", "price_per_lb": 6, "density_lb_in3": 0.3, "mrr_in3_min": 2.5, "key": ""}
    out = api.put("/api/settings", json={**BLANK, "hourly_rate": 190, "shop_name": "  ", "materials": [row]}).json()
    assert out["values"]["hourly_rate"] == 190 and out["values"]["shop_name"] is None
    assert out["material_options"] == [{"key": "brass", "label": "Brass"}]
    saved = db.data
    assert saved["customized"] == ["hourly_rate", "materials"]
    assert saved["quantity_breaks"] == [1, 10, 25, 100]  # file-only settings survive
    assert api.put("/api/settings", json=BLANK).json()["values"]["hourly_rate"] is None


def test_bad_settings_rejected(api):
    assert api.put("/api/settings", json={**BLANK, "hourly_rate": -1}).status_code == 422
    r = api.put("/api/settings", json={**BLANK, "materials": [{"label": "Brass"}]})
    assert r.status_code == 422 and "Brass" in r.json()["detail"]


def test_quote_and_pdf(api, spec):
    r = api.post("/api/quotes", json={"spec": spec, "customer_name": "Dana Rivera"})
    assert r.status_code == 201 and "Hi Dana," in r.json()["email"]
    pdf = api.get(f"/api/quotes/{r.json()['number']}/pdf")
    assert pdf.content.startswith(b"%PDF")
    assert api.post("/api/quotes", json={"spec": {**spec, "stock_x": None}}).status_code == 422


@pytest.mark.parametrize("number", ["Q-20260101-001", "..%2Fsettings", "settings", "Q-..%2F..%2Fsettings"])
def test_unknown_quote_is_404(api, number):
    assert api.get(f"/api/quotes/{number}/pdf").status_code == 404


def test_import_and_template(api):
    csv = api.get("/api/materials/template").content
    r = api.post("/api/materials/import", files={"file": ("m.csv", csv)}).json()
    assert len(r["materials"]) == 2 and not r["problems"]


def test_history(api, spec):
    assert api.get("/api/quotes").json() == []
    api.post("/api/quotes", json={"spec": spec, "customer_name": "Dana Rivera"})
    (row,) = api.get("/api/quotes").json()
    assert (row["customer"], row["part"], row["quantity"], row["total"]) == ("Dana Rivera", "MOUNTING BRACKET", 25, 1619.75)


def test_number_taken_by_a_coworker_is_retried(api, spec, db):
    api.post("/api/quotes", json={"spec": spec})
    real, stale = db.next_quote_number, iter([True])
    db.next_quote_number = lambda today: f"Q-{today:%Y%m%d}-001" if next(stale, False) else real(today)
    assert api.post("/api/quotes", json={"spec": spec}).json()["number"].endswith("-002")


def test_no_shop_yet(api, db):
    db.data = None
    assert api.get("/api/settings").status_code == 403


def test_every_shop_route_needs_a_login():
    client = TestClient(app)
    public = {"/api/sample", "/api/materials/template"}
    checked = 0
    for route in app.routes:
        if not route.path.startswith("/api/") or route.path in public:
            continue
        for method in route.methods:
            r = client.request(method, route.path.replace("{number}", "Q-20260101-001"))
            assert r.status_code == 401, (method, route.path)
            checked += 1
    assert checked == 10


def test_bringing_in_local_data(api, spec, db, monkeypatch):
    assert api.get("/api/local-data").json() == {"materials": 0, "quotes": 0}
    assert api.post("/api/local-data").status_code == 404
    monkeypatch.setenv("QUOTESHOP_IMPORT_LOCAL", "1")
    from quoteshop.pricing import price_part
    from quoteshop.schema import PartSpec
    settings = default_settings().model_copy(update={"hourly_rate": 120, "customized": ["hourly_rate", "materials"]})
    save_settings(settings)
    part = PartSpec.model_validate(spec)
    create_quote(part, settings, price_part(part, settings).breakdown)
    assert api.get("/api/local-data").json() == {"materials": 3, "quotes": 1}
    for _ in range(2):  # doing it twice adds nothing
        assert api.post("/api/local-data").status_code == 200
    assert len(db.saved) == 1
    assert (db.data["shop_name"], db.data["hourly_rate"]) == ("Test Shop", 120)
    assert db.data["customized"] == ["shop_name", "hourly_rate", "materials"]


def shop_db(monkeypatch, *replies):
    monkeypatch.setenv("SUPABASE_URL", "https://x.test")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "public")
    seen, queue = [], list(replies)

    def handler(request):
        seen.append(request)
        return httpx2.Response(queue[0][0], json=queue.pop(0)[1])

    return ShopDb("user-token", httpx2.MockTransport(handler)), seen


def test_requests_carry_the_users_own_token(monkeypatch):
    db, seen = shop_db(monkeypatch, (200, [{"settings": {"a": 1}}]))
    assert db.settings() == {"a": 1}
    assert seen[0].headers["authorization"] == "Bearer user-token"
    assert seen[0].headers["apikey"] == "public"


def test_quote_numbers_count_past_999(monkeypatch):
    db, _ = shop_db(monkeypatch, (200, [{"number": "Q-20260101-999"}, {"number": "Q-20260101-1000"}]))
    assert db.next_quote_number(date(2026, 1, 1)) == "Q-20260101-1001"


@pytest.mark.parametrize("status, expected", [(401, 401), (403, 403), (409, 409), (500, 502)])
def test_database_errors(monkeypatch, status, expected):
    db, _ = shop_db(monkeypatch, (status, {"message": "internal detail"}))
    with pytest.raises(DbError) as e:
        db.settings()
    assert e.value.status == expected and "internal" not in str(e.value)
