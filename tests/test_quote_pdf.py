import json
from datetime import date

import pytest

from quoteshop.extract import load_mock_spec
from quoteshop.pricing import price_part
from quoteshop.quote_pdf import FOOTER, build_quote_pdf, features_summary, quote_email
from quoteshop.quote_store import create_quote, load_quote, next_quote_number
from quoteshop.schema import Features

DAY = date(2026, 11, 28)


@pytest.fixture
def quote(settings, tmp_path):
    spec = load_mock_spec()
    s = settings.model_copy(update={"shop_name": "Acme CNC"})
    return create_quote(spec, s, price_part(spec, s).breakdown, "Dana Rivera", "dana@example.com", today=DAY, quotes_dir=tmp_path)


# ------------------------------------------------------------------ numbering


def test_first_quote_number_of_the_day(tmp_path):
    assert next_quote_number(DAY, tmp_path / "missing") == "Q-20261128-001"


def test_quote_numbers_increment_per_day(settings, tmp_path):
    spec = load_mock_spec()
    b = price_part(spec, settings).breakdown
    numbers = [create_quote(spec, settings, b, today=DAY, quotes_dir=tmp_path).quote_number for _ in range(3)]
    assert numbers == ["Q-20261128-001", "Q-20261128-002", "Q-20261128-003"]
    other_day = create_quote(spec, settings, b, today=date(2026, 11, 29), quotes_dir=tmp_path)
    assert other_day.quote_number == "Q-20261129-001"


def test_numbering_skips_past_gaps_and_ignores_junk(tmp_path):
    (tmp_path / "Q-20261128-007.json").write_text("{}")
    (tmp_path / "Q-20261128-notes.json").write_text("{}")
    assert next_quote_number(DAY, tmp_path) == "Q-20261128-008"


# --------------------------------------------------------------------- saving


def test_quote_saved_with_spec_settings_and_breakdown(quote, tmp_path):
    path = tmp_path / f"{quote.quote_number}.json"
    data = json.loads(path.read_text())
    assert set(data) >= {"spec", "settings", "breakdown", "quote_number", "customer_name"}
    assert data["settings"]["shop_name"] == "Acme CNC"
    assert load_quote(quote.quote_number, tmp_path) == quote


def test_valid_until_uses_settings(quote):
    assert quote.quote_date == DAY
    assert (quote.valid_until - quote.quote_date).days == quote.settings.quote_valid_days


def test_customer_fields_trimmed(settings, tmp_path):
    spec = load_mock_spec()
    q = create_quote(spec, settings, price_part(spec, settings).breakdown, "  Dana ", " d@x.com ", today=DAY, quotes_dir=tmp_path)
    assert (q.customer_name, q.customer_email) == ("Dana", "d@x.com")


# ------------------------------------------------------------------------ PDF


def test_pdf_is_valid_and_contains_key_content(quote):
    pdf = build_quote_pdf(quote, compress=False)
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    for text in [
        b"Acme CNC", b"Q-20261128-001", b"Dana Rivera", b"dana@example.com",
        b"MOUNTING BRACKET", b"BR-1001", b"Aluminum 6061", b"2-3 weeks ARO",
        b"Anodize clear, Type II", b"$1,619.75", b"$64.79", FOOTER.encode(),
    ]:
        assert text in pdf, text


def test_pdf_never_shows_internal_costs(quote):
    pdf = build_quote_pdf(quote, compress=False)
    b = quote.breakdown
    for internal in (f"{b.material_cost:,.2f}", f"{b.machine_cost:,.2f}", f"{b.setup_cost:,.2f}", "markup", "hourly"):
        assert internal.encode() not in pdf


def test_pdf_escapes_markup_characters(settings, tmp_path):
    spec = load_mock_spec().model_copy(update={"part_name": "Cover <A&B>"})
    q = create_quote(spec, settings, price_part(spec, settings).breakdown, today=DAY, quotes_dir=tmp_path)
    pdf = build_quote_pdf(q, compress=False)
    # reportlab draws "<", "&", ">" as separate text runs; join them back up
    assert b"Cover <A&B>" in pdf.replace(b") Tj (", b"")


def test_pdf_without_customer(settings, tmp_path):
    spec = load_mock_spec()
    q = create_quote(spec, settings, price_part(spec, settings).breakdown, today=DAY, quotes_dir=tmp_path)
    assert build_quote_pdf(q).startswith(b"%PDF")


# ---------------------------------------------------------------------- email


def test_email_text(quote):
    text = quote_email(quote)
    assert text.startswith("Subject: Quote Q-20261128-001: MOUNTING BRACKET")
    assert "Hi Dana," in text
    assert "$1,619.75" in text
    assert "* Minimum order of $150.00 applies." in text
    assert "Q-20261128-001.pdf" in text
    assert FOOTER in text
    assert text.rstrip().endswith("Acme CNC")


def test_email_without_customer_name(settings, tmp_path):
    spec = load_mock_spec()
    q = create_quote(spec, settings, price_part(spec, settings).breakdown, today=DAY, quotes_dir=tmp_path)
    assert "\nHi,\n" in quote_email(q)


def test_features_summary():
    assert features_summary(Features(holes=1, threaded_holes=8, other=["knurl"])) == "1 hole, 8 threaded holes, knurl"
    assert features_summary(Features()) == "—"


def test_long_date_has_no_leading_zero():
    from quoteshop.quote_pdf import long_date

    assert long_date(date(2026, 12, 5)) == "December 5, 2026"


@pytest.mark.parametrize("x, text", [(0.0005, "0.0005"), (0.00005, "0.00005"), (0.02, "0.02"), (0.1, "0.1"), (5.0, "5")])
def test_plain_number_never_scientific(x, text):
    from quoteshop.quote_pdf import plain_number

    assert plain_number(x) == text
