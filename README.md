# QuoteShop

Draft CNC machining quotes from an engineering drawing in under a minute. An AI reads the drawing, the shop owner checks the specs, and a transparent, deterministic pricing engine does the math using the shop's own rates.

> Work in progress. See `SPEC.md` for the full plan. Done so far: M1 (pricing engine), M2 (sample drawings and mock extraction), M3 (Streamlit UI, mock mode), and M4 code (real extraction, tested against a simulated API; the live accuracy check is still to run).

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add ANTHROPIC_API_KEY for real extraction; optional
pytest
```

## Run the app

```bash
QUOTESHOP_MOCK=1 streamlit run app.py
```

1. **Upload** a drawing, or click *Use the sample bracket*, then click **Extract specs**.
2. **Review** the extracted specs. Fields the AI was unsure about have a ⚠️. If the material or a stock dimension is missing, a red banner lists what to fill in.
3. **Quote:** prices by quantity update as you edit. Open *How we calculated this* to see every step.

The sidebar holds the shop settings. Prices use whatever is on screen, and **Save settings** writes them to `settings.json`. That file is created from the defaults on first run and is gitignored, since it holds your shop's own rates.

## How extraction works

`quoteshop/extract.py` sends the drawing (a PDF as a `document` block, or an image as an `image` block) to `claude-sonnet-5-5` in a single request. It uses **structured outputs**: `output_config.format` is set to the `PartSpec` JSON schema, so the reply is always JSON in that shape. The system prompt is in `prompts/extract_system.md`, and the shop's current material keys are filled into it.

- **Validation:** the reply is checked with Pydantic. If that fails, or the reply was cut off, the error goes back to the model and it gets one more try. If the second try also fails, the UI shows a clear error and you can enter the specs by hand.
- **Refusals:** the request uses server-side fallback (`fallbacks: "default"`), so if the model declines, another model takes over. If every model declines, the UI says so.
- **Privacy:** API errors become plain-English messages, and file contents are never logged.

**Accuracy on the samples.** Run `python fixtures/check_real_extraction.py`. It needs an API key and costs a few cents. It extracts all three sample drawings and checks material, units, stock size and quantity against the expected specs.

| Sample | Required fields | Other field differences |
|---|---|---|
| bracket | _not run yet_ | |
| spacer | _not run yet_ | |
| plate | _not run yet_ | |

## Sample drawings and mock mode

`fixtures/make_sample_drawings.py` draws three fake drawings with reportlab, each with a title block, dimensions, tolerances and a material callout:

| File | Part | Material | Units |
|---|---|---|---|
| `sample_bracket.pdf` | Mounting bracket with a pocket, bore and tapped holes | AL 6061-T6 | in |
| `sample_spacer.pdf` | Round spacer | SS 304 | mm |
| `sample_plate.pdf` | Plate with an 8× tapped-hole pattern and dowel holes | CRS 1018 | in |

Each one has a matching `sample_spec_<name>.json` with the extraction we expect. To regenerate them, run `python fixtures/make_sample_drawings.py`. The output is reproducible, and a test checks it matches the committed files.

**Mock mode:** if `QUOTESHOP_MOCK=1` is set, or there's no `ANTHROPIC_API_KEY`, `extract()` returns `sample_spec_bracket.json` without calling the API.

## How pricing works

All math lives in `quoteshop/pricing.py` (pure functions, no I/O). Every number comes from `settings.json` (created from placeholder defaults on first run; replace them with your shop's real numbers) or from the part spec. Specs in mm are converted to inches.

```
stock_volume   = (x + 2a)(y + 2a)(z + 2a)          a = stock_allowance_in
material_cost  = stock_volume × density × price_per_lb
rough_minutes  = stock_volume × removal_fraction ÷ mrr_in3_min
feature_minutes= Σ count × feature_minutes[type]  (+ other_each per "other" feature)
cycle_minutes  = (rough + feature) × tolerance_multiplier
machine_cost   = cycle_minutes ÷ 60 × hourly_rate
finish_cost    = sum of every finish adder whose name appears in the finish/treatment text
setup_cost     = setup_minutes ÷ 60 × hourly_rate   (once per order)

per quantity Q:
unit_cost  = material + machine + finish + setup ÷ Q
unit_price = unit_cost × (1 + markup%)
total      = max(unit_price × Q, minimum_order)
```

- **Tolerance multiplier:** the tightest tier whose `max_tol_in` is at least the part's tightest tolerance. If no tier matches, or the tolerance is unknown, it's 1.0.
- **Minimum order:** when the floor kicks in, the unit price is raised to `total ÷ Q` so the quote multiplies out, and the line is flagged `minimum_applied`.
- **Missing inputs:** if the material key or any stock dimension is missing, nothing is priced. The engine returns the list of missing fields instead.
- Money is rounded only for display.
