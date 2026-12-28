import json

import pytest
from fastapi.testclient import TestClient

from quoteshop import config
from quoteshop.api import MAX_UPLOAD, app

PDF = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()
BLANK = {"materials": [], "theme": "system"}


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(config, "QUOTES_DIR", tmp_path / "quotes")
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


def test_settings_round_trip(api, spec, tmp_path):
    first = api.get("/api/settings").json()
    assert first["values"]["hourly_rate"] is None and first["examples"]["hourly_rate"] == 95
    assert "Hourly rate" in first["using_examples"]
    row = {"label": "Brass", "price_per_lb": 6, "density_lb_in3": 0.3, "mrr_in3_min": 2.5, "key": ""}
    out = api.put("/api/settings", json={**BLANK, "hourly_rate": 190, "shop_name": "  ", "materials": [row]}).json()
    assert out["values"]["hourly_rate"] == 190 and out["values"]["shop_name"] is None
    assert out["material_options"] == [{"key": "brass", "label": "Brass"}]
    saved = json.loads((tmp_path / "settings.json").read_text())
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
