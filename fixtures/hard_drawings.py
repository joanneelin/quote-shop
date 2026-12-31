"""Harder made-up drawings with known answers, to grade how well the AI reads.

Run:  python fixtures/hard_drawings.py [runs]     (uses the real AI, one request per drawing per run)

These are still synthetic. They cover cases the three samples don't: turned parts, bolt circles,
missing title-block values, unlisted materials, sizes that must be added up, a phone photo and a sketch.
"""

import io
import math
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from fixtures.make_sample_drawings import (  # noqa: E402
    PAGE_H, PAGE_W, centermark, dim_h, dim_v, frame, hole, leader, notes_block, title_block, view_label,
)


def part(name, number, rev, units, material, key, size, qty, tol, feats, ra="125 Ra", finish="NONE", notes=()):
    holes, threaded, pockets, slots, edges = feats
    return {
        "part_name": name, "part_number": number, "revision": rev, "units": units, "material": material, "material_key": key,
        "stock_x": size[0], "stock_y": size[1], "stock_z": size[2], "quantity": qty, "tightest_tolerance": tol,
        "features": {"holes": holes, "threaded_holes": threaded, "pockets": pockets, "slots": slots, "chamfers_fillets": edges, "other": []},
        "surface_finish": ra, "finish_treatment": finish, "notes": list(notes) or ["REMOVE ALL BURRS"],
    }


SPECS = {
    "flange": part("BEARING FLANGE", "FL-2207", "D", "in", "AL 7075-T651", "al_7075", (4, 4, 0.5), 40, 0.001, (7, 0, 0, 0, 0), finish="HARD ANODIZE"),
    "shaft": part("DRIVE SHAFT", "SH-0418", "A", "in", "4140 PH STEEL", "steel_4140", (1, 1, 6.25), 15, 0.0005, (0, 0, 0, 1, 2), ra="32 Ra"),
    "housing": part("SENSOR HOUSING", "HS-9002", "F", "mm", "6061-T6 ALUMINUM", "al_6061", (120, 80, 35), 60, 0.012, (2, 12, 2, 1, 0), ra="1.6 Ra", finish="CLEAR ANODIZE"),
    "no_quantity": part("WING RIB CLIP", "TC-77", "B", "in", "TI-6AL-4V", "ti_6al4v", (3, 1.25, 0.375), None, 0.005, (4, 0, 0, 0, 0)),
    "odd_material": part("HEAT SHIELD TAB", "HT-31", "A", "in", "INCONEL 718", None, (2.5, 1.5, 0.25), 8, 0.005, (3, 0, 0, 1, 0)),
    "added_up": part("STEPPED BLOCK", "SB-150", "C", "in", "303/304 STAINLESS", "ss_304", (5, 2, 1.25), 30, 0.002, (2, 3, 0, 0, 0), finish="PASSIVATE"),
    "delrin": part("ROLLER GUIDE", "RG-12", "A", "mm", "ACETAL (DELRIN) BLACK", "delrin", (60, 40, 20), 200, 0.05, (2, 0, 0, 2, 4), ra="3.2 Ra"),
    "fractions": part("VALVE BLOCK", "VB-8", "E", "in", "BRASS C360", "brass_360", (3.5, 2.25, 1.125), 5, 0.005, (1, 4, 0, 0, 0)),
}


def _box(c, s, ox, oy, L, W, T, dims):
    """Top view above an edge view, with the three overall sizes written as given."""
    c.setLineWidth(1.2)
    c.rect(ox, oy, L * s, W * s)
    sy = oy - 95 - T * s
    c.rect(ox, sy, L * s, T * s)
    if dims[0]:
        dim_h(c, ox, ox + L * s, oy + W * s, 34, dims[0])
    dim_v(c, oy, oy + W * s, ox, -30, dims[1])
    dim_v(c, sy, sy + T * s, ox + L * s, 24, dims[2])
    view_label(c, ox + L * s / 2, oy - 16, "TOP VIEW")
    view_label(c, ox + L * s / 2, sy - 14, "FRONT VIEW")
    return sy


def _slot(c, x, y, w, h):
    c.setLineWidth(0.9)
    c.roundRect(x, y, w, h, min(w, h) / 2)


def draw_flange(c):
    cx, cy, s = 230, 370, 72
    c.setLineWidth(1.2)
    c.circle(cx, cy, 2 * s)
    c.circle(cx, cy, 0.75 * s)
    c.setDash(8, 3); c.setLineWidth(0.3); c.circle(cx, cy, 1.5 * s); c.setDash()
    centermark(c, cx, cy, 2 * s)
    for i in range(6):
        a = math.radians(60 * i + 30)
        hole(c, cx + 1.5 * s * math.cos(a), cy + 1.5 * s * math.sin(a), 0.14 * s)
    leader(c, cx + 1.5 * s * .866 + 7, cy + 0.75 * s + 7, 400, 520, ["6X Ø.281 THRU", "EQ SP ON Ø3.000 B.C."])
    leader(c, cx + 0.53 * s, cy - 0.53 * s, 400, 250, ["Ø1.500 +.001/-.000 THRU"])
    leader(c, cx - 1.414 * s, cy + 1.414 * s, 110, 545, ["Ø4.000"])
    c.setLineWidth(1.2); c.rect(560, cy - 2 * s, 0.5 * s, 4 * s)
    dim_h(c, 560, 560 + 0.5 * s, cy + 2 * s, 22, ".500")


def draw_shaft(c):
    s, x, cy = 88, 90, 400
    c.setLineWidth(1.2)
    for x0, x1, d in ((0, 1.25, .75), (1.25, 5, 1), (5, 6.25, .625)):
        c.rect(x + x0 * s, cy - d / 2 * s, (x1 - x0) * s, d * s)
    c.setLineWidth(0.4); c.setDash(4, 2)
    for y in (-.33, .33):
        c.line(x, cy + y * s, x + 1.1 * s, cy + y * s)
    c.setDash(10, 3); c.line(x - 15, cy, x + 6.25 * s + 15, cy); c.setDash()
    _slot(c, x + 3 * s, cy - .125 * s, 1.25 * s, .25 * s)
    dim_h(c, x, x + 6.25 * s, cy + .5 * s, 80, "6.250")
    dim_h(c, x, x + 1.25 * s, cy + .5 * s, 46, "1.250")
    dim_h(c, x + 5 * s, x + 6.25 * s, cy + .5 * s, 46, "1.250")
    leader(c, x + .5 * s, cy - .375 * s, x + .8 * s, cy - 100, ["3/4-16 UNF-2A"])
    leader(c, x + 2.2 * s, cy - .5 * s, x + 2.4 * s, cy - 130, ["Ø1.000 ±.002"])
    leader(c, x + 3.6 * s, cy - .125 * s, x + 3.9 * s, cy - 90, ["KEYWAY .250 WIDE X", ".125 DEEP X 1.250 LONG"])
    leader(c, x + 5.6 * s, cy - .3125 * s, x + 5.7 * s, cy - 130, ["Ø.6250", "+.0000/-.0005"])
    leader(c, x + 6.25 * s, cy + .31 * s, x + 6.35 * s, cy + 75, ["2X .06 X 45°"])


def draw_housing(c):
    s, ox, oy = 2.6, 120, 300
    _box(c, s, ox, oy, 120, 80, 35, ("120", "80", "35"))
    for hx in (8, 112):
        for hy in (8, 72):
            hole(c, ox + hx * s, oy + hy * s, 2.5 * s, True)
    for hx in (22, 42, 78, 98):
        for hy in (6, 74):
            hole(c, ox + hx * s, oy + hy * s, 1.65 * s, True)
    c.setLineWidth(0.9)
    c.roundRect(ox + 16 * s, oy + 16 * s, 40 * s, 48 * s, 4 * s)
    c.roundRect(ox + 64 * s, oy + 16 * s, 40 * s, 30 * s, 4 * s)
    _slot(c, ox + 68 * s, oy + 53 * s, 32 * s, 8 * s)
    for hy in (30, 50):
        hole(c, ox + 8 * s, oy + hy * s, 3 * s)
    leader(c, ox + 113 * s, oy + 74 * s, 470, 550, ["4X M6X1.0-6H ↓16".replace("↓", "DEEP ")])
    leader(c, ox + 98 * s + 4, oy + 74 * s, 470, 525, ["8X M4X0.7-6H DEEP 10"])
    leader(c, ox + 100 * s, oy + 57 * s, 470, 470, ["SLOT 8 X 32, DEEP 6"])
    leader(c, ox + 104 * s, oy + 30 * s, 470, 430, ["2X POCKET, DEEP 22", "40 X 48 AND 40 X 30", "R4 CORNERS"])
    leader(c, ox + 8 * s, oy + 30 * s - 8, 60, 270, ["2X Ø6 H7", "(+0.012/0)"])


def draw_no_quantity(c):
    s, ox, oy = 95, 130, 370
    _box(c, s, ox, oy, 3, 1.25, .375, ("3.000", "1.250", ".375"))
    for hx, hy in ((.375, .3), (.375, .95), (2.625, .3), (2.625, .95)):
        hole(c, ox + hx * s, oy + hy * s, .095 * s)
    leader(c, ox + 2.7 * s, oy + 1 * s, 480, 520, ["4X Ø.190 THRU"])


def draw_odd_material(c):
    s, ox, oy = 100, 130, 370
    _box(c, s, ox, oy, 2.5, 1.5, .25, ("2.500", "1.500", ".250"))
    for hx in (.4, 1.25, 2.1):
        hole(c, ox + hx * s, oy + 1.15 * s, .1 * s)
    _slot(c, ox + .75 * s, oy + .4 * s, 1 * s, .25 * s)
    leader(c, ox + 2.17 * s, oy + 1.22 * s, 450, 540, ["3X Ø.201 THRU"])
    leader(c, ox + 1.75 * s, oy + .5 * s, 450, 430, ["SLOT .250 X 1.000 THRU"])


def draw_added_up(c):
    s, ox, oy = 62, 130, 370
    sy = _box(c, s, ox, oy, 5, 2, 1.25, ("", "2.000", "1.250"))
    c.setLineWidth(1)
    for a, b, t in ((0, 1.5, "1.500"), (1.5, 3.75, "2.250"), (3.75, 5, "1.250 ±.002")):
        if a:
            c.line(ox + a * s, oy, ox + a * s, oy + 2 * s)
        dim_h(c, ox + a * s, ox + b * s, oy + 2 * s, 28, t)
    for hx in (.4, 1.1):
        hole(c, ox + hx * s, oy + s, .13 * s)
    for hy in (.4, 1, 1.6):
        hole(c, ox + 4.4 * s, oy + hy * s, .1 * s, True)
    leader(c, ox + .4 * s, oy + s - 9, 90, 325, ["2X Ø.266"])
    leader(c, ox + 4.5 * s, oy + 1.6 * s, 490, 470, ["3X 1/4-28 UNF-2B THRU"])
    return sy


def draw_delrin(c):
    s, ox, oy = 4.4, 130, 360
    _box(c, s, ox, oy, 60, 40, 20, ("60.0", "40.0", "20.0"))
    for hx in (8, 52):
        hole(c, ox + hx * s, oy + 20 * s, 3.3 * s)
    for hy in (9, 27):
        _slot(c, ox + 18 * s, oy + hy * s, 24 * s, 5 * s)
    leader(c, ox + 54 * s, oy + 23 * s, 480, 480, ["2X Ø6.60 ±0.05 THRU"])
    leader(c, ox + 42 * s, oy + 29 * s, 480, 520, ["2X SLOT 5.0 X 24.0"])
    leader(c, ox + 60 * s, oy, 480, 400, ["4X C1.0 CORNERS"])


def draw_fractions(c):
    s, ox, oy = 72, 130, 350
    _box(c, s, ox, oy, 3.5, 2.25, 1.125, ("3 1/2", "2 1/4", "1 1/8"))
    hole(c, ox + 1.75 * s, oy + 1.125 * s, .3 * s)
    for hx in (.5, 3):
        for hy in (.5, 1.75):
            hole(c, ox + hx * s, oy + hy * s, .16 * s, True)
    leader(c, ox + 1.95 * s, oy + 1.35 * s, 470, 420, ["Ø5/8 THRU"])
    leader(c, ox + 3.1 * s, oy + 1.9 * s, 470, 530, ["4X 1/4-18 NPT"])


def pdf(name: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(PAGE_W, PAGE_H), invariant=1)
    spec = SPECS[name]
    frame(c)
    globals()[f"draw_{name}"](c)
    notes_block(c, spec)
    title_block(c, spec | {"quantity": spec["quantity"] or ""}, "NTS")
    c.save()
    return buf.getvalue()


def as_photo(data: bytes) -> bytes:
    """The housing as someone might photograph it: tilted, unevenly lit, grainy and a bit soft."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "p.pdf").write_bytes(data)
        subprocess.run(["qlmanage", "-t", "-s", "1800", "-o", d, f"{d}/p.pdf"], check=True, capture_output=True)
        page = Image.open(f"{d}/p.pdf.png").convert("L")
    w, h = page.size
    desk = Image.new("L", (w + 300, h + 300), 95)
    desk.paste(page.point(lambda v: 60 + v * 0.68), (150, 150))
    W, H = desk.size
    desk = desk.transform((W, H), Image.Transform.QUAD, (40, 90, 0, H - 20, W - 60, H, W, 0), Image.Resampling.BICUBIC)
    desk = desk.rotate(4, Image.Resampling.BICUBIC, fillcolor=95).filter(ImageFilter.GaussianBlur(1.1))
    shade = Image.linear_gradient("L").rotate(90).resize(desk.size)
    desk = Image.composite(desk, desk.point(lambda v: v * 0.62), shade)
    noise = Image.effect_noise(desk.size, 26)
    out = io.BytesIO()
    Image.blend(desk, noise, 0.12).save(out, "JPEG", quality=55)
    return out.getvalue()


SKETCH = part("", "", "", "in", "6061 aluminum", "al_6061", (6, 3, 0.5), 12, None, (4, 0, 0, 1, 0))


def sketch() -> bytes:
    """No title block, wobbly lines and a handwriting font."""
    rnd = random.Random(7)
    im = Image.new("RGB", (1500, 1100), "#f4f1e6")
    d = ImageDraw.Draw(im)
    pen = ImageFont.truetype("/System/Library/Fonts/Noteworthy.ttc", 46)

    def wobble(x0, y0, x1, y1):
        n = 24
        pts = [(x0 + (x1 - x0) * i / n + rnd.uniform(-3, 3), y0 + (y1 - y0) * i / n + rnd.uniform(-3, 3)) for i in range(n + 1)]
        d.line(pts, fill="#22304f", width=5, joint="curve")

    x0, y0, x1, y1 = 260, 300, 1100, 720
    for seg in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        wobble(*seg)
    for hx in (340, 1020):
        for hy in (375, 645):
            d.ellipse((hx - 24, hy - 22, hx + 25, hy + 24), outline="#22304f", width=5)
    d.rounded_rectangle((540, 480, 820, 540), 30, outline="#22304f", width=5)
    wobble(x0, 240, x1, 240); wobble(180, y0, 180, y1); wobble(1045, 360, 1160, 270); wobble(820, 510, 1160, 560)
    for x, y, t in ((640, 160, '6"'), (90, 470, '3"'), (1170, 220, "4 holes 1/4"), (1170, 540, "slot 1/2 x 2"),
                    (260, 810, '1/2" thick'), (260, 880, "6061 aluminum"), (260, 950, "need 12 pcs")):
        d.text((x, y), t, font=pen, fill="#22304f")
    out = io.BytesIO()
    im.rotate(-2, fillcolor="#f4f1e6").save(out, "JPEG", quality=80)
    return out.getvalue()


def cases():
    for name in SPECS:
        yield name, pdf(name), "application/pdf", SPECS[name]
    yield "photo of housing", as_photo(pdf("housing")), "image/jpeg", SPECS["housing"]
    yield "hand sketch", sketch(), "image/jpeg", SKETCH


def grade(expected: dict, got) -> list[str]:
    close = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 1e-4 * max(1, abs(b)))  # noqa: E731
    wrong = [f"{k}: {getattr(got, k)!r}, should be {expected[k]!r}" for k in ("units", "material_key", "quantity") if getattr(got, k) != expected[k]]
    want = sorted(expected[k] for k in ("stock_x", "stock_y", "stock_z"))
    have = [got.stock_x, got.stock_y, got.stock_z]
    if None in have or not all(map(close, sorted(have), want)):
        wrong.append(f"size: {have}, should be {want}")
    if not close(got.tightest_tolerance, expected["tightest_tolerance"]):
        wrong.append(f"tightest tolerance: {got.tightest_tolerance}, should be {expected['tightest_tolerance']}")
    counts = got.features.model_dump()
    wrong += [f"{k}: {counts[k]}, should be {v}" for k, v in expected["features"].items() if k != "other" and counts[k] != v]
    return wrong


def main() -> None:
    from quoteshop import config
    from quoteshop.extract import ExtractionError, extract
    from quoteshop.pricing import price_part
    from quoteshop.schema import PartSpec
    from quoteshop.settings_store import default_settings

    if config.is_mock():
        sys.exit("Set a key in .env first.")
    runs, shop = int(sys.argv[1]) if len(sys.argv) > 1 else 1, default_settings()

    def unit(spec):
        r = price_part(spec, shop)
        return r.breakdown.lines[0].unit_price if r.ok else None

    def one(case):
        name, data, mime, expected = case
        try:
            got = extract(data, mime, material_keys=list(shop.materials))
        except ExtractionError as e:
            return f"== {name}\n   ERROR {e}", 0, 9
        wrong = grade(expected, got)
        a, b = unit(PartSpec.model_validate(expected | {"tolerances": [], "uncertain_fields": []})), unit(got)
        price = f"price {float(b) / float(a) - 1:+.1%}" if a and b else "no price (correct)" if not a and not b else "price can't be compared"
        lines = [f"== {name}: {'all correct' if not wrong else f'{len(wrong)} wrong'}, {price}", *(f"   {w}" for w in wrong)]
        if got.uncertain_fields:
            lines.append(f"   flagged as unsure: {got.uncertain_fields}")
        if got.features.other:
            lines.append(f"   other: {got.features.other}")
        return "\n".join(lines), len(wrong), 9 + 1

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(one, [c for _ in range(runs) for c in cases()]))
    print("\n".join(r[0] for r in results))
    print(f"\n{sum(1 for r in results if not r[1] and 'ERROR' not in r[0])} of {len(results)} drawings fully correct, {sum(r[1] for r in results)} wrong values")


if __name__ == "__main__":
    main()
