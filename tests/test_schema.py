import json

import pytest
from pydantic import ValidationError

from quoteshop.schema import PartSpec, ShopSettings
from quoteshop.settings_store import DEFAULT_SETTINGS, load_settings, save_settings


def test_defaults_validate():
    s = ShopSettings.model_validate(DEFAULT_SETTINGS)
    assert s.hourly_rate == 95.0
    assert "al_6061" in s.materials
    assert s.quantity_breaks == [1, 10, 25, 100]


def test_partspec_rejects_bad_units(make_spec):
    data = make_spec().model_dump()
    data["units"] = "ft"
    with pytest.raises(ValidationError):
        PartSpec.model_validate(data)


def test_partspec_nullable_fields_accept_none(make_spec):
    spec = make_spec(part_name=None, material=None, material_key=None, quantity=None)
    assert spec.part_name is None


def test_partspec_json_schema_has_all_fields():
    props = PartSpec.model_json_schema()["properties"]
    for name in ("units", "material_key", "stock_x", "tightest_tolerance", "features", "uncertain_fields"):
        assert name in props


def test_load_settings_creates_file_on_first_run(tmp_path):
    path = tmp_path / "settings.json"
    s = load_settings(path)
    assert path.exists()
    assert s == ShopSettings.model_validate(DEFAULT_SETTINGS)


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    s = load_settings(path).model_copy(update={"hourly_rate": 120.0, "shop_name": "Acme CNC"})
    save_settings(s, path)

    assert json.loads(path.read_text())["hourly_rate"] == 120.0
    assert load_settings(path) == s
    assert not path.with_suffix(".json.tmp").exists()


def test_api_schema_within_structured_output_limits():
    """Structured outputs reject schemas with more than 24 optional or 16 union
    (incl. nullable) parameters with a 400. Fail here first if PartSpec grows."""
    import anthropic

    optional = unions = 0
    schema = anthropic.transform_schema(PartSpec)
    for obj in [schema, *schema.get("$defs", {}).values()]:
        required = set(obj.get("required", []))
        for name, prop in obj["properties"].items():
            optional += name not in required
            unions += "anyOf" in prop or isinstance(prop.get("type"), list)
        assert obj["additionalProperties"] is False
    assert optional <= 24, optional
    assert unions <= 16, unions
