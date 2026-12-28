"""Turn materials table rows, or an uploaded CSV/Excel file, into Material settings."""

import io
import math
import re

import pandas as pd

from quoteshop.schema import Material

COLUMNS = ["label", "price_per_lb", "density_lb_in3", "mrr_in3_min", "key"]
NUMBERS = {
    "price_per_lb": "price per lb",
    "density_lb_in3": "density (lb/in³)",
    "mrr_in3_min": "removal rate (in³/min)",
}
TEMPLATE_CSV = (
    "Name,Price per lb,Density (lb/in3),Removal rate (in3/min)\n"
    "Aluminum 6061,4.50,0.098,2.0\n"
    "Stainless 304,5.00,0.289,0.4\n"
)

# Accepted headers, lowercased with everything but letters and digits removed.
# Other units (per kg, g/cm3) are left out on purpose so they aren't misread.
_HEADERS = {
    "label": {"name", "material", "materialname", "label", "description"},
    "price_per_lb": {"priceperlb", "pricelb", "lb", "price", "costperlb", "costlb", "cost", "usdperlb", "usdlb"},
    "density_lb_in3": {"densitylbin3", "density", "lbin3", "densitylbsin3", "lbsin3"},
    "mrr_in3_min": {"removalratein3min", "removalrate", "removalin3min", "removal", "mrr", "mrrin3min", "in3min"},
    "key": {"key", "id", "code"},
}


def make_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _text(value) -> str:
    return "" if value is None or (not isinstance(value, str) and pd.isna(value)) else str(value).strip()


def _number(value) -> float | None:
    try:
        x = float(_text(value).replace("$", "").replace(",", ""))
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def rows_to_materials(rows: list[dict], first_row: int = 1) -> tuple[dict[str, Material], list[str]]:
    """Return (materials by key, problems). Blank rows are ignored; bad rows are reported and left out."""
    materials: dict[str, Material] = {}
    problems = []
    for n, row in enumerate(rows, first_row):
        if not any(_text(row.get(c)) for c in COLUMNS):
            continue
        name = _text(row.get("label")) or _text(row.get("key"))
        where = f"Row {n}" + (f" ({name})" if name else "")
        values = {c: _number(row.get(c)) for c in NUMBERS}
        needs = [] if name else ["name"]
        needs += [NUMBERS[c] for c, v in values.items() if v is None or v < 0 or (v == 0 and c != "price_per_lb")]
        key = make_key(_text(row.get("key")) or name)
        if needs:
            problems.append(f"{where} needs a valid {', '.join(needs)}.")
        elif values["density_lb_in3"] > 1:
            problems.append(f"{where}: density {values['density_lb_in3']:g} is too high for lb/in³. Is it in g/cm³?")
        elif not key:
            problems.append(f"{where} needs a name with letters or numbers.")
        elif key in materials:
            problems.append(f"{where} is listed twice.")
        else:
            materials[key] = Material(label=name, **values)
    return materials, problems


def materials_to_rows(materials: dict[str, Material]) -> list[dict]:
    return [{"key": k, **m.model_dump()} for k, m in materials.items()]


def read_materials_file(filename: str, data: bytes) -> tuple[dict[str, Material], list[str]]:
    """Read a CSV or .xlsx with a header row. Never raises on bad input."""
    try:
        if filename.lower().endswith(".xlsx"):
            df = pd.read_excel(io.BytesIO(data), dtype=str)
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", errors="replace")
            header = text.lstrip().split("\n", 1)[0]
            sep = next((s for s in (",", ";", "\t") if s in header), ",")
            df = pd.read_csv(io.StringIO(text), dtype=str, sep=sep, skip_blank_lines=False, index_col=False)
    except Exception:  # pandas and zip readers raise many types on broken files
        return {}, ["That file couldn't be read. Upload a CSV or .xlsx file with a header row."]

    found: dict[str, str] = {}
    for column in df.columns:
        header = re.sub(r"[^a-z0-9]", "", str(column).lower().replace("³", "3"))
        field = next((f for f, names in _HEADERS.items() if header in names), None)
        if field and field not in found:
            found[field] = column
    missing = [text for f, text in {"label": "name", **NUMBERS}.items() if f not in found]
    if missing:
        return {}, [f"Missing column: {m}." for m in missing] + ["Download the template to see the layout."]

    rows = [{f: r[c] for f, c in found.items()} for r in df.to_dict("records")]
    materials, problems = rows_to_materials(rows, first_row=2)  # row 1 is the header
    if not materials and not problems:
        problems = ["The file has no materials in it."]
    return materials, problems
