"""HTTP API for the web app. Thin wrappers: all the logic lives in the other modules.

Every request that reads or changes shop data carries the user's Supabase login token,
which is passed on to the database. See shop_db.py.
"""

from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from quoteshop import config
from quoteshop.errors import ExtractionError
from quoteshop.extract import extract, mime_for_filename
from quoteshop.materials import TEMPLATE_CSV, materials_to_rows, read_materials_file, rows_to_materials
from quoteshop.pricing import price_part, price_rows
from quoteshop.quote_pdf import build_quote_pdf, quote_email
from quoteshop.quote_store import build_quote
from quoteshop.review import breakdown_steps, seed_values
from quoteshop.schema import PartSpec, Quote, ShopSettings
from quoteshop.settings_store import DEFAULT_SETTINGS, PLACEHOLDER_FIELDS, default_settings, load_settings, parse_settings
from quoteshop.shop_db import DbError, DuplicateQuote, ShopDb

MAX_UPLOAD = 4 * 1024 * 1024  # Vercel rejects request bodies over 4.5 MB
FIELD_NAMES = {"material_key": "Material", "stock_x": "Length", "stock_y": "Width", "stock_z": "Height"}

app = FastAPI(title="QuoteShop API")


@app.exception_handler(DbError)
async def db_error(_request, exc: DbError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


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


class PriceIn(BaseModel):
    spec: PartSpec


class QuoteIn(PriceIn):
    customer_name: str = ""
    customer_email: str = ""


def get_db(authorization: Annotated[str | None, Header()] = None) -> ShopDb:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Log in to continue.")
    return ShopDb(token)


Db = Annotated[ShopDb, Depends(get_db)]


def get_settings_for_shop(db: Db) -> ShopSettings:
    """Also what proves the login is real: the database rejects a bad token."""
    data = db.settings()
    if data is None:
        raise HTTPException(403, "Create or join a shop first.")
    try:
        return parse_settings(DEFAULT_SETTINGS | data)
    except ValidationError:
        raise HTTPException(500, "This shop's settings couldn't be read.") from None


Shop = Annotated[ShopSettings, Depends(get_settings_for_shop)]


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
    }


def _read(upload: UploadFile) -> bytes:
    data = upload.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That file is over 4 MB. Upload a smaller one.")
    return data


@app.get("/api/settings")
def get_settings(shop: Shop):
    return _settings_out(shop)


@app.put("/api/settings")
def put_settings(body: SettingsIn, shop: Shop, db: Db):
    materials, problems = rows_to_materials(body.materials)
    if problems:
        raise HTTPException(422, " ".join(problems))
    entered = body.model_dump(exclude={"materials"})
    entered = {f: (v.strip() or None) if isinstance(v, str) else v for f, v in entered.items()}
    entered["materials"] = materials or None
    defaults = default_settings()
    new = shop.model_copy(
        update={f: getattr(defaults, f) if v is None else v for f, v in entered.items()}
        | {"customized": [f for f in PLACEHOLDER_FIELDS if entered[f] is not None]}
    )
    db.save_settings(new.model_dump(mode="json", exclude={"theme"}))
    return _settings_out(new)


@app.post("/api/materials/import")
def import_materials(file: UploadFile, _shop: Shop):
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
def extract_drawing(file: UploadFile, shop: Shop):
    mime = mime_for_filename(file.filename or "")
    spec = seed_values(extract(_read(file), mime, material_keys=list(shop.materials)))
    return {"spec": spec, "mock": config.is_mock()}


@app.post("/api/price")
def price(body: PriceIn, shop: Shop):
    result = price_part(body.spec, shop)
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
def new_quote(body: QuoteIn, shop: Shop, db: Db):
    result = price_part(body.spec, shop)
    if not result.ok or not body.spec.quantity:
        raise HTTPException(422, "Fill in the missing specs before creating a quote.")
    today = date.today()
    for _ in range(5):  # a coworker may take the same number first
        number = db.next_quote_number(today)
        quote = build_quote(number, today, body.spec, shop, result.breakdown, body.customer_name, body.customer_email)
        try:
            db.add_quote(quote)
        except DuplicateQuote:
            continue
        return {"number": number, "email": quote_email(quote)}
    raise HTTPException(409, "Someone else is creating quotes right now. Try again.")


@app.get("/api/quotes")
def list_quotes(db: Db):
    out = []
    for q in db.quotes():
        lines = {r.quantity: float(r.total) for r in price_rows(q.breakdown)}
        qty = q.spec.quantity if q.spec.quantity in lines else min(lines)
        out.append({
            "number": q.quote_number, "date": q.quote_date, "customer": q.customer_name,
            "part": q.spec.part_name or q.spec.part_number or "Unnamed part", "quantity": qty, "total": lines[qty],
        })
    return out


@app.get("/api/quotes/{number}/pdf")
def quote_pdf(number: str, db: Db):
    quote = db.quote(number)
    if quote is None:
        raise HTTPException(404, "Quote not found.")
    headers = {"Content-Disposition": f'attachment; filename="{quote.quote_number}.pdf"'}
    return Response(build_quote_pdf(quote), media_type="application/pdf", headers=headers)


def _local_quotes() -> list[Quote]:
    quotes = []
    for path in sorted(config.QUOTES_DIR.glob("Q-*.json")):
        try:
            quotes.append(Quote.model_validate_json(path.read_text()))
        except ValidationError:
            continue
    return quotes


@app.get("/api/local-data")
def local_data(_db: Db):
    """What the single-shop version saved on this computer, if it can be brought in."""
    if not config.import_local() or not config.SETTINGS_PATH.exists():
        return {"materials": 0, "quotes": 0}
    settings = load_settings()
    return {"materials": len(settings.materials) if "materials" in settings.customized else 0, "quotes": len(_local_quotes())}


@app.post("/api/local-data")
def import_local_data(shop: Shop, db: Db):
    if not config.import_local() or not config.SETTINGS_PATH.exists():
        raise HTTPException(404, "There's nothing to bring in.")
    local = load_settings()
    custom = [f for f in PLACEHOLDER_FIELDS if f in local.customized or f == "shop_name"]
    db.save_settings(local.model_copy(update={"shop_name": shop.shop_name, "customized": custom}).model_dump(mode="json", exclude={"theme"}))
    for quote in _local_quotes():
        try:
            db.add_quote(quote)
        except DuplicateQuote:
            continue
    return {"ok": True}
