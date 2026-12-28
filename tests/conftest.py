import pytest

from quoteshop.schema import Features, Material, PartSpec
from quoteshop.settings_store import default_settings


@pytest.fixture(autouse=True)
def no_real_gemini(monkeypatch):
    """A key in the developer's .env must never lead to real calls from tests."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


@pytest.fixture
def settings():
    s = default_settings()
    s.materials["delrin"] = Material(label="Delrin (acetal)", density_lb_in3=0.051, price_per_lb=6.0, mrr_in3_min=3.0)
    return s


@pytest.fixture
def make_spec():
    """Build a PartSpec with sensible inch-based defaults; override any field."""

    def _make(**overrides) -> PartSpec:
        fields = dict(
            part_name="Bracket",
            part_number="BR-100",
            revision="A",
            units="in",
            material="AL 6061-T6",
            material_key="al_6061",
            stock_x=4.0,
            stock_y=2.0,
            stock_z=1.0,
            quantity=None,
            tolerances=[],
            tightest_tolerance=0.005,
            features=Features(holes=4, threaded_holes=2, pockets=1, chamfers_fillets=4, other=["engraving"]),
            surface_finish="125 Ra",
            finish_treatment="Anodize Clear",
        )
        fields.update(overrides)
        return PartSpec(**fields)

    return _make
