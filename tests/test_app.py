"""End-to-end UI tests in mock mode using Streamlit's AppTest."""

import json

import pytest
from streamlit.testing.v1 import AppTest

from quoteshop import config

APP = str(config.ROOT / "app.py")
BRACKET_PDF = (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes()


@pytest.fixture
def at(monkeypatch, tmp_path):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    monkeypatch.setattr(config, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(config, "QUOTES_DIR", tmp_path / "quotes")
    app = AppTest.from_file(APP, default_timeout=30)
    app.run()
    assert not app.exception
    return app


def upload_and_extract(at):
    at.file_uploader(key="drawing").set_value(("bracket.pdf", BRACKET_PDF, "application/pdf")).run()
    at.button(key="extract").click().run()
    assert not at.exception
    return at


def price_table(at):
    return next((d for d in at.dataframe if "Unit price" in d.value.columns), None)


def price_rows(at):
    return price_table(at).value.to_dict("records")


def row_for(at, qty):
    return next(r for r in price_rows(at) if r["Quantity"] == qty)


def test_starts_with_upload_only(at):
    assert any("Mock mode" in i.value for i in at.info)
    assert at.file_uploader(key="drawing").value is None
    assert not [h for h in at.header if "Review" in h.value]


def test_upload_extract_review_and_price(at):
    upload_and_extract(at)

    assert at.text_input(key="f_part_number_1").value == "BR-1001"
    assert at.selectbox(key="f_material_key_1").value == "al_6061"
    assert at.number_input(key="f_quantity_1").value == 25
    assert [r["Quantity"] for r in price_rows(at)] == [1, 10, 25, 100]

    q25 = row_for(at, 25)
    assert q25["Unit price"] == "$64.79"
    assert q25["Total"] == "$1,619.75"  # $64.79 x 25, multiplies out exactly
    assert q25["Note"] == "Drawing quantity"
    assert "Minimum order" in row_for(at, 1)["Note"]

    assert any(e.label == "How we calculated this" for e in at.expander)


def test_uncertain_fields_are_flagged(at):
    upload_and_extract(at)
    assert any("unsure" in w.value and "Features" in w.value for w in at.warning)
    assert at.number_input(key="f_feat_holes_1").label.startswith("⚠️")
    assert not at.text_input(key="f_part_number_1").label.startswith("⚠️")


def test_sample_button_works_without_upload(at):
    at.button(key="use_sample").click().run()
    at.button(key="extract").click().run()
    assert row_for(at, 25)["Unit price"] == "$64.79"


def test_missing_material_shows_red_error(at):
    upload_and_extract(at)
    at.selectbox(key="f_material_key_1").select_index(0).run()  # "choose a material"
    assert any("Can't price" in e.value and "Material" in e.value for e in at.error)
    assert price_table(at) is None


def test_missing_dimension_shows_red_error(at):
    upload_and_extract(at)
    at.number_input(key="f_stock_y_1").set_value(0.0).run()  # cleared / zero
    assert any("Width (Y)" in e.value for e in at.error)


def test_editing_spec_reprices(at):
    upload_and_extract(at)
    before = row_for(at, 25)["Unit price"]
    at.selectbox(key="f_material_key_1").set_value("ss_304").run()
    after = row_for(at, 25)["Unit price"]
    assert float(after.strip("$").replace(",", "")) > float(before.strip("$").replace(",", ""))


def test_mm_units_reprice(at):
    upload_and_extract(at)
    at.radio(key="f_units_1").set_value("mm").run()
    # 4.000 x 2.000 x 0.750 read as mm becomes a tiny part, converted to inches.
    calc = next(d for d in at.dataframe if "Step" in d.value.columns).value
    part_size = calc.loc[calc["Step"] == "Part size", "How"].item()
    assert part_size == "0.157 × 0.079 × 0.030 in"


def test_sidebar_rate_changes_price_and_saves(at, tmp_path):
    upload_and_extract(at)
    at.sidebar.number_input[0].set_value(190.0).run()  # hourly rate
    assert row_for(at, 25)["Unit price"] != "$64.79"
    assert any("Unsaved" in c.value for c in at.sidebar.caption)

    at.button(key="save_settings").click().run()
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert saved["hourly_rate"] == 190.0


def test_new_extraction_resets_form(at):
    upload_and_extract(at)
    at.text_input(key="f_part_number_1").set_value("EDITED").run()
    at.button(key="extract").click().run()
    assert at.text_input(key="f_part_number_2").value == "BR-1001"



def test_create_quote_download_and_email(at, tmp_path):
    upload_and_extract(at)
    at.text_input(key="customer_name").set_value("Dana Rivera").run()
    at.text_input(key="customer_email").set_value("dana@example.com").run()
    at.button(key="create_quote").click().run()
    assert not at.exception

    saved = list((tmp_path / "quotes").glob("Q-*.json"))
    assert len(saved) == 1
    number = saved[0].stem
    assert any(number in s.value for s in at.success)
    assert len(at.get("download_button")) == 2  # the materials template and the quote PDF
    email = at.code[0].value
    assert email.startswith(f"Subject: Quote {number}")
    assert "Hi Dana," in email
    assert not at.warning or all("changed after" not in w.value for w in at.warning)


def test_editing_after_quote_shows_stale_warning(at):
    upload_and_extract(at)
    at.button(key="create_quote").click().run()
    at.number_input(key="f_quantity_1").set_value(40).run()
    assert any("changed after" in w.value for w in at.warning)


def test_second_quote_gets_next_number(at, tmp_path):
    upload_and_extract(at)
    at.button(key="create_quote").click().run()
    at.button(key="create_quote").click().run()
    names = sorted(p.stem[-3:] for p in (tmp_path / "quotes").glob("Q-*.json"))
    assert names == ["001", "002"]


# ------------------------------------------------------- review regressions


def test_out_of_range_extraction_does_not_crash(monkeypatch, at):
    """Quantity 0 or negative counts from the AI must not crash the form."""
    import quoteshop.extract as ex
    from quoteshop.schema import PartSpec

    bad = json.loads((config.FIXTURES_DIR / "sample_spec_bracket.json").read_text())
    bad.update(quantity=0, stock_z=-1.0, tightest_tolerance=-0.001)
    bad["features"]["holes"] = -2
    monkeypatch.setattr(ex, "load_mock_spec", lambda path=None: PartSpec.model_validate(bad))

    upload_and_extract(at)
    assert at.number_input(key="f_quantity_1").value is None
    assert at.number_input(key="f_stock_z_1").value is None
    assert at.number_input(key="f_tightest_tolerance_1").value == 0.001
    assert at.number_input(key="f_feat_holes_1").value == 0
    assert any("Height (Z)" in e.value for e in at.error)


def test_new_extraction_clears_previous_quote(at):
    upload_and_extract(at)
    at.button(key="create_quote").click().run()
    assert at.success
    at.button(key="extract").click().run()
    assert not [s for s in at.success if "saved to" in s.value]
    assert [d.label for d in at.get("download_button")] == ["Download template"]


def test_material_dropdown_shows_drawing_text(at):
    upload_and_extract(at)
    assert any("Drawing says: **AL 6061-T6**" in c.value for c in at.caption)


def test_save_settings_confirms_and_resets_editor(at, tmp_path):
    at.sidebar.number_input[0].set_value(120.0).run()
    at.button(key="save_settings").click().run()
    assert not at.exception
    assert any("Saved" in s.value for s in at.sidebar.success)
    assert not any("Unsaved" in c.value for c in at.sidebar.caption)
    assert json.loads((tmp_path / "settings.json").read_text())["hourly_rate"] == 120.0


def test_corrupt_settings_file_falls_back_to_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("QUOTESHOP_MOCK", "1")
    path = tmp_path / "settings.json"
    path.write_text('{"shop_name": "Half-written')
    monkeypatch.setattr(config, "SETTINGS_PATH", path)
    app = AppTest.from_file(APP, default_timeout=30)
    app.run()
    assert not app.exception
    assert any("couldn't be read" in e.value for e in app.sidebar.error)
    assert app.sidebar.number_input[0].value is None
    assert app.sidebar.number_input[0].placeholder == "95.00"  # example hourly rate


def example_warning(at):
    return next((w.value for w in at.warning if "example values" in w.value), "")


def test_example_values_warn_before_quoting(at):
    upload_and_extract(at)
    assert "Shop name, Hourly rate" in example_warning(at)
    at.sidebar.text_input[0].set_value("Acme CNC").run()
    assert "Shop name" not in example_warning(at)
    assert "Hourly rate" in example_warning(at)


# ------------------------------------------------- placeholders, theme, import


def test_settings_start_blank_with_examples(at, tmp_path):
    assert all(n.value is None and n.placeholder for n in at.sidebar.number_input)
    assert all(t.value == "" and t.placeholder for t in at.sidebar.text_input)
    assert len(at.sidebar.dataframe[0].value) == 10
    assert not any("Unsaved" in c.value for c in at.sidebar.caption)


def test_clearing_a_saved_value_returns_to_the_example(at, tmp_path):
    at.sidebar.number_input[0].set_value(95.0).run()  # same as the example, but the shop's own
    at.button(key="save_settings").click().run()
    assert at.sidebar.number_input[0].value == 95.0
    assert json.loads((tmp_path / "settings.json").read_text())["customized"] == ["hourly_rate"]
    at.sidebar.number_input[0].set_value(None).run()
    at.button(key="save_settings").click().run()
    assert at.sidebar.number_input[0].value is None
    assert json.loads((tmp_path / "settings.json").read_text())["customized"] == []


def test_zero_is_a_real_value(at):
    upload_and_extract(at)
    at.sidebar.number_input[1].set_value(0.0).run()  # no markup
    assert row_for(at, 25)["Unit price"] != "$64.79"
    assert "Markup" not in example_warning(at)


def test_theme_saves_without_saving_other_edits(at, tmp_path):
    import streamlit as st

    at.sidebar.number_input[0].set_value(190.0).run()
    try:
        at.segmented_control(key="theme_choice").set_value("dark").run()
        assert not at.exception
        assert st.get_option("theme.base") == "dark"
        saved = json.loads((tmp_path / "settings.json").read_text())
        assert saved["theme"] == "dark" and saved["hourly_rate"] == 95.0
        assert at.sidebar.number_input[0].value == 190.0
    finally:
        st.config.set_option("theme.base", None)


def test_import_materials_then_save(at, tmp_path):
    csv = b"Name,Price per lb,Density,Removal rate\nAL 6061,$4.75,0.098,2\nMystery,,0.1,1\n"
    at.file_uploader(key="materials_file_0").set_value(("mats.csv", csv, "text/csv")).run()
    assert not at.exception
    assert any("Loaded 1 material " in s.value for s in at.sidebar.success)
    assert any("Row 3 (Mystery) needs a valid price per lb" in e.value for e in at.sidebar.error)
    at.button(key="save_settings").click().run()
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert list(saved["materials"]) == ["al_6061"]
    assert saved["materials"]["al_6061"]["price_per_lb"] == 4.75
    assert "materials" in saved["customized"]


def test_bad_import_changes_nothing(at):
    at.file_uploader(key="materials_file_0").set_value(("mats.csv", b"foo,bar\n1,2\n", "text/csv")).run()
    assert not at.exception
    assert any("Missing column: name" in e.value for e in at.sidebar.error)
    assert len(at.sidebar.dataframe[0].value) == 10
