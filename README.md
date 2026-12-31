# QuoteShop

**Draft CNC machining quotes from an engineering drawing in under a minute.** Small job shops still quote by hand, often 30 to 60 minutes per part. With QuoteShop, the estimator uploads a drawing (PDF, PNG or JPG). An AI reads the material, dimensions, tolerances, features and quantity, the estimator checks and fixes those specs in a form, and a transparent pricing engine turns them into a price for each quantity using the shop's own rates. The AI never sets a price: every dollar traces back to a formula and a setting the shop controls. One click then produces a professional quote PDF and an email ready to paste.

![Example quote PDF](docs/quote_example.png)

> _Add a screenshot or GIF of the app here: run it, go through upload → review → quote, and save it as `docs/app.png` or `docs/app.gif`._

## Run it

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

**Without an API key (mock mode).** Everything works except reading the drawing: extraction always returns the sample bracket's specs.

```bash
QUOTESHOP_MOCK=1 streamlit run app.py
```

**With an API key.** Real extraction:

```bash
cp .env.example .env    # set one key, and QUOTESHOP_MOCK=0
streamlit run app.py
```

| Key | Model | Cost |
|---|---|---|
| `GEMINI_API_KEY` ([aistudio.google.com](https://aistudio.google.com/apikey)) | `gemini-3.6-flash`, then `gemini-3.5-flash-lite` | Free tier with usage limits (20 requests a day on the first model). **Google may use free-tier uploads to improve its products, so don't upload confidential drawings.** |
| `ANTHROPIC_API_KEY` ([console.anthropic.com](https://console.anthropic.com)) | `claude-sonnet-5-5` | Prepaid, a few cents per drawing |

If both are set, Anthropic is used.

**Using the app**

1. **Upload** a drawing, or click *Use the sample bracket*, then click **Extract specs**.
2. **Review** the specs. Fields the AI was unsure about have a ⚠️. If the material or a stock dimension is missing, a red banner lists what to fill in.
3. **Quote:** prices by quantity update as you edit. *How we calculated this* shows every step.
4. **Send:** enter the customer and click **Create quote**. The quote gets a number (`Q-YYYYMMDD-###`) and is saved to `quotes/<number>.json` (spec, settings snapshot and breakdown). Then download the PDF and copy the email text.

The sidebar holds the shop settings: hourly rate, markup, setup time, minimum order, lead time, the materials table and a light/dark theme. Settings start blank with gray example values, and prices use those examples until you enter your own. Prices use whatever is on screen, and **Save settings** writes `settings.json`, which is gitignored. **Enter your shop's real numbers before sending quotes.** Type materials into the table, or upload a CSV or Excel file with name, price per lb, density (lb/in³) and removal rate (in³/min) columns; a template is in the app. Feature times, tolerance tiers, finish adders and quantity breaks are edited directly in `settings.json`.

**Tests:** `pytest` (195 tests: pricing, materials import, schema, mock and simulated-API extraction (Anthropic and Gemini), quote PDF and email, and the Streamlit UI driven headlessly).

## How the pricing works

All math lives in `quoteshop/pricing.py`: pure functions with no I/O. Every number comes from the settings or the reviewed spec. Specs in mm are converted to inches.

```
stock_volume    = (x + 2a)(y + 2a)(z + 2a)            a = stock_allowance_in
material_cost   = stock_volume × density × price_per_lb
rough_minutes   = stock_volume × removal_fraction ÷ mrr_in3_min
feature_minutes = Σ count × feature_minutes[type]  (+ other_each per "other" feature)
cycle_minutes   = (rough + feature) × tolerance_multiplier
machine_cost    = cycle_minutes ÷ 60 × hourly_rate
finish_cost     = sum of every finish adder whose name appears in the finish/treatment text
setup_cost      = setup_minutes ÷ 60 × hourly_rate     (once per order)

per quantity Q:
unit_cost  = material + machine + finish + setup ÷ Q
unit_price = unit_cost × (1 + markup%)
total      = max(unit_price × Q, minimum_order)
```

- **Tolerance multiplier:** the tightest tier whose `max_tol_in` is at least the part's tightest tolerance. If no tier matches, or the tolerance is unknown, it's 1.0.
- **Minimum order:** when the floor applies, the unit price is raised to `total ÷ Q` and the line is marked.
- **Rounding:** money is rounded only for display. Customer-facing unit prices are rounded to the cent, and the extended total is that unit price × quantity, so every line multiplies out exactly. When the minimum applies, the unit price is rounded up so the total never falls below the minimum.
- **Missing inputs:** with no material or no stock size, nothing is priced, and the UI lists what's missing.

## How extraction works

With an Anthropic key, `quoteshop/extract.py` sends the drawing to `claude-sonnet-5-5` in one request. With only a Gemini key, `quoteshop/gemini.py` does the same with `gemini-3.6-flash`. If that is busy, slow or out of free requests, it switches to `gemini-3.5-flash-lite` and then `gemini-3.1-flash-lite`, and marks the size as unsure because those misread it more often. Both use the same prompt, schema, validation and retry. The Anthropic path uses **structured outputs**: `output_config.format` is set to the `PartSpec` JSON schema, so the reply is always JSON in that shape. The system prompt is in `prompts/extract_system.md`, and the shop's material keys are filled into it.

- **Validation and retry:** the reply is checked with Pydantic. If it fails, or the reply was cut off, the error goes back to the model for one more try. If that also fails, the UI shows a clear error and you can enter the specs by hand.
- **Refusals (Anthropic):** server-side fallback (`fallbacks: "default"`) passes a declined request to another model.
- **Privacy:** uploads stay in memory and are never logged or saved. Only the reviewed spec and the quote are stored.

**Accuracy on the samples.** Run `python fixtures/check_real_extraction.py`. It needs an API key. It extracts the three sample drawings and checks material, units, stock size and quantity against the expected specs.

| Sample | Required fields | Other field differences |
|---|---|---|
| bracket | Correct | None |
| spacer | Correct | None |
| plate | Correct | Counted the corner chamfers twice in 1 of 6 runs |

Results are for `gemini-3.5-flash-lite`, 2 to 6 runs each on 2026-12-30. Differences in capitalization are left out. The Anthropic path hasn't been run on live drawings yet.

**Harder made-up drawings.** `python fixtures/hard_drawings.py` grades ten more: turned parts, a bolt circle, missing or unlisted values, sizes that must be added up, a phone photo and a sketch. On 2026-12-31 `gemini-3.5-flash-lite` got 17 of 19 reads fully right.

**Real drawings.** Six public LIGO part drawings (D1200537, D070048, D020522, D050351, D1201414, D040007), checked by eye on 2026-12-31, one or two reads each:

| Model | Overall size right |
|---|---|
| `gemini-3.5-flash-lite` | 3 of 6 (4 of 6 with more thinking) |
| `gemini-3.6-flash` | 6 of 6 |

**More real drawings.** Fourteen more public drawings from six sources (makeitfrommetal.com, Oak Ridge National Laboratory, LIGO, OpenPocket, RoboParty and ShapeOko), run on 2026-12-31: aluminum, steel, stainless, brass and copper, inches and millimeters, milled and turned. Two have no sizes on them, so the right answer there is a blank.

| Model | Drawings read | Overall size right |
|---|---|---|
| `gemini-3.6-flash` | 7 (the free limit of 20 a day ran out) | 6 |
| `gemini-3.5-flash-lite` | 14 | 13 |

The two misses were a stud left out of the height and a round part measured across its flats. The prompt now covers both. That was retested on `gemini-3.5-flash-lite` only. "Stainless" or "steel" with no grade is left for the person to choose.

**Prices haven't been checked against real quotes for these parts.** Feature minutes are flat, so parts with many tiny features probably come out too high, especially at 100 or more.

## Sample drawings

`fixtures/make_sample_drawings.py` draws three fake drawings with reportlab, each with a title block, dimensions, tolerances and a material callout. Each has a matching `sample_spec_<name>.json` with the expected extraction.

| File | Part | Material | Units |
|---|---|---|---|
| `sample_bracket.pdf` | Mounting bracket with a pocket, bore and tapped holes | AL 6061-T6 | in |
| `sample_spacer.pdf` | Round spacer | SS 304 | mm |
| `sample_plate.pdf` | Plate with an 8× tapped-hole pattern and dowel holes | CRS 1018 | in |

To regenerate them, run `python fixtures/make_sample_drawings.py`. The output is reproducible, and a test checks it matches the committed files.

## Deploy to Streamlit Community Cloud

Streamlit Cloud installs only `requirements.txt`, so add `streamlit>=1.69` to it first. It is left out because it
makes the web app too big for Vercel.

1. Push this repo to GitHub. A private repo works. `.env`, `settings.json` and `quotes/` are gitignored, so no key or shop data is pushed.
2. Go to [share.streamlit.io](https://share.streamlit.io), click **Create app**, and choose the repo, branch `main` and main file `app.py`.
3. Under **Advanced settings**, pick **Python 3.11** and paste into **Secrets**:
   ```toml
   GEMINI_API_KEY = "..."    # or ANTHROPIC_API_KEY
   ```
   The app copies this secret into the environment at startup. To demo without a key, leave the secret out: with no key the app runs in mock mode.
4. Click **Deploy**.

**Before sharing the link:**
- **Restrict who can open it.** There's no login, so anyone who can open the app can use up your API credits or free quota. In the app's sharing settings on Streamlit Cloud, make it private and invite only the people who should use it.
- **Saved files don't last.** Community Cloud storage is wiped on restarts and redeploys, so `settings.json` and `quotes/` reset there. Download the PDFs you send, and put your real rates in `quoteshop/settings_store.py` (`DEFAULT_SETTINGS`) so they survive. Lasting storage would need a database, which is out of scope for the MVP.
- **Spend limit (optional):** set a monthly limit in the Anthropic Console under **Settings → Limits**.

## Known limitations

- **One part per drawing.** No assemblies, multi-sheet RFQ packages or STEP/CAD files.
- **Simple pricing model.** It's an estimate from the stock envelope, a fixed removal fraction and per-feature minutes. It doesn't model setups per operation, fixturing, 5-axis work, outside processing beyond flat finish adders, or material minimums. Treat the output as a draft for an estimator to check.
- **Accuracy is only checked on a small set.** See "Real drawings" above. Real scans and photos will be harder, so check every field, especially the size and feature counts.
- **No preview for PDF uploads.** The app shows the filename and size, not a picture of the first page.
- **No accounts and no shared storage.** Settings and quotes are local files, and the app has no login, so anyone who can open it can use it.
- **Some settings are file-only.** Feature times, tolerance tiers, finish adders and quantity breaks are edited in `settings.json`, not the UI.

## Roadmap (after the MVP)

1. Accept STEP files and compute the stock envelope from the geometry.
2. "Similar past quotes": find saved quotes with a similar material and size.
3. Let the shop correct the AI's feature counts and use those corrections to tune `feature_minutes`.
4. Batch upload: quote a whole RFQ package of drawings at once.
5. Evaluation script: run extraction over all fixtures and report per-field accuracy (`fixtures/check_real_extraction.py` is a start).

## Project layout

```
app.py                      Streamlit UI (upload -> review -> price -> quote)
quoteshop/
  config.py                 model name, paths, mock-mode switch
  schema.py                 Pydantic models: PartSpec, ShopSettings, CostBreakdown, Quote, ...
  extract.py                drawing -> PartSpec (Anthropic API, Gemini or mock)
  gemini.py                 Gemini backend
  errors.py                 shared error type
  pricing.py                pure pricing functions + display rounding
  materials.py              materials table checks and CSV/Excel import
  quote_pdf.py              quote PDF and email text
  quote_store.py            quote numbering and saving to quotes/
  settings_store.py         default settings, load/save settings.json
prompts/extract_system.md   extraction system prompt
fixtures/                   sample drawings, expected specs, generator, accuracy check
tests/                      pytest suite
```

## New web app (in progress)

`web/` is a Next.js version of the screens. It calls `quoteshop/api.py`, a small FastAPI
layer over the same extraction, pricing and PDF code as the Streamlit app, and it has the same
shop settings.

```
.venv/bin/pip install -r requirements-dev.txt   # or: uv pip install -r requirements-dev.txt
(cd web && npm install)
./dev.sh                                    # then open http://localhost:3001
```

There are no accounts. Shop settings and past quotes are saved in each visitor's own browser
(`web/lib/storage.ts`), and the API stores only today's upload counts. `dev.sh` starts new browsers with this computer's
`settings.json` and `quotes/`. A version with logins, shared shops and invites (Supabase) is on the
`web-app` branch.

Anyone with the link can use it, so `quoteshop/limits.py` caps how many drawings are read each day:
20 per visitor (by internet address) and 200 in total. Change them in `.env`.

### Hosting on Vercel

`vercel.json` runs the web app and the API as one project. Add `GEMINI_API_KEY` to the project's
environment variables; without it the site runs in sample mode. On Vercel the daily caps are only
approximate, because the counts are in a temporary file. Before switching to a paid AI key, move them
to a shared database and set a spending limit on the key. On any other host, set
`QUOTESHOP_TRUSTED_PROXIES` to match it; until then all visitors share one count.
