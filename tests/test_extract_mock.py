import base64
import json
import re
import sys
import zlib

import pytest

from quoteshop import config
from quoteshop.extract import (
    ExtractionError,
    extract,
    load_mock_spec,
    mime_for_filename,
    normalize_mime,
)
from quoteshop.pricing import price_part
from quoteshop.schema import PartSpec

SAMPLES = ("bracket", "spacer", "plate")


@pytest.fixture
def mock_mode(monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")


@pytest.fixture
def bracket_pdf():
    return (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()


def test_mock_extraction_returns_valid_partspec(mock_mode, bracket_pdf):
    spec = extract(bracket_pdf, "application/pdf")
    assert isinstance(spec, PartSpec)
    assert spec.part_number == "BR-1001"
    assert spec.material_key == "al_6061"
    assert spec.units == "in"
    assert (spec.stock_x, spec.stock_y, spec.stock_z) == (4.0, 2.0, 0.75)
    assert spec.quantity == 25


def test_mock_mode_when_no_api_key(monkeypatch, bracket_pdf):
    monkeypatch.delenv("QUOTESHOP_MOCK", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert config.is_mock()
    assert extract(bracket_pdf, "application/pdf") == load_mock_spec()


def test_mock_flag_wins_over_api_key(monkeypatch):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert config.is_mock()


@pytest.mark.parametrize("mime", ["image/png", "image/jpeg", "image/jpg", "IMAGE/PNG"])
def test_mock_accepts_images(mock_mode, mime):
    assert extract(b"\x89PNG fake", mime).part_number == "BR-1001"


@pytest.mark.parametrize("mime", ["text/plain", "application/zip", "image/gif"])
def test_unsupported_mime_rejected(mock_mode, mime):
    with pytest.raises(ExtractionError, match="Unsupported"):
        extract(b"data", mime)


def test_empty_file_rejected(mock_mode):
    with pytest.raises(ExtractionError, match="empty"):
        extract(b"", "application/pdf")


@pytest.mark.parametrize(
    "name, mime",
    [("part.pdf", "application/pdf"), ("A.PNG", "image/png"), ("x.jpg", "image/jpeg"), ("x.jpeg", "image/jpeg")],
)
def test_mime_for_filename(name, mime):
    assert mime_for_filename(name) == mime


def test_mime_for_filename_rejects_other_types():
    with pytest.raises(ExtractionError):
        mime_for_filename("part.step")


def test_normalize_mime_alias():
    assert normalize_mime("image/jpg") == "image/jpeg"


def test_extraction_never_returns_prices():
    for field in PartSpec.model_fields:
        assert "price" not in field and "cost" not in field


# --------------------------------------------------------------- fixtures


@pytest.mark.parametrize("name", SAMPLES)
def test_sample_files_exist(name):
    pdf = config.FIXTURES_DIR / f"sample_{name}.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")
    assert (config.FIXTURES_DIR / f"sample_spec_{name}.json").exists()


@pytest.mark.parametrize("name", SAMPLES)
def test_expected_specs_validate_and_price(name, settings):
    spec = load_mock_spec(config.FIXTURES_DIR / f"sample_spec_{name}.json")
    result = price_part(spec, settings)
    assert result.ok, result.missing
    assert spec.quantity in [line.quantity for line in result.breakdown.lines]


def test_samples_cover_both_unit_systems():
    units = {load_mock_spec(config.FIXTURES_DIR / f"sample_spec_{n}.json").units for n in SAMPLES}
    assert units == {"in", "mm"}


def _drawn(pdf: bytes) -> list[bytes]:
    """What each page draws. The raw bytes differ between computers, because zlib versions compress differently."""
    streams = re.findall(rb"stream\r?\n(.*?)endstream", pdf, re.S)
    return [zlib.decompress(base64.a85decode(s.strip().removesuffix(b"~>"))) for s in streams]


def test_generator_matches_committed_fixtures(tmp_path):
    """Regenerating the fixtures gives the same drawings and specs that are committed."""
    sys.path.insert(0, str(config.FIXTURES_DIR))
    try:
        import make_sample_drawings
    finally:
        sys.path.pop(0)

    make_sample_drawings.main(tmp_path)
    for name in SAMPLES:
        pdf, spec = f"sample_{name}.pdf", f"sample_spec_{name}.json"
        drawn = _drawn((tmp_path / pdf).read_bytes())
        assert drawn and drawn == _drawn((config.FIXTURES_DIR / pdf).read_bytes()), pdf
        assert (tmp_path / spec).read_text() == (config.FIXTURES_DIR / spec).read_text(), spec
        expected = json.loads((tmp_path / f"sample_spec_{name}.json").read_text())
        assert PartSpec.model_validate(expected)
