import json

import pytest
from fastapi.testclient import TestClient

from quoteshop import config
from quoteshop.api import MAX_JSON, MAX_UPLOAD, app
from quoteshop.quote_store import create_quote
from quoteshop.settings_store import default_settings, save_settings

SAMPLE = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
PDF = SAMPLE + b"\n"  # any other upload: the sample itself has a saved reading
BLANK = {"materials": []}


QUOTE = {"number": "Q-20260101-001", "today": "2026-01-01"}
BRASS = {"label": "Brass", "price_per_lb": 6, "density_lb_in3": 0.3, "mrr_in3_min": 2.5, "key": ""}


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.delenv("QUOTESHOP_IMPORT_LOCAL", raising=False)
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(config, "QUOTES_DIR", tmp_path / "quotes")
    monkeypatch.setattr(config, "USAGE_PATH", tmp_path / "usage.db")
    return TestClient(app)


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


def test_settings_fill_in_the_examples(api):
    first = api.post("/api/settings", json=BLANK).json()
    assert first["values"]["hourly_rate"] is None and first["examples"]["hourly_rate"] == 95
    assert "Hourly rate" in first["using_examples"]
    out = api.post("/api/settings", json={**BLANK, "hourly_rate": 190, "shop_name": "  ", "materials": [BRASS]}).json()
    assert out["values"]["hourly_rate"] == 190 and out["values"]["shop_name"] is None
    assert out["material_options"] == [{"key": "brass", "label": "Brass"}]
    # What the browser saves comes back the same.
    assert api.post("/api/settings", json={**out["values"], "materials": out["materials"]}).json() == out


def test_bad_settings_rejected(api, spec):
    assert api.post("/api/settings", json={**BLANK, "hourly_rate": -1}).status_code == 422
    bad = {**BLANK, "materials": [{"label": "Brass"}]}
    for path, body in [("/api/settings", bad), ("/api/price", {"spec": spec, "settings": bad})]:
        r = api.post(path, json=body)
        assert r.status_code == 422 and "Brass" in r.json()["detail"]
    r = api.post("/api/extract", files={"file": ("b.pdf", PDF)}, data={"settings": "nope"})
    assert r.status_code == 422 and "Shop settings" in r.json()["detail"]


def test_each_request_uses_its_own_shop(api, spec):
    def total(settings):
        price = api.post("/api/price", json={"spec": spec, "settings": settings}).json()["price"]
        return next(r["total"] for r in price["rows"] if r["quantity"] == 25)

    before = total(BLANK)
    assert total({**BLANK, "hourly_rate": 190}) > before
    assert total(BLANK) == before


def test_drawings_are_read_with_the_shops_materials(api, monkeypatch):
    seen = {}
    real = __import__("quoteshop.api", fromlist=["extract"]).extract
    monkeypatch.setattr("quoteshop.api.extract", lambda *a, **k: seen.update(k) or real(*a, **k))
    settings = json.dumps({**BLANK, "materials": [BRASS]})
    assert api.post("/api/extract", files={"file": ("b.pdf", PDF)}, data={"settings": settings}).status_code == 200
    assert seen["material_keys"] == ["brass"]


def test_quote_and_pdf(api, spec, tmp_path):
    body = {**QUOTE, "spec": spec, "customer_name": "Dana Rivera", "settings": {**BLANK, "shop_name": "Acme"}}
    r = api.post("/api/quotes", json=body)
    saved = r.json()["saved"]
    assert r.status_code == 201 and "Hi Dana," in r.json()["email"]
    assert (saved["number"], saved["date"], saved["customer"]) == ("Q-20260101-001", "2026-01-01", "Dana Rivera")
    assert (saved["part"], saved["quantity"], saved["total"]) == ("MOUNTING BRACKET", 25, 1619.75)
    assert saved["quote"]["settings"]["shop_name"] == "Acme"
    assert api.post("/api/quotes/pdf", json=saved["quote"]).content.startswith(b"%PDF")
    assert list(tmp_path.iterdir()) == []  # the server keeps nothing


def test_bad_quotes_rejected(api, spec):
    assert api.post("/api/quotes", json={**QUOTE, "spec": {**spec, "stock_x": None}}).status_code == 422
    assert api.post("/api/quotes", json={**QUOTE, "number": "../x", "spec": spec}).status_code == 422
    assert api.post("/api/quotes/pdf", json={}).status_code == 422
    assert api.post("/api/settings", json={"shop_name": "x" * MAX_JSON}).status_code == 413


def test_import_and_template(api):
    csv = api.get("/api/materials/template").content
    r = api.post("/api/materials/import", files={"file": ("m.csv", csv)}).json()
    assert len(r["materials"]) == 2 and not r["problems"]


def test_start_is_blank_unless_on_the_owners_computer(api, spec, monkeypatch):
    from quoteshop.pricing import price_part
    from quoteshop.schema import PartSpec
    settings = default_settings().model_copy(update={"hourly_rate": 120, "customized": ["hourly_rate", "materials"]})
    save_settings(settings)
    part = PartSpec.model_validate(spec)
    create_quote(part, settings, price_part(part, settings).breakdown)

    blank = api.get("/api/start").json()
    assert blank["quotes"] == [] and not any(blank["settings"].values())

    monkeypatch.setenv("QUOTESHOP_IMPORT_LOCAL", "1")
    mine = api.get("/api/start").json()
    assert mine["settings"]["hourly_rate"] == 120 and mine["settings"]["shop_name"] is None
    assert len(mine["settings"]["materials"]) == 10 and len(mine["quotes"]) == 1
    assert api.post("/api/settings", json=mine["settings"]).status_code == 200


def test_new_shops_start_with_a_full_materials_list(api):
    out = api.post("/api/settings", json={}).json()
    assert len(out["example_materials"]) == len(out["material_options"]) == 10
    assert out["materials"] == [] and "Materials" in out["using_examples"]


def test_sample_uses_its_saved_reading_and_no_ai(api, monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "0")
    monkeypatch.setattr("quoteshop.api.extract", lambda *a, **k: pytest.fail("called the AI"))
    out = api.post("/api/extract", files={"file": ("sample_bracket.pdf", SAMPLE)}).json()
    assert out["sample"] and not out["mock"] and out["spec"]["part_number"] == "BR-1001"
    assert not config.USAGE_PATH.exists()


def test_advanced_settings_change_the_price(api, spec):
    out = api.post("/api/settings", json=BLANK).json()
    assert out["advanced"] is None
    mine = out["example_advanced"]
    assert api.post("/api/settings", json={**BLANK, "advanced": mine}).json()["advanced"] is None  # same as the examples
    mine["feature_minutes"]["holes"] = 0.25
    mine["quantity_breaks"] = [5, 50]
    saved = api.post("/api/settings", json={**BLANK, "advanced": mine}).json()["advanced"]
    assert saved == mine
    before = api.post("/api/price", json={"spec": spec}).json()["price"]
    after = api.post("/api/price", json={"spec": spec, "settings": {"advanced": saved}}).json()["price"]
    assert after["minutes"] < before["minutes"]
    assert {5, 50} <= {r["quantity"] for r in after["rows"]} and 100 not in {r["quantity"] for r in after["rows"]}


@pytest.mark.parametrize("change", [
    {"quantity_breaks": []},
    {"quantity_breaks": [0]},
    {"finish_adders_per_part": {" ": 5}},
    {"finish_adders_per_part": {"anodize": -1}},
    {"tolerance_multipliers": [{"max_tol_in": 0.001, "multiplier": 0}]},
    {"feature_minutes": {"holes": -1}},
])
def test_bad_advanced_settings_are_refused(api, change):
    good = api.post("/api/settings", json=BLANK).json()["example_advanced"]
    assert api.post("/api/settings", json={"advanced": {**good, **change}}).status_code == 422


def test_start_keeps_this_computers_advanced_settings(api, monkeypatch):
    monkeypatch.setenv("QUOTESHOP_IMPORT_LOCAL", "1")
    save_settings(default_settings().model_copy(update={"quantity_breaks": [2, 4]}))
    assert api.get("/api/start").json()["settings"]["advanced"]["quantity_breaks"] == [2, 4]
