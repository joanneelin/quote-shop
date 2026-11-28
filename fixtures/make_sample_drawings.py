"""Generate synthetic engineering drawings for testing, plus their expected specs.

Run:  python fixtures/make_sample_drawings.py  [out_dir]

Writes sample_<name>.pdf and sample_spec_<name>.json for three parts:
  bracket  AL 6061-T6, inches
  spacer   SS 304, millimeters (round part)
  plate    Steel 1018, inches, tapped-hole pattern

Each part's title-block values come from the same dict that becomes its
expected JSON, so the drawing and the expected extraction can't drift apart.
"""

import json
import math
import sys
from pathlib import Path

from reportlab.lib.pagesizes import letter, landscape
from reportlab.pdfgen import canvas

PAGE_W, PAGE_H = landscape(letter)  # 792 x 612 pt
MARGIN = 24
FONT = "Helvetica"
FONT_B = "Helvetica-Bold"

# ------------------------------------------------------------ expected specs

SPECS = {
    "bracket": {
        "part_name": "MOUNTING BRACKET",
        "part_number": "BR-1001",
        "revision": "B",
        "units": "in",
        "material": "AL 6061-T6",
        "material_key": "al_6061",
        "stock_x": 4.0,
        "stock_y": 2.0,
        "stock_z": 0.75,
        "quantity": 25,
        "tolerances": [
            {"feature": "bore Ø.500", "plus": 0.001, "minus": 0.001},
            {"feature": "pocket depth .250", "plus": 0.002, "minus": 0.002},
        ],
        "tightest_tolerance": 0.001,
        "features": {"holes": 5, "threaded_holes": 2, "pockets": 1, "slots": 0, "chamfers_fillets": 4, "other": []},
        "surface_finish": "125 Ra",
        "finish_treatment": "Anodize clear, Type II",
        "notes": ["Break all sharp edges .010 max", "Pocket corner radius R.125"],
        "uncertain_fields": ["features"],
    },
    "spacer": {
        "part_name": "ROUND SPACER",
        "part_number": "SP-2040",
        "revision": "A",
        "units": "mm",
        "material": "SS 304",
        "material_key": "ss_304",
        "stock_x": 25.0,
        "stock_y": 25.0,
        "stock_z": 12.0,
        "quantity": 100,
        "tolerances": [
            {"feature": "OD Ø25.00", "plus": 0.1, "minus": 0.1},
            {"feature": "bore Ø10.00", "plus": 0.02, "minus": 0.02},
            {"feature": "length 12.00", "plus": 0.05, "minus": 0.05},
        ],
        "tightest_tolerance": 0.02,
        "features": {"holes": 1, "threaded_holes": 0, "pockets": 0, "slots": 0, "chamfers_fillets": 2, "other": []},
        "surface_finish": "1.6 Ra",
        "finish_treatment": "Passivate",
        "notes": ["Chamfer 0.5 x 45° both ends", "Remove all burrs"],
        "uncertain_fields": [],
    },
    "plate": {
        "part_name": "TAPPED MOUNTING PLATE",
        "part_number": "PL-3310",
        "revision": "C",
        "units": "in",
        "material": "CRS 1018",
        "material_key": "steel_1018",
        "stock_x": 6.0,
        "stock_y": 4.0,
        "stock_z": 0.5,
        "quantity": 10,
        "tolerances": [
            {"feature": "dowel holes Ø.2500", "plus": 0.0005, "minus": 0.0005},
            {"feature": "dowel spacing 3.000", "plus": 0.001, "minus": 0.001},
        ],
        "tightest_tolerance": 0.0005,
        "features": {"holes": 2, "threaded_holes": 8, "pockets": 0, "slots": 0, "chamfers_fillets": 4, "other": []},
        "surface_finish": "63 Ra",
        "finish_treatment": "Black oxide",
        "notes": ["Corner chamfers 4X .06 x 45°", "Break all sharp edges"],
        "uncertain_fields": [],
    },
}

GENERAL_TOL = {
    "in": [".XX  ±.01", ".XXX ±.005", "ANGLES ±0.5°"],
    "mm": ["X.X  ±0.1", "X.XX ±0.05", "ANGLES ±0.5°"],
}

# ------------------------------------------------------------ drawing helpers


def arrow(c, x, y, angle):
    """Filled arrowhead with its tip at (x, y), pointing along `angle` (radians)."""
    size, spread = 6, math.radians(18)
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x - size * math.cos(angle - spread), y - size * math.sin(angle - spread))
    p.lineTo(x - size * math.cos(angle + spread), y - size * math.sin(angle + spread))
    p.close()
    c.drawPath(p, fill=1, stroke=0)


def dim_h(c, x1, x2, y, offset, text):
    """Horizontal dimension between x1 and x2, placed `offset` pt from y."""
    yd = y + offset
    gap = 3 if offset > 0 else -3
    c.setLineWidth(0.4)
    c.line(x1, y + gap, x1, yd + gap)
    c.line(x2, y + gap, x2, yd + gap)
    c.line(x1, yd, x2, yd)
    arrow(c, x1, yd, math.pi)
    arrow(c, x2, yd, 0)
    c.setFont(FONT, 8)
    c.drawCentredString((x1 + x2) / 2, yd + 3, text)


def dim_v(c, y1, y2, x, offset, text):
    """Vertical dimension between y1 and y2, placed `offset` pt from x."""
    xd = x + offset
    gap = 3 if offset > 0 else -3
    c.setLineWidth(0.4)
    c.line(x + gap, y1, xd + gap, y1)
    c.line(x + gap, y2, xd + gap, y2)
    c.line(xd, y1, xd, y2)
    arrow(c, xd, y1, -math.pi / 2)
    arrow(c, xd, y2, math.pi / 2)
    c.saveState()
    c.translate(xd - 3, (y1 + y2) / 2)
    c.rotate(90)
    c.setFont(FONT, 8)
    c.drawCentredString(0, 0, text)
    c.restoreState()


def leader(c, x, y, tx, ty, lines):
    """Leader from a feature at (x, y) to a callout at (tx, ty)."""
    c.setLineWidth(0.4)
    c.line(x, y, tx, ty)
    arrow(c, x, y, math.atan2(y - ty, x - tx))
    shelf = 10 if tx >= x else -10
    c.line(tx, ty, tx + shelf, ty)
    c.setFont(FONT, 8)
    for i, line in enumerate(lines):
        if shelf > 0:
            c.drawString(tx + shelf + 2, ty - 3 - i * 10, line)
        else:
            c.drawRightString(tx + shelf - 2, ty - 3 - i * 10, line)


def centermark(c, x, y, r):
    c.setLineWidth(0.25)
    c.setDash(6, 2)
    c.line(x - r - 4, y, x + r + 4, y)
    c.line(x, y - r - 4, x, y + r + 4)
    c.setDash()


def hole(c, x, y, r, threaded=False):
    c.setLineWidth(0.8)
    c.circle(x, y, r)
    if threaded:  # thread major diameter as a 3/4 arc
        c.setLineWidth(0.4)
        c.arc(x - r * 1.3, y - r * 1.3, x + r * 1.3, y + r * 1.3, 0, 270)
    centermark(c, x, y, r)


def view_label(c, x, y, text):
    c.setFont(FONT_B, 9)
    c.drawCentredString(x, y, text)


def frame(c):
    c.setLineWidth(1.5)
    c.rect(MARGIN, MARGIN, PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN)


def title_block(c, spec, scale):
    """Title block in the lower-right corner."""
    w, row = 300, 16
    x0, y0 = PAGE_W - MARGIN - w, MARGIN
    rows = [
        ("TITLE", spec["part_name"]),
        ("PART NO.", spec["part_number"]),
        ("REV", spec["revision"]),
        ("MATERIAL", spec["material"]),
        ("FINISH", spec["finish_treatment"].upper()),
        ("QTY", str(spec["quantity"])),
        ("UNITS", "INCHES" if spec["units"] == "in" else "MILLIMETERS"),
        ("SCALE", scale),
        ("DRAWN", "QUOTESHOP SAMPLE"),
    ]
    h = row * len(rows)
    c.setLineWidth(1.0)
    c.rect(x0, y0, w, h)
    for i, (label, value) in enumerate(reversed(rows)):
        y = y0 + i * row
        c.setLineWidth(0.5)
        c.line(x0, y, x0 + w, y)
        c.setFont(FONT, 6.5)
        c.drawString(x0 + 4, y + 5, label)
        c.setFont(FONT_B, 9)
        c.drawString(x0 + 70, y + 4.5, value)
    c.line(x0 + 66, y0, x0 + 66, y0 + h)

    # general tolerance block, left of the title block
    tw = 150
    tx = x0 - tw
    c.setLineWidth(1.0)
    c.rect(tx, y0, tw, 64)
    c.setFont(FONT_B, 7)
    c.drawString(tx + 4, y0 + 52, "UNLESS OTHERWISE SPECIFIED")
    c.setFont(FONT, 7)
    c.drawString(tx + 4, y0 + 43, "TOLERANCES:")
    for i, line in enumerate(GENERAL_TOL[spec["units"]]):
        c.drawString(tx + 10, y0 + 32 - i * 10, line)


def notes_block(c, spec):
    x, y = MARGIN + 12, MARGIN + 80
    c.setFont(FONT_B, 9)
    c.drawString(x, y, "NOTES:")
    c.setFont(FONT, 8)
    lines = [n.upper() for n in spec["notes"]]
    lines.append(f"SURFACE FINISH {spec['surface_finish']} UNLESS NOTED")
    for i, note in enumerate(lines, start=1):
        c.drawString(x + 6, y - 12 * i, f"{i}. {note}")


# ------------------------------------------------------------------- parts


def draw_bracket(c, spec):
    s = 72  # 1:1, pt per inch
    ox, oy = 110, 300  # top view lower-left
    L, W, T = spec["stock_x"], spec["stock_y"], spec["stock_z"]

    # top view
    c.setLineWidth(1.2)
    c.roundRect(ox, oy, L * s, W * s, 0.125 * s)
    view_label(c, ox + L * s / 2, oy - 40, "TOP VIEW")

    thru = [(0.375, 0.375), (3.625, 0.375), (0.375, 1.625), (3.625, 1.625)]
    for hx, hy in thru:
        hole(c, ox + hx * s, oy + hy * s, 0.257 / 2 * s)
    for hx in (1.0, 3.0):
        hole(c, ox + hx * s, oy + 1.0 * s, 0.201 / 2 * s, threaded=True)

    # pocket with the bore in its floor
    c.setLineWidth(0.9)
    c.roundRect(ox + 1.375 * s, oy + 0.625 * s, 1.25 * s, 0.75 * s, 0.125 * s)
    hole(c, ox + 2.0 * s, oy + 1.0 * s, 0.25 * s)

    dim_h(c, ox, ox + L * s, oy + W * s, 30, "4.000")
    dim_v(c, oy, oy + W * s, ox, -30, "2.000")
    dim_h(c, ox + 1.375 * s, ox + 2.625 * s, oy + W * s, 12, "1.250")
    dim_h(c, ox, ox + 0.375 * s, oy, -18, ".375")
    dim_v(c, oy, oy + 0.375 * s, ox + L * s, 18, ".375")

    leader(c, ox + 3.625 * s + 6, oy + 1.625 * s + 6, ox + L * s + 40, oy + W * s + 40, ["4X Ø.257 THRU"])
    leader(c, ox + 3.0 * s + 6, oy + 1.0 * s - 6, ox + L * s + 40, oy + 0.55 * s, ["2X 1/4-20 UNC-2B", ".50 DEEP"])
    leader(c, ox + 2.0 * s + 12, oy + 1.0 * s - 12, ox + 2.6 * s, oy - 30, ["Ø.500 ±.001 THRU"])
    leader(c, ox + 1.375 * s + 2, oy + 1.3 * s, ox + 0.9 * s, oy + W * s + 60, ["POCKET 1.250 X .750", ".250 ±.002 DEEP", "R.125 CORNERS"])
    leader(c, ox + 2, oy + W * s - 2, ox - 40, oy + W * s + 25, ["4X R.125"])

    # side view
    sx = ox
    sy = oy - 130
    c.setLineWidth(1.2)
    c.rect(sx, sy, L * s, T * s)
    c.setLineWidth(0.5)
    c.setDash(4, 2)
    c.line(sx + 1.375 * s, sy + (T - 0.25) * s, sx + 2.625 * s, sy + (T - 0.25) * s)
    c.setDash()
    dim_v(c, sy, sy + T * s, sx + L * s, 24, ".750")
    view_label(c, sx + L * s / 2, sy - 18, "FRONT VIEW")


def draw_spacer(c, spec):
    s = 8  # pt per mm  (approx 2.8:1)
    od, bore, length = spec["stock_x"], 10.0, spec["stock_z"]

    # end view
    cx, cy = 230, 360
    c.setLineWidth(1.2)
    c.circle(cx, cy, od / 2 * s)
    c.setLineWidth(0.9)
    c.circle(cx, cy, bore / 2 * s)
    c.setLineWidth(0.4)
    c.circle(cx, cy, (od / 2 - 0.5) * s)  # inner edge of the 0.5 x 45° OD chamfer
    centermark(c, cx, cy, od / 2 * s)
    leader(c, cx + od / 2 * s * 0.707, cy + od / 2 * s * 0.707, cx + 150, cy + 150, ["Ø25.00 ±0.10"])
    leader(c, cx + bore / 2 * s * 0.707, cy - bore / 2 * s * 0.707, cx + 130, cy - 135, ["Ø10.00 ±0.02 THRU"])
    view_label(c, cx, cy - od / 2 * s - 30, "END VIEW")

    # side view
    sx, sy = 470, cy - od / 2 * s
    c.setLineWidth(1.2)
    p = c.beginPath()
    ch = 0.5 * s
    p.moveTo(sx + ch, sy)
    p.lineTo(sx + length * s - ch, sy)
    p.lineTo(sx + length * s, sy + ch)
    p.lineTo(sx + length * s, sy + od * s - ch)
    p.lineTo(sx + length * s - ch, sy + od * s)
    p.lineTo(sx + ch, sy + od * s)
    p.lineTo(sx, sy + od * s - ch)
    p.lineTo(sx, sy + ch)
    p.close()
    c.drawPath(p)
    c.setLineWidth(0.5)
    c.setDash(4, 2)
    for y in (cy - bore / 2 * s, cy + bore / 2 * s):
        c.line(sx, y, sx + length * s, y)
    c.setDash()
    centermark(c, sx + length * s / 2, cy, 0)
    dim_h(c, sx, sx + length * s, sy + od * s, 30, "12.00 ±0.05")
    dim_v(c, sy, sy + od * s, sx + length * s, 30, "Ø25.00")
    leader(c, sx + length * s - 2, sy + 2, sx + length * s + 60, sy - 40, ["0.5 X 45°", "BOTH ENDS"])
    view_label(c, sx + length * s / 2, sy - 30, "SIDE VIEW")


def draw_plate(c, spec):
    s = 54  # 0.75:1, pt per inch
    ox, oy = 110, 210
    L, W, T = spec["stock_x"], spec["stock_y"], spec["stock_z"]
    ch = 0.06 * s

    c.setLineWidth(1.2)
    p = c.beginPath()
    p.moveTo(ox + ch, oy)
    p.lineTo(ox + L * s - ch, oy)
    p.lineTo(ox + L * s, oy + ch)
    p.lineTo(ox + L * s, oy + W * s - ch)
    p.lineTo(ox + L * s - ch, oy + W * s)
    p.lineTo(ox + ch, oy + W * s)
    p.lineTo(ox, oy + W * s - ch)
    p.lineTo(ox, oy + ch)
    p.close()
    c.drawPath(p)
    view_label(c, ox + L * s / 2, oy - 45, "TOP VIEW")

    xs = (0.75, 2.25, 3.75, 5.25)
    for hy in (0.5, 3.5):
        for hx in xs:
            hole(c, ox + hx * s, oy + hy * s, 0.159 / 2 * s, threaded=True)
    for hx in (1.5, 4.5):
        hole(c, ox + hx * s, oy + 2.0 * s, 0.25 / 2 * s)

    dim_h(c, ox, ox + L * s, oy + W * s, 34, "6.000")
    dim_v(c, oy, oy + W * s, ox, -34, "4.000")
    dim_h(c, ox, ox + 0.75 * s, oy, -18, ".750")
    dim_h(c, ox + 0.75 * s, ox + 2.25 * s, oy, -18, "1.500 TYP")
    dim_v(c, oy, oy + 0.5 * s, ox + L * s, 18, ".500")
    dim_v(c, oy + 0.5 * s, oy + 3.5 * s, ox + L * s, 38, "3.000")
    dim_h(c, ox + 1.5 * s, ox + 4.5 * s, oy + 2.0 * s, 16, "3.000 ±.001")

    leader(c, ox + 5.25 * s + 5, oy + 3.5 * s + 5, ox + L * s + 50, oy + W * s + 40, ["8X #10-32 UNF-2B THRU"])
    leader(c, ox + 1.5 * s - 5, oy + 2.0 * s - 5, ox + 0.6 * s, oy + 1.2 * s, ["2X Ø.2500 ±.0005 THRU"])
    leader(c, ox + L * s - 1, oy + 1, ox + L * s + 40, oy - 30, ["4X .06 X 45°"])

    # edge view
    sy = oy + W * s + 65
    c.setLineWidth(1.2)
    c.rect(ox, sy, L * s, T * s)
    dim_v(c, sy, sy + T * s, ox + L * s, 20, ".500")
    view_label(c, ox + L * s / 2, sy + T * s + 10, "FRONT VIEW")


PARTS = {
    "bracket": (draw_bracket, "1:1"),
    "spacer": (draw_spacer, "2.8:1"),
    "plate": (draw_plate, "3:4"),
}


def make_drawing(name: str, path: Path) -> None:
    spec = SPECS[name]
    draw, scale = PARTS[name]
    # invariant=1 keeps output byte-for-byte reproducible (no timestamps)
    c = canvas.Canvas(str(path), pagesize=landscape(letter), invariant=1)
    c.setTitle(f"{spec['part_number']} {spec['part_name']}")
    frame(c)
    draw(c, spec)
    notes_block(c, spec)
    title_block(c, spec, scale)
    c.showPage()
    c.save()


def main(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, spec in SPECS.items():
        pdf = out_dir / f"sample_{name}.pdf"
        js = out_dir / f"sample_spec_{name}.json"
        make_drawing(name, pdf)
        js.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
        written += [pdf, js]
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    for p in main(target):
        print(p)
