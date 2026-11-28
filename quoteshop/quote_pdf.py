"""Customer-facing quote: PDF and plain-text email. Shows prices, never internal costs."""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from quoteshop.pricing import FEATURE_TYPES, price_rows
from quoteshop.schema import Features, PartSpec, Quote

FOOTER = "Estimate based on drawing review. Final price subject to confirmation of material and tolerances."

FEATURE_NAMES = {
    "holes": ("hole", "holes"),
    "threaded_holes": ("threaded hole", "threaded holes"),
    "pockets": ("pocket", "pockets"),
    "slots": ("slot", "slots"),
    "chamfers_fillets": ("chamfer/fillet", "chamfers/fillets"),
}

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#616e7c")
RULE = colors.HexColor("#cbd2d9")
BAND = colors.HexColor("#f0f4f8")
ACCENT = colors.HexColor("#243b53")


def money(x) -> str:
    return f"${x:,.2f}"


def plain_number(x: float) -> str:
    """0.0005 -> "0.0005", 0.00005 -> "0.00005" (never scientific notation)."""
    return f"{x:.6f}".rstrip("0").rstrip(".")


def long_date(d) -> str:
    return f"{d:%B} {d.day}, {d.year}"


def features_summary(features: Features) -> str:
    parts = []
    for t in FEATURE_TYPES:
        n = getattr(features, t)
        if n:
            one, many = FEATURE_NAMES[t]
            parts.append(f"{n} {one if n == 1 else many}")
    parts += features.other
    return ", ".join(parts) or "—"


def size_text(spec: PartSpec) -> str:
    dims = (spec.stock_x, spec.stock_y, spec.stock_z)
    if None in dims:
        return "—"
    fmt = "{:.3f}" if spec.units == "in" else "{:.2f}"
    return " × ".join(fmt.format(d) for d in dims) + f" {spec.units}"


def material_text(quote: Quote) -> str:
    label = quote.breakdown.material_label
    raw = quote.spec.material
    return f"{label} (drawing: {raw})" if raw and raw.lower() != label.lower() else label


def part_title(spec: PartSpec) -> str:
    title = spec.part_name or "Machined part"
    if spec.part_number:
        title += f" · {spec.part_number}"
    if spec.revision:
        title += f" Rev {spec.revision}"
    return title


def spec_rows(quote: Quote) -> list[tuple[str, str]]:
    s = quote.spec
    tol = f"±{plain_number(s.tightest_tolerance)} {s.units}" if s.tightest_tolerance is not None else "Per drawing"
    return [
        ("Part", s.part_name or "—"),
        ("Part number", s.part_number or "—"),
        ("Revision", s.revision or "—"),
        ("Material", material_text(quote)),
        ("Size", size_text(s)),
        ("Tightest tolerance", tol),
        ("Features", features_summary(s.features)),
        ("Surface finish", s.surface_finish or "—"),
        ("Finish / treatment", s.finish_treatment or "None"),
    ]


# ---------------------------------------------------------------------- PDF


def build_quote_pdf(quote: Quote, compress: bool = True) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.9 * inch,
        title=f"Quote {quote.quote_number}",
        author=quote.settings.shop_name,
        pageCompression=1 if compress else 0,
    )
    width = doc.width

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=10.5, textColor=MUTED)
    label = ParagraphStyle("label", parent=small, fontName="Helvetica-Bold", textColor=MUTED)
    shop = ParagraphStyle("shop", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=ACCENT)
    big = ParagraphStyle("big", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, alignment=TA_RIGHT, textColor=ACCENT)
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=14, spaceAfter=6, textColor=ACCENT)

    story = []

    # header: shop name | QUOTE + number/dates
    meta = (
        f"<b>{quote.quote_number}</b><br/>"
        f"Date: {long_date(quote.quote_date)}<br/>"
        f"Valid until: {long_date(quote.valid_until)}"
    )
    header = Table(
        [[Paragraph(_esc(quote.settings.shop_name), shop), Paragraph("QUOTE", big)], ["", Paragraph(meta, right)]],
        colWidths=[width * 0.6, width * 0.4],
    )
    header.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("LINEBELOW", (0, -1), (-1, -1), 1.2, ACCENT),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 10),
    ]))
    story += [header, Spacer(1, 14)]

    # prepared for | part
    cust = "<br/>".join(_esc(x) for x in (quote.customer_name, quote.customer_email) if x) or "—"
    who = Table(
        [
            [Paragraph("PREPARED FOR", label), Paragraph("PART", label)],
            [Paragraph(cust, base), Paragraph(_esc(part_title(quote.spec)), base)],
        ],
        colWidths=[width * 0.5, width * 0.5],
    )
    who.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 1), (-1, 1), 2),
    ]))
    story.append(who)

    # part details
    story.append(Paragraph("Part details", h2))
    details = Table(
        [[Paragraph(k, label), Paragraph(_esc(v), base)] for k, v in spec_rows(quote)],
        colWidths=[1.6 * inch, width - 1.6 * inch],
    )
    details.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(details)

    # pricing
    story.append(Paragraph("Pricing", h2))
    rows = price_rows(quote.breakdown)
    data = [["Quantity", "Unit price", "Extended total"]]
    any_min = False
    for r in rows:
        mark = " *" if r.minimum_applied else ""
        any_min |= r.minimum_applied
        data.append([f"{r.quantity:,}", money(r.unit_price) + mark, money(r.total)])
    prices = Table(data, colWidths=[width / 3] * 3)
    style = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]
    for i, r in enumerate(rows, start=1):
        if r.quantity == quote.spec.quantity:
            style += [("BACKGROUND", (0, i), (-1, i), BAND), ("FONTNAME", (0, i), (-1, i), "Helvetica-Bold")]
    prices.setStyle(TableStyle(style))
    story.append(prices)
    notes = []
    if quote.spec.quantity in [r.quantity for r in rows]:
        notes.append("Highlighted row is the quantity on the drawing.")
    if any_min:
        notes.append(f"* Minimum order of {money(quote.settings.minimum_order)} applies.")
    if notes:
        story += [Spacer(1, 4), Paragraph(" ".join(notes), small)]

    # terms
    story.append(Paragraph("Terms", h2))
    terms = Table(
        [
            [Paragraph("Lead time", label), Paragraph(_esc(quote.settings.lead_time_text), base)],
            [Paragraph("Finish / treatment", label), Paragraph(_esc(quote.spec.finish_treatment or "None"), base)],
            [Paragraph("Quote valid until", label), Paragraph(long_date(quote.valid_until), base)],
        ],
        colWidths=[1.6 * inch, width - 1.6 * inch],
    )
    terms.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(terms)

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.5)
        y = 0.6 * inch
        canvas.line(doc_.leftMargin, y + 12, doc_.leftMargin + width, y + 12)
        canvas.setFont("Helvetica-Oblique", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(doc_.leftMargin, y, FOOTER)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(doc_.leftMargin + width, y - 11, f"{quote.quote_number} · page {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _esc(text: str) -> str:
    """Escape text for reportlab Paragraph markup."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# -------------------------------------------------------------------- email


def quote_email(quote: Quote) -> str:
    s = quote.spec
    greeting = f"Hi {quote.customer_name.split()[0]}," if quote.customer_name.strip() else "Hi,"
    rows = price_rows(quote.breakdown)
    table = [f"  {'Qty':>6}   {'Unit price':>12}   {'Total':>12}"]
    for r in rows:
        star = " *" if r.minimum_applied else ""
        table.append(f"  {r.quantity:>6,}   {money(r.unit_price):>12}   {money(r.total):>12}{star}")
    lines = [
        f"Subject: Quote {quote.quote_number}: {part_title(s)}",
        "",
        greeting,
        "",
        f"Thanks for the opportunity to quote. Here is our pricing for {part_title(s)} in {material_text(quote)}:",
        "",
        *table,
        "",
    ]
    if any(r.minimum_applied for r in rows):
        lines += [f"  * Minimum order of {money(quote.settings.minimum_order)} applies.", ""]
    lines += [
        f"Lead time: {quote.settings.lead_time_text}",
        f"Finish / treatment: {s.finish_treatment or 'None'}",
        f"Quote valid until: {long_date(quote.valid_until)}",
        "",
        f"The full quote is attached ({quote.quote_number}.pdf). {FOOTER}",
        "",
        "Let me know if you have any questions.",
        "",
        "Best regards,",
        quote.settings.shop_name,
    ]
    return "\n".join(lines)
