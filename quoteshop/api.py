"""HTTP API for the web app. Thin wrappers: all the logic lives in the other modules.

There are no accounts and nothing is stored here. Each person's shop settings and past
quotes live in their own browser, which sends along whatever a request needs.
"""

from datetime import date
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from quoteshop import config
from quoteshop.errors import ExtractionError
from quoteshop.extract import extract, load_mock_spec, mime_for_filename
from quoteshop.limits import LimitReached, count_drawing, visitor
from quoteshop.materials import TEMPLATE_CSV, materials_to_rows, read_materials_file, rows_to_materials
from quoteshop.pricing import price_part, price_rows
from quoteshop.quote_pdf import build_quote_pdf, quote_email
from quoteshop.quote_store import build_quote
from quoteshop.review import breakdown_steps, seed_values
from quoteshop.schema import FeatureMinutes, PartSpec, Quote, ShopSettings, ToleranceRule
from quoteshop.settings_store import PLACEHOLDER_FIELDS, default_settings, load_settings

MAX_UPLOAD = 4 * 1024 * 1024  # Vercel rejects request bodies over 4.5 MB
MAX_JSON = 256 * 1024
FIELD_NAMES = {"material_key": "Material", "stock_x": "Length", "stock_y": "Width", "stock_z": "Height"}

app = FastAPI(title="QuoteShop API")


@app.middleware("http")
async def limit_json(request: Request, call_next):
    """Anyone can call this, so don't let a huge request tie it up. Uploads have their own limit."""
    if request.headers.get("content-type", "").startswith("application/json"):
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > MAX_JSON:
            return JSONResponse({"detail": "That's too much data for one request."}, status_code=413)
    return await call_next(request)


@app.exception_handler(ExtractionError)
async def extraction_error(_request, exc: ExtractionError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(LimitReached)
async def limit_reached(_request, exc: LimitReached):
    return JSONResponse({"detail": str(exc)}, status_code=429)


class AdvancedIn(BaseModel):
    """Settings most shops leave alone. They are sent all together or not at all."""

    model_config = ConfigDict(allow_inf_nan=False)

    feature_minutes: FeatureMinutes
    quantity_breaks: list[Annotated[int, Field(ge=1, le=1_000_000)]] = Field(min_length=1, max_length=12)
    finish_adders_per_part: dict[str, Annotated[float, Field(ge=0)]] = Field(max_length=50)
    tolerance_multipliers: list[ToleranceRule] = Field(max_length=20)

    @field_validator("finish_adders_per_part")
    @classmethod
    def named(cls, adders):
        # a blank name would match every drawing
        if not all(name.strip() for name in adders):
            raise ValueError("finish without a name")
        return adders


class SettingsIn(BaseModel):
    """What the shop typed. Null or blank means keep using the example value."""

    shop_name: str | None = None
    hourly_rate: float | None = Field(None, ge=0)
    markup_pct: float | None = Field(None, ge=0)
    setup_minutes_default: float | None = Field(None, ge=0)
    minimum_order: float | None = Field(None, ge=0)
    lead_time_text: str | None = None
    materials: list[dict] = []
    advanced: AdvancedIn | None = None


class PriceIn(BaseModel):
    spec: PartSpec
    settings: SettingsIn = SettingsIn()


class QuoteIn(PriceIn):
    number: str = Field(pattern=r"^Q-\d{8}-\d{3,6}$")
    today: date  # the shop's own date; the server may be in another time zone
    customer_name: str = ""
    customer_email: str = ""


def _shop(body: SettingsIn) -> ShopSettings:
    """The full settings: what the shop entered, with example values for the rest."""
    materials, problems = rows_to_materials(body.materials)
    if problems:
        raise HTTPException(422, " ".join(problems))
    entered = body.model_dump(exclude={"materials", "advanced"})
    entered = {f: (v.strip() or None) if isinstance(v, str) else v for f, v in entered.items()}
    entered["materials"] = materials or None
    custom = {f: v for f, v in entered.items() if v is not None}
    if body.advanced:
        custom |= {f: getattr(body.advanced, f) for f in AdvancedIn.model_fields}
    return default_settings().model_copy(update=custom | {"customized": [f for f in PLACEHOLDER_FIELDS if f in custom]})


def _entered(out: dict) -> dict:
    """The part of _settings_out that a browser saves and sends back as SettingsIn."""
    return out["values"] | {"materials": out["materials"], "advanced": out["advanced"]}


def _settings_out(s: ShopSettings) -> dict:
    d = default_settings()
    advanced, example = (x.model_dump(include=set(AdvancedIn.model_fields)) for x in (s, d))
    simple = [f for f in PLACEHOLDER_FIELDS if f != "materials"]
    return {
        "values": {f: getattr(s, f) if f in s.customized else None for f in simple},
        "examples": {f: getattr(d, f) for f in simple},
        "materials": materials_to_rows(s.materials) if "materials" in s.customized else [],
        "example_materials": materials_to_rows(d.materials),
        "advanced": None if advanced == example else advanced,
        "example_advanced": example,
        "material_options": [{"key": k, "label": m.label} for k, m in s.materials.items()],
        "using_examples": [label for f, label in PLACEHOLDER_FIELDS.items() if f not in s.customized],
    }


def _read(upload: UploadFile) -> bytes:
    data = upload.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That file is over 4 MB. Upload a smaller one.")
    return data


@app.post("/api/settings")
def check_settings(body: SettingsIn):
    """Check what was entered and fill in the examples. The browser does the saving."""
    return _settings_out(_shop(body))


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
def extract_drawing(request: Request, file: UploadFile, settings: Annotated[str, Form(max_length=MAX_JSON)] = "{}"):
    try:
        shop = _shop(SettingsIn.model_validate_json(settings))
    except ValidationError:
        raise HTTPException(422, "Your shop settings couldn't be read. Open Shop settings and save them again.") from None
    mime = mime_for_filename(file.filename or "")
    data = _read(file)
    if data == (config.FIXTURES_DIR / "sample_bracket.pdf").read_bytes():
        # A saved reading: instant, and it uses up none of the day's AI requests.
        return {"spec": seed_values(load_mock_spec()), "mock": False, "sample": True}
    if not config.is_mock():  # sample mode costs nothing
        count_drawing(visitor(request.headers.get("x-forwarded-for")))
    spec = seed_values(extract(data, mime, material_keys=list(shop.materials)))
    return {"spec": spec, "mock": config.is_mock()}


@app.post("/api/price")
def price(body: PriceIn):
    result = price_part(body.spec, _shop(body.settings))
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


def _summary(q: Quote) -> dict:
    """What the browser keeps: the quote itself, plus the columns its history list shows."""
    lines = {r.quantity: float(r.total) for r in price_rows(q.breakdown)}
    qty = q.spec.quantity if q.spec.quantity in lines else min(lines)
    return {
        "number": q.quote_number, "date": q.quote_date, "customer": q.customer_name,
        "part": q.spec.part_name or q.spec.part_number or "Unnamed part", "quantity": qty, "total": lines[qty],
        "quote": q.model_dump(mode="json"),
    }


@app.post("/api/quotes", status_code=201)
def new_quote(body: QuoteIn):
    shop = _shop(body.settings)
    result = price_part(body.spec, shop)
    if not result.ok or not body.spec.quantity:
        raise HTTPException(422, "Fill in the missing specs before creating a quote.")
    quote = build_quote(body.number, body.today, body.spec, shop, result.breakdown, body.customer_name, body.customer_email)
    return {"saved": _summary(quote), "email": quote_email(quote)}


@app.post("/api/quotes/pdf")
def quote_pdf(quote: Quote):
    return Response(build_quote_pdf(quote), media_type="application/pdf")


def _local_quotes() -> list[Quote]:
    quotes = []
    for path in sorted(config.QUOTES_DIR.glob("Q-*.json")):
        try:
            quotes.append(Quote.model_validate_json(path.read_text()))
        except ValidationError:
            continue
    return quotes


@app.get("/api/start")
def start():
    """What a new browser begins with. On the owner's computer, that's what the Streamlit app saved."""
    if not config.import_local() or not config.SETTINGS_PATH.exists():
        return {"settings": SettingsIn(), "quotes": []}
    return {"settings": _entered(_settings_out(load_settings())), "quotes": [_summary(q) for q in _local_quotes()]}
