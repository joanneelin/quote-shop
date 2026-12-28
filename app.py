"""QuoteShop Streamlit UI: upload -> review -> price -> quote."""

import hashlib
import os

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from quoteshop import config
from quoteshop.extract import ExtractionError, extract, mime_for_filename
from quoteshop.materials import (
    COLUMNS, NUMBERS, TEMPLATE_CSV, materials_to_rows, read_materials_file, rows_to_materials,
)
from quoteshop.pricing import FEATURE_TYPES, price_part, price_rows
from quoteshop.quote_pdf import build_quote_pdf, plain_number, quote_email
from quoteshop.quote_store import create_quote
from quoteshop.schema import CostBreakdown, Features, Material, PartSpec, ShopSettings, Tolerance
from quoteshop.settings_store import (
    DEFAULT_SETTINGS, PLACEHOLDER_FIELDS, default_settings, load_settings, save_settings,
)

st.set_page_config(page_title="QuoteShop", page_icon="🛠️", layout="wide")

# On Streamlit Community Cloud the key lives in secrets; expose it to the SDK.
try:
    for _key in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        if _key in st.secrets and not os.getenv(_key):
            os.environ[_key] = st.secrets[_key]
except FileNotFoundError:
    pass  # no secrets file locally; .env is used instead

SAMPLE_PATH = config.FIXTURES_DIR / "sample_bracket.pdf"

FIELD_LABELS = {
    "part_name": "Part name",
    "part_number": "Part number",
    "revision": "Revision",
    "units": "Units",
    "material": "Material (as on drawing)",
    "material_key": "Material",
    "stock_x": "Length (X)",
    "stock_y": "Width (Y)",
    "stock_z": "Height (Z)",
    "quantity": "Drawing quantity",
    "tolerances": "Toleranced dimensions",
    "tightest_tolerance": "Tightest tolerance (±)",
    "features": "Features",
    "surface_finish": "Surface finish",
    "finish_treatment": "Finish / treatment",
    "notes": "Notes",
}
FEATURE_LABELS = {
    "holes": "Plain holes",
    "threaded_holes": "Threaded holes",
    "pockets": "Pockets",
    "slots": "Slots",
    "chamfers_fillets": "Chamfers / fillets",
}


def money(x: float) -> str:
    return f"${x:,.2f}"


# ------------------------------------------------------------------ sidebar


THEMES = {"system": "System", "light": "Light", "dark": "Dark"}


def change_theme() -> None:
    """Theme applies and saves right away; other unsaved edits stay unsaved."""
    ss = st.session_state
    ss.saved_settings = ss.saved_settings.model_copy(update={"theme": ss.theme_choice or "system"})
    if not ss.get("settings_error"):  # don't overwrite an unreadable file just for the theme
        save_settings(ss.saved_settings)


def apply_theme(theme: str) -> None:
    """Streamlit has no per-visitor theme call, so this sets it for the whole running app."""
    base = None if theme == "system" else theme
    if st.get_option("theme.base") != base:
        st.config.set_option("theme.base", base)
        st.rerun()  # the browser picks the theme up at the start of a run


def setting_key(field: str) -> str:
    """New widgets after each save, so a cleared box can't bring back its old value."""
    return f"set_{field}_{st.session_state.get('save_count', 0)}"


def text_setting(title: str, field: str, saved: ShopSettings) -> str | None:
    value = getattr(saved, field) if field in saved.customized else ""
    return st.sidebar.text_input(title, value, placeholder=DEFAULT_SETTINGS[field], key=setting_key(field)).strip() or None


def number_setting(title: str, field: str, saved: ShopSettings, step: float) -> float | None:
    key = setting_key(field)
    # Seeded through session state: a number box created with a value can't be cleared.
    if field in saved.customized and key not in st.session_state:
        st.session_state[key] = float(getattr(saved, field))
    return st.sidebar.number_input(
        title, min_value=0.0, value=None, step=step, placeholder=f"{DEFAULT_SETTINGS[field]:.2f}", key=key
    )


def import_materials(widget_key: str) -> None:
    ss = st.session_state
    upload = ss.get(widget_key)
    if upload is None:
        return
    materials, problems = read_materials_file(upload.name, upload.getvalue())
    ss.materials_import = (upload.name, len(materials), problems)
    if materials:
        ss.materials_draft = materials
    ss.materials_version = ss.get("materials_version", 0) + 1  # fresh table and upload box


def materials_setting(saved: ShopSettings) -> tuple[dict[str, Material], list[str]]:
    """The shop's own materials (empty while it still uses the examples) and any row problems."""
    ss = st.session_state
    sb = st.sidebar
    version = ss.get("materials_version", 0)
    columns = {
        "label": st.column_config.TextColumn("Name"),
        "price_per_lb": st.column_config.NumberColumn("$/lb", format="%.2f", min_value=0.0),
        "density_lb_in3": st.column_config.NumberColumn("lb/in³", format="%.3f", min_value=0.0),
        "mrr_in3_min": st.column_config.NumberColumn("in³/min", format="%.2f", min_value=0.0, help="Material removal rate"),
        "key": st.column_config.TextColumn("Key", help="Short ID. Filled in from the name if left blank."),
    }

    sb.subheader("Materials")
    own = ss.get("materials_draft") or (saved.materials if "materials" in saved.customized else {})
    examples = sb.empty()

    df = pd.DataFrame(materials_to_rows(own), columns=COLUMNS)
    df = df.astype({c: "float64" if c in NUMBERS else "object" for c in COLUMNS})
    edited = sb.data_editor(
        df, key=f"materials_editor_{version}", num_rows="dynamic", hide_index=True, column_config=columns, placeholder=""
    )
    materials, problems = rows_to_materials(edited.to_dict("records"))
    if problems:
        sb.warning("Finish these rows to use and save them:\n" + "\n".join(f"- {p}" for p in problems))

    if not materials:
        with examples.container():
            st.caption("Examples, used until you add your own below:")
            rows = pd.DataFrame(materials_to_rows(default_settings().materials), columns=COLUMNS)
            st.dataframe(rows.style.set_properties(color="#9a9a9a"), hide_index=True, column_config=columns)

    with sb.expander("Upload a spreadsheet instead"):
        st.caption("CSV or Excel (.xlsx). This replaces the materials in the table.")
        upload_key = f"materials_file_{version}"
        st.file_uploader(
            "Materials file", type=["csv", "xlsx"], key=upload_key, on_change=import_materials, args=(upload_key,)
        )
        st.download_button("Download template", TEMPLATE_CSV, "materials_template.csv", "text/csv", on_click="ignore")
    if "materials_import" in ss:
        name, count, import_problems = ss.materials_import
        if count:
            sb.success(f"Loaded {count} material{'s' if count != 1 else ''} from {name}. Check them, then save.")
        if import_problems:
            shown = [f"- {p}" for p in import_problems[:10]]
            if len(import_problems) > 10:
                shown.append(f"- …and {len(import_problems) - 10} more")
            sb.error(("Some rows were skipped:\n" if count else "Nothing was loaded:\n") + "\n".join(shown))
    return materials, problems


def sidebar_settings() -> ShopSettings:
    """Shop settings. Prices use the values on screen; Save writes settings.json."""
    ss = st.session_state
    sb = st.sidebar
    if "saved_settings" not in ss:
        try:
            ss.saved_settings = load_settings()
        except (ValidationError, ValueError) as e:
            ss.saved_settings = default_settings()
            ss.settings_error = f"`settings.json` couldn't be read, so the defaults are in use. Saving will overwrite it. ({e.__class__.__name__})"
    saved: ShopSettings = ss.saved_settings
    apply_theme(saved.theme)

    # Light enough to read as an example in both themes.
    st.html("<style>[data-testid='stSidebar'] input::placeholder{color:#9a9a9a !important;"
            "-webkit-text-fill-color:#9a9a9a !important;opacity:1}</style>")
    sb.header("Shop settings")
    if ss.get("settings_error"):
        sb.error(ss.settings_error)
    if ss.pop("settings_saved", False):
        sb.success("Saved to settings.json")

    sb.segmented_control(
        "Appearance", list(THEMES), default=saved.theme, format_func=THEMES.get, key="theme_choice",
        required=True, on_change=change_theme,
    )

    entered = {
        "shop_name": text_setting("Shop name", "shop_name", saved),
        "hourly_rate": number_setting("Hourly rate ($/hr)", "hourly_rate", saved, step=5.0),
        "markup_pct": number_setting("Markup (%)", "markup_pct", saved, step=1.0),
        "setup_minutes_default": number_setting("Setup time (minutes per order)", "setup_minutes_default", saved, step=5.0),
        "minimum_order": number_setting("Minimum order ($)", "minimum_order", saved, step=10.0),
        "lead_time_text": text_setting("Lead time", "lead_time_text", saved),
    }
    materials, problems = materials_setting(saved)
    entered["materials"] = materials or None
    sb.caption("Feature times, tolerance tiers, finish adders and quantity breaks are in `settings.json`.")

    # Anything left blank keeps using its example value.
    defaults = default_settings()
    current = saved.model_copy(
        update={f: getattr(defaults, f) if v is None else v for f, v in entered.items()}
        | {"customized": [f for f, v in entered.items() if v is not None]}
    )

    if current != saved:
        sb.caption("✏️ Unsaved changes. The prices on the page already use them.")
    if sb.button("Save settings", type="primary", key="save_settings", disabled=bool(problems)):
        save_settings(current)
        ss.saved_settings = current
        ss.materials_version = ss.get("materials_version", 0) + 1
        ss.save_count = ss.get("save_count", 0) + 1
        ss.settings_saved = True
        for name in ("settings_error", "materials_draft", "materials_import"):
            ss.pop(name, None)
        st.rerun()
    return current


# ------------------------------------------------------------------- upload


def upload_step() -> tuple[str, bytes] | None:
    st.header("1. Upload a drawing")
    uploaded = st.file_uploader("Part drawing (PDF, PNG or JPG)", type=["pdf", "png", "jpg", "jpeg"], key="drawing")
    if uploaded is None and st.button("No drawing handy? Use the sample bracket", key="use_sample"):
        st.session_state.sample_chosen = True

    if uploaded is not None:
        st.session_state.sample_chosen = False
        return uploaded.name, uploaded.getvalue()
    if st.session_state.get("sample_chosen"):
        return SAMPLE_PATH.name, SAMPLE_PATH.read_bytes()
    return None


def preview(name: str, data: bytes, mime: str) -> None:
    if mime.startswith("image/"):
        st.image(data, caption=name, width=480)
    else:
        st.markdown(f"📄 **{name}** · {len(data) / 1024:,.0f} KB")


# ------------------------------------------------------------------- review


def is_uncertain(field: str, uncertain: list[str]) -> bool:
    parent = field.split(".")[0]
    return any(u == field or u == parent or u.startswith(field + ".") for u in uncertain)


def label(field: str, uncertain: list[str], text: str | None = None) -> str:
    text = text or FIELD_LABELS[field]
    return f"⚠️ {text}" if is_uncertain(field, uncertain) else text


def _positive(x: float | None) -> float | None:
    return x if x is not None and x > 0 else None


def seed_values(spec: PartSpec) -> PartSpec:
    """Clamp out-of-range extracted values (e.g. quantity 0, negative counts)
    that number inputs with a minimum would reject."""
    counts = {t: max(0, getattr(spec.features, t)) for t in FEATURE_TYPES}
    return spec.model_copy(update={
        "quantity": spec.quantity if spec.quantity and spec.quantity >= 1 else None,
        "stock_x": _positive(spec.stock_x),
        "stock_y": _positive(spec.stock_y),
        "stock_z": _positive(spec.stock_z),
        "tightest_tolerance": abs(spec.tightest_tolerance) if spec.tightest_tolerance else None,
        "features": spec.features.model_copy(update=counts),
    })


def review_step(extracted: PartSpec, version: int, settings: ShopSettings, missing_box) -> PartSpec | None:
    """Editable form seeded from the extraction. Returns the spec as edited."""
    extracted = seed_values(extracted)
    unc = extracted.uncertain_fields
    k = lambda name: f"f_{name}_{version}"  # noqa: E731  new keys per extraction reset the form
    hint = "The AI wasn't sure about this. Check it against the drawing."
    h = lambda field: hint if is_uncertain(field, unc) else None  # noqa: E731

    if unc:
        names = ", ".join(FIELD_LABELS.get(f.split(".")[0], f) for f in unc)
        st.warning(f"⚠️ The AI was unsure about: **{names}**. Check these against the drawing.")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.subheader("Part")
        part_name = st.text_input(label("part_name", unc), extracted.part_name or "", key=k("part_name"), help=h("part_name"))
        part_number = st.text_input(label("part_number", unc), extracted.part_number or "", key=k("part_number"), help=h("part_number"))
        revision = st.text_input(label("revision", unc), extracted.revision or "", key=k("revision"), help=h("revision"))
        quantity = st.number_input(
            label("quantity", unc), min_value=1, value=extracted.quantity, step=1, key=k("quantity"), help=h("quantity")
        )

    with col2:
        st.subheader("Material and size")
        units = st.radio(
            label("units", unc), ["in", "mm"], index=["in", "mm"].index(extracted.units),
            horizontal=True, key=k("units"), help=h("units"),
        )
        options = [None, *settings.materials]
        mk = extracted.material_key if extracted.material_key in settings.materials else None
        material_key = st.selectbox(
            label("material_key", unc),
            options,
            index=options.index(mk),
            format_func=lambda key: "— choose a material —" if key is None else f"{settings.materials[key].label} ({key})",
            key=k("material_key"),
            help=h("material_key"),
        )
        material = st.text_input(label("material", unc), extracted.material or "", key=k("material"), help=h("material"))
        if extracted.material:
            if extracted.material_key in settings.materials:
                st.caption(f"Drawing says: **{extracted.material}**")
            else:
                st.caption(f"Drawing says: **{extracted.material}**, which isn't in your materials list. Pick the closest match.")
        dims = {}
        for field, val in (("stock_x", extracted.stock_x), ("stock_y", extracted.stock_y), ("stock_z", extracted.stock_z)):
            dims[field] = st.number_input(
                label(field, unc, f"{FIELD_LABELS[field]} ({units})"),
                min_value=0.0, value=val, step=0.125 if units == "in" else 1.0, format="%.3f",
                key=k(field), help=h(field),
            )

    with col3:
        st.subheader("Tolerance and finish")
        tightest = st.number_input(
            label("tightest_tolerance", unc, f"{FIELD_LABELS['tightest_tolerance']} ({units})"),
            min_value=0.0, value=extracted.tightest_tolerance, step=0.0005 if units == "in" else 0.01, format="%.4f",
            key=k("tightest_tolerance"), help=h("tightest_tolerance"),
        )
        surface_finish = st.text_input(
            label("surface_finish", unc), extracted.surface_finish or "", key=k("surface_finish"), help=h("surface_finish")
        )
        finish_treatment = st.text_input(
            label("finish_treatment", unc), extracted.finish_treatment or "", key=k("finish_treatment"),
            help=h("finish_treatment") or "Matched against the finish adders in settings (e.g. anodize, black oxide).",
        )

    st.subheader(label("features", unc))
    fcols = st.columns(len(FEATURE_TYPES))
    counts = {}
    for col, name in zip(fcols, FEATURE_TYPES):
        with col:
            counts[name] = st.number_input(
                label(f"features.{name}", unc, FEATURE_LABELS[name]),
                min_value=0, value=getattr(extracted.features, name), step=1,
                key=k(f"feat_{name}"), help=h(f"features.{name}"),
            )
    other = st.text_input(
        label("features.other", unc, "Other features (comma-separated)"),
        ", ".join(extracted.features.other), key=k("feat_other"), help=h("features.other"),
    )

    tcol, ncol = st.columns([3, 2])
    with tcol:
        st.markdown(f"**{label('tolerances', unc)}** ({units})")
        tol_df = pd.DataFrame(
            [t.model_dump() for t in extracted.tolerances], columns=["feature", "plus", "minus"]
        ).astype({"feature": "string", "plus": "float", "minus": "float"})
        tol_edit = st.data_editor(
            tol_df, num_rows="dynamic", hide_index=True, key=k("tolerances"), width="stretch",
            column_config={
                "feature": st.column_config.TextColumn("Feature"),
                "plus": st.column_config.NumberColumn("+", format="%.4f"),
                "minus": st.column_config.NumberColumn("−", format="%.4f"),
            },
        )
    with ncol:
        notes = st.text_area(label("notes", unc, "Notes (one per line)"), "\n".join(extracted.notes), key=k("notes"), height=150)

    tolerances = [
        Tolerance(feature=str(r["feature"]), plus=float(r["plus"]), minus=float(r["minus"]))
        for r in tol_edit.to_dict("records")
        if pd.notna(r["feature"]) and str(r["feature"]).strip() and pd.notna(r["plus"]) and pd.notna(r["minus"])
    ]

    try:
        return PartSpec(
            part_name=part_name.strip() or None,
            part_number=part_number.strip() or None,
            revision=revision.strip() or None,
            units=units,
            material=material.strip() or None,
            material_key=material_key,
            stock_x=dims["stock_x"] or None,
            stock_y=dims["stock_y"] or None,
            stock_z=dims["stock_z"] or None,
            quantity=quantity,
            tolerances=tolerances,
            tightest_tolerance=tightest,
            features=Features(**counts, other=[s.strip() for s in other.split(",") if s.strip()]),
            surface_finish=surface_finish.strip() or None,
            finish_treatment=finish_treatment.strip() or None,
            notes=[n.strip() for n in notes.splitlines() if n.strip()],
            uncertain_fields=unc,
        )
    except ValidationError as e:
        missing_box.error(f"Some values aren't valid: {e.error_count()} problem(s).\n\n{e}")
        return None


# -------------------------------------------------------------------- quote


def quote_step(spec: PartSpec, settings: ShopSettings, missing_box) -> None:
    st.header("3. Quote")
    result = price_part(spec, settings)
    if not result.ok:
        fields = ", ".join(FIELD_LABELS.get(f, f) for f in result.missing)
        missing_box.error(f"**Can't price this part yet.** Fill in: {fields}")
        st.info("Fill in the fields marked in red above to see the price.")
        return

    b = result.breakdown
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Material / part", money(b.material_cost))
    m2.metric("Machining / part", money(b.machine_cost), f"{b.cycle_minutes:.1f} min", delta_color="off")
    m3.metric("Finish / part", money(b.finish_cost))
    m4.metric("Setup / order", money(b.setup_cost))

    rows = []
    for r in price_rows(b):
        note = []
        if r.quantity == spec.quantity:
            note.append("Drawing quantity")
        if r.minimum_applied:
            note.append(f"Minimum order ({money(b.minimum_order)}) applied")
        rows.append({"Quantity": r.quantity, "Unit price": money(r.unit_price), "Total": money(r.total), "Note": " · ".join(note)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    with st.expander("How we calculated this"):
        render_breakdown(b)

    send_step(spec, settings, b)


def send_step(spec: PartSpec, settings: ShopSettings, b: CostBreakdown) -> None:
    ss = st.session_state
    st.subheader("Send the quote")
    c1, c2 = st.columns(2)
    name = c1.text_input("Customer name", key="customer_name")
    email = c2.text_input("Customer email", key="customer_email")
    if email.strip() and "@" not in email:
        c2.caption("⚠️ That doesn't look like an email address.")

    examples = [text for f, text in PLACEHOLDER_FIELDS.items() if f not in settings.customized]
    if examples:
        st.warning(f"This quote still uses example values for: **{', '.join(examples)}**. Enter your own in the sidebar.")

    if st.button("Create quote", type="primary", key="create_quote"):
        quote = create_quote(spec, settings, b, name, email)
        ss.quote = quote
        ss.quote_pdf = build_quote_pdf(quote)
        st.toast(f"Saved {quote.quote_number}")

    quote = ss.get("quote")
    if quote is None:
        st.caption("Creating a quote gives it a number, saves it to `quotes/`, and makes the PDF and email.")
        return

    current = (spec, settings, b, name.strip(), email.strip())
    if current != (quote.spec, quote.settings, quote.breakdown, quote.customer_name, quote.customer_email):
        st.warning(f"The specs, settings or customer changed after **{quote.quote_number}** was created. Create a new quote to include the changes.")

    st.success(f"**{quote.quote_number}** saved to `quotes/{quote.quote_number}.json`")
    st.download_button(
        "Download quote PDF", ss.quote_pdf, file_name=f"{quote.quote_number}.pdf",
        mime="application/pdf", key="download_pdf",
    )
    st.markdown("**Email text** (use the copy button in the corner)")
    st.code(quote_email(quote), language=None, wrap_lines=True)


def render_breakdown(b: CostBreakdown) -> None:
    a = b.stock_allowance_in
    fm = " + ".join(f"{FEATURE_LABELS.get(t, 'Other')} {v:g}" for t, v in b.feature_minutes_detail.items() if v) or "none"
    tol = f'{plain_number(b.tightest_tolerance_in)}"' if b.tightest_tolerance_in is not None else "not set"
    finish = ", ".join(f"{n} {money(v)}" for n, v in b.finish_matches.items()) or "no matching finish adder"
    steps = [
        ("Part size", f"{b.part_x_in:.3f} × {b.part_y_in:.3f} × {b.part_z_in:.3f} in", ""),
        ("Stock size", f"each side + 2 × {a:g} in allowance", f"{b.stock_x_in:.3f} × {b.stock_y_in:.3f} × {b.stock_z_in:.3f} in"),
        ("Stock volume", "x × y × z", f"{b.stock_volume_in3:.3f} in³"),
        ("Stock weight", f"volume × {b.density_lb_in3:g} lb/in³ ({b.material_label})", f"{b.stock_weight_lb:.3f} lb"),
        ("Material cost", f"weight × {money(b.price_per_lb)}/lb", money(b.material_cost)),
        ("Removed volume", f"stock volume × {b.removal_fraction:g}", f"{b.removed_volume_in3:.3f} in³"),
        ("Roughing time", f"removed ÷ {b.mrr_in3_min:g} in³/min", f"{b.rough_minutes:.2f} min"),
        ("Feature time", fm, f"{b.feature_minutes:.2f} min"),
        ("Tolerance multiplier", f"tightest tolerance {tol}", f"× {b.tolerance_multiplier:g}"),
        ("Cycle time", "(roughing + features) × multiplier", f"{b.cycle_minutes:.2f} min"),
        ("Machining cost", f"cycle ÷ 60 × {money(b.hourly_rate)}/hr", money(b.machine_cost)),
        ("Finish cost", finish, money(b.finish_cost)),
        ("Setup cost (per order)", f"{b.setup_minutes:g} min ÷ 60 × {money(b.hourly_rate)}/hr", money(b.setup_cost)),
    ]
    st.markdown("**Per part**")
    st.dataframe(pd.DataFrame(steps, columns=["Step", "How", "Value"]), hide_index=True, width="stretch")

    st.markdown(f"**Per quantity** · unit cost = material + machining + finish + setup ÷ qty, then +{b.markup_pct:g}% markup")
    qrows = [
        {
            "Qty": line.quantity,
            "Setup / part": money(line.setup_per_part),
            "Unit cost": money(line.unit_cost),
            f"+{b.markup_pct:g}% markup": money(line.calc_unit_price),
            "Minimum order": f"applied ({money(b.minimum_order)})" if row.minimum_applied else "",
            "Quoted unit": money(row.unit_price),
            "Quoted total": money(row.total),
        }
        for line, row in zip(b.lines, price_rows(b))
    ]
    st.dataframe(pd.DataFrame(qrows), hide_index=True, width="stretch")
    st.caption("Quoted prices are rounded to the cent so quantity × unit price equals the total exactly.")
    st.caption("Every number comes from your shop settings or the reviewed specs. The AI never sets a price.")


# --------------------------------------------------------------------- main


def main() -> None:
    settings = sidebar_settings()
    ss = st.session_state

    st.title("🛠️ QuoteShop")
    st.caption("Upload a drawing, check the specs, get a draft quote.")
    if config.is_mock():
        st.info("**Mock mode.** No API call is made; extraction always returns the sample bracket spec.")
    elif config.provider() == "gemini":
        st.info(
            "**Reading drawings with Google Gemini.** On the free tier, Google may use uploads to improve "
            "its products, so don't upload confidential drawings."
        )

    source = upload_step()
    if source is None:
        return
    name, data = source
    try:
        mime = mime_for_filename(name)
    except ExtractionError as e:
        st.error(str(e))
        return
    preview(name, data, mime)

    file_hash = hashlib.sha256(data).hexdigest()
    if st.button("Extract specs", type="primary", key="extract"):
        with st.spinner("Reading the drawing…"):
            try:
                ss.extracted = extract(data, mime, material_keys=list(settings.materials))
                ss.extracted_for = file_hash
                ss.form_version = ss.get("form_version", 0) + 1
                ss.pop("quote", None)
                ss.pop("quote_pdf", None)
            except ExtractionError as e:
                st.error(str(e))

    if ss.get("extracted_for") != file_hash:
        return

    st.header("2. Review the specs")
    missing_box = st.empty()
    spec = review_step(ss.extracted, ss.form_version, settings, missing_box)
    if spec is not None:
        quote_step(spec, settings, missing_box)


main()
