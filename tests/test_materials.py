import io

import pandas as pd
import pytest

from quoteshop.materials import TEMPLATE_CSV, make_key, read_materials_file, rows_to_materials
from quoteshop.settings_store import DEFAULT_SETTINGS, default_settings, load_settings, save_settings

ROW = {"label": "Aluminum 6061", "price_per_lb": 4.5, "density_lb_in3": 0.098, "mrr_in3_min": 2.0, "key": None}


def test_key_comes_from_name_or_is_kept():
    assert make_key("Titanium 6Al-4V") == "titanium_6al_4v"
    assert list(rows_to_materials([ROW])[0]) == ["aluminum_6061"]
    assert list(rows_to_materials([{**ROW, "key": "al_6061"}])[0]) == ["al_6061"]


def test_blank_rows_ignored_and_bad_rows_reported():
    blank = dict.fromkeys(ROW, float("nan"))
    materials, problems = rows_to_materials([ROW, blank, ROW, {**ROW, "label": "X", "mrr_in3_min": 0}, {**ROW, "label": None}])
    assert len(materials) == 1
    assert problems == [
        "Row 3 (Aluminum 6061) is listed twice.",
        "Row 4 (X) needs a valid removal rate (in³/min).",
        "Row 5 needs a valid name.",
    ]


def test_metric_density_is_caught():
    materials, problems = rows_to_materials([{**ROW, "density_lb_in3": 2.7}])
    assert not materials and "g/cm³" in problems[0]


def test_template_imports_cleanly():
    materials, problems = read_materials_file("t.csv", TEMPLATE_CSV.encode())
    assert len(materials) == 2 and not problems


@pytest.mark.parametrize(
    "data",
    [
        "\ufeffMATERIAL,$/lb,lb/in³,MRR\nBrass,\"$1,006.50\",0.307,2.5\n".encode(),
        "Name;Cost;Density;Removal\nBrass;1006.5;0.307;2.5\n".encode(),
        "Name,Price,lb/in³,Removal rate\nBrass,1006.5,0.307,2.5\n".encode("cp1252"),
    ],
)
def test_header_and_format_variants(data):
    materials, problems = read_materials_file("m.CSV", data)
    assert not problems
    assert materials["brass"].price_per_lb == 1006.5


def test_excel_file():
    buf = io.BytesIO()
    pd.DataFrame({"Name": ["Brass"], "Price": [6], "Density": [0.307], "Removal rate": [2.5]}).to_excel(buf, index=False)
    materials, problems = read_materials_file("m.xlsx", buf.getvalue())
    assert not problems and materials["brass"].mrr_in3_min == 2.5


def test_other_units_are_not_accepted():
    _, problems = read_materials_file("m.csv", b"Name,Price per kg,Density g/cm3,MRR\nA,1,2.7,1\n")
    assert "Missing column: price per lb." in problems
    assert "Missing column: density (lb/in³)." in problems


@pytest.mark.parametrize("name, data", [("m.xlsx", b"junk"), ("m.csv", b""), ("m.csv", b"\x00\x01")])
def test_broken_files_never_raise(name, data):
    materials, problems = read_materials_file(name, data)
    assert not materials and problems


def test_header_only_file():
    assert read_materials_file("m.csv", b"Name,Price,Density,MRR\n") == ({}, ["The file has no materials in it."])


def test_old_settings_file_marks_changed_values(tmp_path):
    import json

    old = {**DEFAULT_SETTINGS, "hourly_rate": 120.0}
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(old))
    assert load_settings(path).customized == ["hourly_rate"]
    save_settings(default_settings(), path)
    assert load_settings(path).customized == []
