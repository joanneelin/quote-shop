"""HTTP API for the web app. Thin wrappers: all the logic lives in the other modules.

Run locally:  uvicorn quoteshop.api:app --port 8000
There are no logins yet, so only run it on your own computer.
"""

from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from quoteshop import config
from quoteshop.errors import ExtractionError
from quoteshop.extract import extract, mime_for_filename
from quoteshop.materials import TEMPLATE_CSV, materials_to_rows, read_materials_file, rows_to_materials
from quoteshop.pricing import price_part, price_rows
from quoteshop.quote_pdf import build_quote_pdf, quote_email
from quoteshop.quote_store import create_quote, load_quote
from quoteshop.review import breakdown_steps, seed_values
from quoteshop.schema import PartSpec, ShopSettings
from quoteshop.settings_store import PLACEHOLDER_FIELDS, default_settings, load_settings, save_settings

MAX_UPLOAD = 4 * 1024 * 1024  # Vercel rejects request bodies over 4.5 MB
FIELD_NAMES = {"material_key": "Material", "stock_x": "Length", "stock_y": "Width", "stock_z": "Height"}

app = FastAPI(title="QuoteShop API")


@app.exception_handler(ExtractionError)
async def extraction_error(_request, exc: ExtractionError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


class SettingsIn(BaseModel):
    """What the shop typed. Null or blank means keep using the example value."""

    shop_name: str | None = None
    hourly_rate: float | None = Field(None, ge=0)
    markup_pct: float | None = Field(None, ge=0)
    setup_minutes_default: float | None = Field(None, ge=0)
    minimum_order: float | None = Field(None, ge=0)
    lead_time_text: str | None = None
    materials: list[dict] = []
    theme: Literal["system", "light", "dark"] = "system"


class PriceIn(BaseModel):
    spec: PartSpec


class QuoteIn(PriceIn):
    customer_name: str = ""
    customer_email: str = ""


def _load() -> ShopSettings:
    try:
        return load_settings()
    except (ValidationError, ValueError):
        raise HTTPException(500, "settings.json couldn't be read. Fix or delete it, then reload.") from None


def _settings_out(s: ShopSettings) -> dict:
    d = default_settings()
    simple = [f for f in PLACEHOLDER_FIELDS if f != "materials"]
    return {
        "values": {f: getattr(s, f) if f in s.customized else None for f in simple},
        "examples": {f: getattr(d, f) for f in simple},
        "materials": materials_to_rows(s.materials) if "materials" in s.customized else [],
        "example_materials": materials_to_rows(d.materials),
        "material_options": [{"key": k, "label": m.label} for k, m in s.materials.items()],
        "using_examples": [label for f, label in PLACEHOLDER_FIELDS.items() if f not in s.customized],
        "theme": s.theme,
    }


def _read(upload: UploadFile) -> bytes:
    data = upload.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That file is over 4 MB. Upload a smaller one.")
    return data


@app.get("/api/settings")
def get_settings():
    return _settings_out(_load())


@app.put("/api/settings")
def put_settings(body: SettingsIn):
    materials, problems = rows_to_materials(body.materials)
    if problems:
        raise HTTPException(422, " ".join(problems))
    entered = body.model_dump(exclude={"materials", "theme"})
    entered = {f: (v.strip() or None) if isinstance(v, str) else v for f, v in entered.items()}
    entered["materials"] = materials or None
    defaults = default_settings()
    new = _load().model_copy(
        update={f: getattr(defaults, f) if v is None else v for f, v in entered.items()}
        | {"customized": [f for f in PLACEHOLDER_FIELDS if entered[f] is not None], "theme": body.theme}
    )
    save_settings(new)
    return _settings_out(new)


@app.post("/api/materials/import")
def import_materials(file: UploadFile):
    materials, problems = read_materials_file(file.filename or "", _read(file))
    return {"materials": materials_to_rows(materials), "problems": problems}


@app.get("/api/materials/template")
def materials_template():
    headers = {"Content-Disposition": 'attachment; filename="materials_template.csv"'}
    return Response(TEMPLATE_CSV, media_type="text/csv", headers=headers)


@app.get("/api/sample")
def sample_drawing():
    return FileResponse(config.FIXTURES_DIR / "sample_bracket.pdf", media_type="application/pdf")


@app.post("/api/extract")
def extract_drawing(file: UploadFile):
    mime = mime_for_filename(file.filename or "")
    spec = seed_values(extract(_read(file), mime, material_keys=list(_load().materials)))
    return {"spec": spec, "mock": config.is_mock()}


@app.post("/api/price")
def price(body: PriceIn):
    result = price_part(body.spec, _load())
    if not result.ok:
        return {"missing": [FIELD_NAMES.get(f, f) for f in result.missing], "price": None}
    b = result.breakdown
    return {
        "missing": [],
        "price": {
            "rows": [
                {"quantity": r.quantity, "unit": float(r.unit_price), "total": float(r.total), "minimum": r.minimum_applied}
                for r in price_rows(b)
            ],
            "costs": {"material": b.material_cost, "machining": b.machine_cost, "finish": b.finish_cost, "setup": b.setup_cost},
            "minutes": b.cycle_minutes,
            "markup_pct": b.markup_pct,
            "steps": breakdown_steps(b),
        },
    }


@app.post("/api/quotes", status_code=201)
def new_quote(body: QuoteIn):
    settings = _load()
    result = price_part(body.spec, settings)
    if not result.ok:
        raise HTTPException(422, "Fill in the missing specs before creating a quote.")
    quote = create_quote(body.spec, settings, result.breakdown, body.customer_name, body.customer_email)
    return {"number": quote.quote_number, "email": quote_email(quote)}


@app.get("/api/quotes/{number}/pdf")
def quote_pdf(number: str):
    if not (number.startswith("Q-") and number[2:].replace("-", "").isdigit()):
        raise HTTPException(404, "Quote not found.")
    try:
        quote = load_quote(number)
    except FileNotFoundError:
        raise HTTPException(404, "Quote not found.") from None
    headers = {"Content-Disposition": f'attachment; filename="{number}.pdf"'}
    return Response(build_quote_pdf(quote), media_type="application/pdf", headers=headers)
