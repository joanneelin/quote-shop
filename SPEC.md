# QuoteShop: Spec

> **How to use this file:** put it at the root of an empty repo, start Claude Code there, and paste:
>
> `Read SPEC.md. Build it one milestone at a time, starting with M1. After each milestone, run the tests, show me how to try it, and commit. Ask me before changing anything in the "Decisions" section.`

---

## 1. What we're building

A web app for small CNC machine shops. The shop uploads an engineering drawing (PDF or image) and gets a **draft price quote in under a minute**.

The flow:

1. **Upload** a part drawing (PDF, PNG or JPG).
2. **Extract:** a vision LLM reads the drawing and returns structured specs (material, dimensions, tolerances, features, quantity).
3. **Review:** the shop owner sees the specs in an editable form and fixes anything the AI got wrong. Fields the AI was unsure about are highlighted.
4. **Price:** a transparent pricing engine turns the specs into a cost breakdown, using the shop's own rates.
5. **Send:** generate a clean quote PDF (and a copy-paste email) to send to the customer.

**Who it's for:** owners and estimators at small job shops (1 to 30 people) who quote by hand today, often 30 to 60 minutes per part.

**The core principle:** the AI extracts, the human checks, and the math is deterministic and visible. Never let the LLM invent a price. Every dollar in the quote must trace back to a formula and a setting the shop controls.

---

## 2. Decisions

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Fastest path for one person |
| UI | Streamlit | Upload, forms and download buttons in a few lines |
| LLM | Anthropic API, model `claude-sonnet-5-5` (set in config, easy to swap) | Reads PDFs and images natively |
| Structured output | Structured outputs (`output_config.format`) with the `PartSpec` JSON schema | Guaranteed schema-valid JSON. *Changed in M4 (approved): `claude-sonnet-5-5` rejects forced `tool_choice`.* |
| PDF generation | `reportlab` | No system dependencies |
| Storage | Local JSON files (`settings.json`, `quotes/`) | No database for the MVP |
| Tests | `pytest` | Pricing logic must be unit tested |
| Secrets | `ANTHROPIC_API_KEY` from env / `.env` (via `python-dotenv`) | Never commit keys |
| Deploy | Streamlit Community Cloud | Free, one click |

---

## 3. Project layout

```
quoteshop/
  app.py                 # Streamlit UI (upload -> review -> price -> quote)
  quoteshop/
    __init__.py
    config.py            # model name, paths, constants
    schema.py            # Pydantic models: PartSpec, Feature, Tolerance, QuoteLine, ShopSettings
    extract.py           # calls the LLM, returns PartSpec
    pricing.py           # pure functions, no I/O, fully unit tested
    quote_pdf.py         # builds the quote PDF
    settings_store.py    # load/save shop settings JSON
  prompts/
    extract_system.md    # system prompt for extraction
  fixtures/
    make_sample_drawings.py   # generates synthetic test drawings with reportlab
    sample_bracket.pdf        # generated
    sample_spec_bracket.json  # expected extraction for the sample (for mock mode)
  tests/
    test_pricing.py
    test_schema.py
    test_extract_mock.py
  settings.json          # created on first run from defaults
  quotes/                # saved quotes (gitignored)
  .env.example
  requirements.txt
  README.md
```

---

## 4. Data model (`schema.py`, Pydantic v2)

```python
class Tolerance(BaseModel):
    feature: str             # e.g. "bore Ø0.500"
    plus: float              # in drawing units
    minus: float

class Features(BaseModel):
    holes: int = 0
    threaded_holes: int = 0
    pockets: int = 0
    slots: int = 0
    chamfers_fillets: int = 0
    other: list[str] = []    # free text, e.g. "knurl", "engraving"

class PartSpec(BaseModel):
    part_name: str | None
    part_number: str | None
    revision: str | None
    units: Literal["in", "mm"]
    material: str | None              # as written on the drawing, e.g. "AL 6061-T6"
    material_key: str | None          # normalized key into settings.materials, e.g. "al_6061"
    stock_x: float | None             # overall envelope, drawing units
    stock_y: float | None
    stock_z: float | None
    quantity: int | None
    tolerances: list[Tolerance] = []
    tightest_tolerance: float | None  # smallest +/- value, drawing units
    features: Features
    surface_finish: str | None        # e.g. "125 Ra"
    finish_treatment: str | None      # e.g. "anodize clear", "black oxide"
    notes: list[str] = []
    uncertain_fields: list[str] = []  # field names the model was not sure about
```

Also define `ShopSettings`, `CostBreakdown` and `Quote` (see sections 6 and 7).

---

## 5. Extraction (`extract.py`)

- **Input:** file bytes and MIME type. PDFs go in as a `document` content block (base64, `application/pdf`); PNG and JPG go in as an `image` block.
- **Call:** one Messages API request with `output_config.format` set to the JSON schema of `PartSpec` (structured outputs), so the reply is guaranteed to be JSON matching the schema.
- **Parse:** validate the JSON reply with `PartSpec.model_validate_json`. If validation fails, retry once, passing the error back to the model. If it still fails, raise a clear error the UI can show.
- **Mock mode:** if `QUOTESHOP_MOCK=1` or no API key is set, return `fixtures/sample_spec_bracket.json` instead of calling the API. Everything else must work in mock mode, so the UI and pricing can be built and tested with no key.
- **Never** let the extraction step return prices.

**System prompt (`prompts/extract_system.md`), key rules:**

- You are reading a mechanical engineering drawing for a machine shop estimator.
- Report only what is on the drawing. If something isn't shown, use `null`. Don't guess.
- Detect units from the title block or dimensions. Report all numbers in the drawing's units.
- The stock envelope is the overall part size (length × width × height).
- Read the title block for material, part number, revision and quantity.
- Count features by type. Count threaded holes separately from plain holes.
- List every toleranced dimension. Set `tightest_tolerance` to the smallest +/- value. If the drawing only has a general tolerance block (e.g. ".XXX ±.005"), use that.
- Map the material to one of these keys if you can: `al_6061`, `al_7075`, `ss_304`, `ss_316`, `steel_1018`, `steel_4140`, `brass_360`, `delrin`, `titanium_6al4v`. Otherwise use `null` and copy the raw text into `material`.
- Put every field name you are unsure about in `uncertain_fields`.

---

## 6. Pricing (`pricing.py`)

Pure functions only, no I/O. Every number comes from `ShopSettings` or `PartSpec`. Convert to inches internally.

**Default `settings.json`.** These are placeholder numbers. Label them as editable in the UI and tell the user to change them to the shop's real numbers.

```json
{
  "shop_name": "Your Shop Name",
  "hourly_rate": 95.0,
  "setup_minutes_default": 45,
  "markup_pct": 20,
  "stock_allowance_in": 0.125,
  "minimum_order": 150.0,
  "quote_valid_days": 30,
  "lead_time_text": "2-3 weeks ARO",
  "materials": {
    "al_6061":       {"label": "Aluminum 6061", "density_lb_in3": 0.098, "price_per_lb": 4.50, "mrr_in3_min": 2.0},
    "al_7075":       {"label": "Aluminum 7075", "density_lb_in3": 0.101, "price_per_lb": 7.00, "mrr_in3_min": 1.8},
    "ss_304":        {"label": "Stainless 304", "density_lb_in3": 0.289, "price_per_lb": 5.00, "mrr_in3_min": 0.4},
    "ss_316":        {"label": "Stainless 316", "density_lb_in3": 0.289, "price_per_lb": 6.50, "mrr_in3_min": 0.35},
    "steel_1018":    {"label": "Steel 1018", "density_lb_in3": 0.284, "price_per_lb": 1.50, "mrr_in3_min": 0.8},
    "steel_4140":    {"label": "Steel 4140", "density_lb_in3": 0.284, "price_per_lb": 2.50, "mrr_in3_min": 0.6},
    "brass_360":     {"label": "Brass 360", "density_lb_in3": 0.307, "price_per_lb": 6.00, "mrr_in3_min": 2.5},
    "delrin":        {"label": "Delrin (acetal)", "density_lb_in3": 0.051, "price_per_lb": 6.00, "mrr_in3_min": 3.0},
    "titanium_6al4v":{"label": "Titanium 6Al-4V", "density_lb_in3": 0.160, "price_per_lb": 30.0, "mrr_in3_min": 0.2}
  },
  "feature_minutes": {"holes": 1.0, "threaded_holes": 2.0, "pockets": 6.0, "slots": 4.0, "chamfers_fillets": 0.5, "other_each": 5.0},
  "removal_fraction": 0.4,
  "tolerance_multipliers": [
    {"max_tol_in": 0.0005, "multiplier": 1.5},
    {"max_tol_in": 0.001,  "multiplier": 1.3},
    {"max_tol_in": 0.005,  "multiplier": 1.1}
  ],
  "finish_adders_per_part": {"anodize": 8.0, "black oxide": 4.0, "powder coat": 12.0, "passivate": 3.0},
  "quantity_breaks": [1, 10, 25, 100]
}
```

**Per-part formulas** (in inches; mm specs are converted by dividing by 25.4):

```
stock_volume   = (x + 2a)(y + 2a)(z + 2a)            # a = stock_allowance_in
material_cost  = stock_volume * density * price_per_lb
removed_volume = stock_volume * removal_fraction
rough_minutes  = removed_volume / mrr_in3_min
feature_minutes= sum(count * feature_minutes[type]) + len(other) * other_each
cycle_minutes  = (rough_minutes + feature_minutes) * tolerance_multiplier
machine_cost   = cycle_minutes / 60 * hourly_rate
finish_cost    = matching finish_adders_per_part (case-insensitive substring match), else 0
setup_cost     = setup_minutes_default / 60 * hourly_rate     # once per order
```

**For each quantity Q** in `quantity_breaks` (plus the drawing's quantity if it isn't already in the list):

```
unit_cost  = material_cost + machine_cost + finish_cost + setup_cost / Q
unit_price = unit_cost * (1 + markup_pct / 100)
total      = max(unit_price * Q, minimum_order)
```

**Rules:**
- `tolerance_multiplier`: the first rule whose `max_tol_in` >= tightest tolerance (in inches). If none match, or the tolerance is null, use 1.0.
- Return a `CostBreakdown` with every intermediate value, so the UI can show "how we got this number."
- If a required input is missing (no material key, no stock size), don't price. Return a list of missing fields for the UI to ask about.
- Round money to cents only at display time.

---

## 7. Quote output (`quote_pdf.py`)

The quote PDF contains:
- Shop name, quote number (`Q-YYYYMMDD-###`), date, valid-until date.
- Customer name and email (entered in the UI).
- Part name, number and revision; material; key specs.
- A table with one row per quantity break: quantity, unit price, extended total.
- Lead time and finish/treatment.
- The footer line: "Estimate based on drawing review. Final price subject to confirmation of material and tolerances."

Also generate a plain-text email body the user can copy.

Save each quote as `quotes/<quote_number>.json` (spec, settings snapshot, breakdown).

---

## 8. UI (`app.py`, Streamlit)

**Sidebar:** shop settings (hourly rate, markup, setup minutes, minimum order, lead time, and an editable materials table). Save button writes `settings.json`.

**Main page, three steps:**
1. **Upload:** file uploader (pdf, png, jpg). Show a preview (first page of the PDF as an image if easy, otherwise the filename). "Extract specs" button with a spinner.
2. **Review:** editable form for every `PartSpec` field. Highlight fields in `uncertain_fields` with a warning icon. Material is a dropdown of `material_key`s showing the raw drawing text next to it. If pricing reports missing fields, show them at the top in red.
3. **Quote:** the price table by quantity, plus an expandable "How we calculated this" panel showing the `CostBreakdown`. Customer name/email inputs, a "Download quote PDF" button, and an email text box with a copy button.

Keep it clean and simple. No auth for the MVP.

---

## 9. Milestones

Do these in order. Each one must end with passing tests and a commit.

- **M1: Skeleton and pricing.** Project layout, `schema.py`, `settings_store.py`, `pricing.py` with defaults, and `tests/test_pricing.py`. Cover at least: aluminum vs stainless (stainless costs more), the tolerance multiplier tiers, setup amortizing over quantity, the minimum order floor, mm-to-inch conversion, and missing-field handling. *Done when* `pytest` passes.
- **M2: Fixtures and mock extraction.** Write `fixtures/make_sample_drawings.py`, which uses reportlab to draw 2 or 3 simple fake drawings (a bracket, a round spacer, a plate with a tapped-hole pattern) with a title block, dimensions, tolerances and a material callout. Write the matching expected JSON files and `extract.py` with mock mode. *Done when* mock extraction returns a valid `PartSpec`.
- **M3: Streamlit UI end to end in mock mode.** Upload, review form, price table and breakdown. *Done when* `QUOTESHOP_MOCK=1 streamlit run app.py` works end to end.
- **M4: Real extraction.** Wire up the Anthropic API with structured outputs, the retry, and the system prompt. Test against the 3 sample drawings and note any field errors in `README.md`. *Done when* real extraction gets material, units, stock size and quantity right on all 3 samples.
- **M5: Quote PDF, saving and deploy notes.** `quote_pdf.py`, the email text, saving to `quotes/`, and a README section on deploying to Streamlit Community Cloud with the API key in secrets. *Done when* the downloaded PDF opens and looks professional.

---

## 10. Out of scope for the MVP (don't build yet)

Login and accounts, multi-user, a database, STEP/CAD file parsing, multi-part assemblies, CRM integrations, payments, and emailing directly from the app.

**Privacy note:** customer drawings can be confidential. Don't log file contents. Keep uploads in memory only. Store only the extracted spec and the quote.

---

## 11. Stretch ideas (after M5)

1. Accept STEP files and compute the stock envelope from the geometry.
2. "Similar past quotes": find saved quotes with a similar material and size.
3. Let the shop correct the AI's feature counts and use those corrections to tune `feature_minutes`.
4. Batch upload: quote a whole RFQ package of drawings at once.
5. Evaluation script: run extraction over all fixtures and report per-field accuracy.

---

## 12. README must include

A one-paragraph pitch, a screenshot or GIF, how to run it (with and without an API key), how the pricing works, known limitations, and the stretch roadmap.
