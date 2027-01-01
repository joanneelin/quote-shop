import pytest

from quoteshop.pricing import finish_matches, price_part, tolerance_multiplier
from quoteshop.schema import Features, ToleranceRule


def line_for(breakdown, q):
    return next(line for line in breakdown.lines if line.quantity == q)


# ------------------------------------------------- full worked example


def test_worked_example_matches_hand_calculation(settings, make_spec):
    """4 x 2 x 1 in AL 6061 bracket, every value checked by hand."""
    b = price_part(make_spec(), settings).breakdown

    assert b.stock_volume_in3 == pytest.approx(4.25 * 2.25 * 1.25)  # 11.953125
    assert b.material_cost == pytest.approx(5.271328125)
    assert b.removed_volume_in3 == pytest.approx(4.78125)
    assert b.rough_minutes == pytest.approx(2.390625)
    # 4 holes*1 + 2 tapped*2 + 1 pocket*6 + 4 chamfers*0.5 + 1 other*5
    assert b.feature_minutes == pytest.approx(21.0)
    assert b.tolerance_multiplier == 1.1
    assert b.cycle_minutes == pytest.approx(25.7296875)
    assert b.machine_cost == pytest.approx(40.738671875)
    assert b.finish_cost == 8.0
    assert b.setup_cost == pytest.approx(71.25)

    q1, q10, q100 = line_for(b, 1), line_for(b, 10), line_for(b, 100)
    assert q1.unit_cost == pytest.approx(125.26)
    assert q1.unit_price == pytest.approx(150.312)
    assert q10.unit_price == pytest.approx(73.362)
    assert q10.total == pytest.approx(733.62)
    assert q100.unit_price == pytest.approx(65.667)


def test_breakdown_lists_default_quantity_breaks(settings, make_spec):
    b = price_part(make_spec(), settings).breakdown
    assert [line.quantity for line in b.lines] == [1, 10, 25, 100]


def test_drawing_quantity_added_to_breaks(settings, make_spec):
    b = price_part(make_spec(quantity=50), settings).breakdown
    assert [line.quantity for line in b.lines] == [1, 10, 25, 50, 100]


def test_drawing_quantity_not_duplicated(settings, make_spec):
    b = price_part(make_spec(quantity=10), settings).breakdown
    assert [line.quantity for line in b.lines] == [1, 10, 25, 100]


# ------------------------------------------------------------ materials


def test_stainless_costs_more_than_aluminum(settings, make_spec):
    al = price_part(make_spec(material_key="al_6061"), settings).breakdown
    ss = price_part(make_spec(material_key="ss_304"), settings).breakdown

    assert ss.material_cost > al.material_cost
    assert ss.rough_minutes > al.rough_minutes  # slower removal rate
    for q in (1, 10, 25, 100):
        assert line_for(ss, q).unit_price > line_for(al, q).unit_price


# ------------------------------------------------------------ tolerances


DEFAULT_RULES = [
    ToleranceRule(max_tol_in=0.0005, multiplier=1.5),
    ToleranceRule(max_tol_in=0.001, multiplier=1.3),
    ToleranceRule(max_tol_in=0.005, multiplier=1.1),
]


@pytest.mark.parametrize(
    "tol, expected",
    [
        (0.0002, 1.5),
        (0.0005, 1.5),  # boundary is inclusive
        (0.0008, 1.3),
        (0.001, 1.3),
        (0.003, 1.1),
        (0.005, 1.1),
        (0.010, 1.0),  # looser than every tier
        (None, 1.0),
    ],
)
def test_tolerance_multiplier_tiers(tol, expected):
    assert tolerance_multiplier(tol, DEFAULT_RULES) == expected


def test_tolerance_rules_order_does_not_matter():
    assert tolerance_multiplier(0.0003, list(reversed(DEFAULT_RULES))) == 1.5


def test_tighter_tolerance_raises_price(settings, make_spec):
    loose = price_part(make_spec(tightest_tolerance=0.010), settings).breakdown
    tight = price_part(make_spec(tightest_tolerance=0.0004), settings).breakdown
    assert loose.tolerance_multiplier == 1.0
    assert tight.tolerance_multiplier == 1.5
    assert tight.cycle_minutes == pytest.approx(loose.cycle_minutes * 1.5)


# ----------------------------------------------------------------- setup


def test_setup_amortizes_over_quantity(settings, make_spec):
    b = price_part(make_spec(), settings).breakdown
    prices = [line.unit_price for line in b.lines]
    assert prices == sorted(prices, reverse=True)

    q1, q100 = line_for(b, 1), line_for(b, 100)
    assert q1.setup_per_part == pytest.approx(b.setup_cost)
    assert q100.setup_per_part == pytest.approx(b.setup_cost / 100)
    # The only difference between the two unit prices is the setup share.
    expected_gap = (b.setup_cost - b.setup_cost / 100) * (1 + settings.markup_pct / 100)
    assert q1.unit_price - q100.unit_price == pytest.approx(expected_gap)


# --------------------------------------------------------- minimum order


def test_minimum_order_floor(settings, make_spec):
    tiny = make_spec(
        material_key="delrin",
        stock_x=0.5,
        stock_y=0.5,
        stock_z=0.25,
        tightest_tolerance=None,
        features=Features(),
        finish_treatment=None,
    )
    b = price_part(tiny, settings).breakdown

    q1 = line_for(b, 1)
    assert q1.calc_unit_price * 1 < settings.minimum_order
    assert q1.minimum_applied
    assert q1.total == settings.minimum_order
    assert q1.unit_price == settings.minimum_order  # raised so qty x unit = total

    q10 = line_for(b, 10)
    assert q10.minimum_applied
    assert q10.total == settings.minimum_order
    assert q10.unit_price * 10 == pytest.approx(q10.total)

    # 100 tiny parts at ~$1.03 each are still under the $150 floor.
    assert line_for(b, 100).minimum_applied


def test_minimum_order_not_applied_above_floor(settings, make_spec):
    b = price_part(make_spec(), settings).breakdown
    for line in b.lines:
        assert line.total > settings.minimum_order
        assert not line.minimum_applied
        assert line.unit_price == line.calc_unit_price
        assert line.total == pytest.approx(line.calc_unit_price * line.quantity)


# ------------------------------------------------------------ mm -> inch


def test_mm_spec_prices_same_as_inch_spec(settings, make_spec):
    inch = make_spec()
    mm = make_spec(
        units="mm",
        stock_x=4.0 * 25.4,
        stock_y=2.0 * 25.4,
        stock_z=1.0 * 25.4,
        tightest_tolerance=0.005 * 25.4,
    )
    bi = price_part(inch, settings).breakdown
    bm = price_part(mm, settings).breakdown

    assert bm.part_x_in == pytest.approx(4.0)
    assert bm.stock_volume_in3 == pytest.approx(bi.stock_volume_in3)
    assert bm.tightest_tolerance_in == pytest.approx(0.005)
    assert bm.tolerance_multiplier == bi.tolerance_multiplier
    for li, lm in zip(bi.lines, bm.lines):
        assert lm.unit_price == pytest.approx(li.unit_price)


def test_mm_tolerance_converted_before_tier_lookup(settings, make_spec):
    # 0.02 mm = 0.00079 in -> the 0.001 in tier
    b = price_part(make_spec(units="mm", stock_x=100, stock_y=50, stock_z=25, tightest_tolerance=0.02), settings).breakdown
    assert b.tolerance_multiplier == 1.3


# --------------------------------------------------------------- finishes


def test_finish_match_is_case_insensitive_substring():
    adders = {"anodize": 8.0, "black oxide": 4.0, "passivate": 3.0}
    assert finish_matches("ANODIZE TYPE II, CLEAR", adders) == {"anodize": 8.0}
    assert finish_matches("Black Oxide", adders) == {"black oxide": 4.0}


def test_finish_multiple_matches_are_summed(settings, make_spec):
    b = price_part(make_spec(finish_treatment="Anodize, then passivate"), settings).breakdown
    assert b.finish_matches == {"anodize": 8.0, "passivate": 3.0}
    assert b.finish_cost == 11.0


@pytest.mark.parametrize("treatment", [None, "", "none", "as machined"])
def test_no_finish_costs_nothing(settings, make_spec, treatment):
    b = price_part(make_spec(finish_treatment=treatment), settings).breakdown
    assert b.finish_cost == 0.0
    assert b.finish_matches == {}


# -------------------------------------------------------- missing fields


def test_missing_material_key_blocks_pricing(settings, make_spec):
    result = price_part(make_spec(material_key=None), settings)
    assert not result.ok
    assert result.breakdown is None
    assert result.missing == ["material_key"]


def test_unknown_material_key_blocks_pricing(settings, make_spec):
    result = price_part(make_spec(material_key="unobtainium"), settings)
    assert result.missing == ["material_key"]


def test_missing_stock_size_blocks_pricing(settings, make_spec):
    result = price_part(make_spec(stock_y=None, stock_z=0), settings)
    assert not result.ok
    assert result.missing == ["stock_y", "stock_z"]


def test_all_missing_fields_reported_together(settings, make_spec):
    result = price_part(make_spec(material_key=None, stock_x=None, stock_y=None, stock_z=None), settings)
    assert result.missing == ["material_key", "stock_x", "stock_y", "stock_z"]


def test_missing_quantity_and_tolerance_still_prices(settings, make_spec):
    result = price_part(make_spec(quantity=None, tightest_tolerance=None), settings)
    assert result.ok
    assert result.breakdown.tolerance_multiplier == 1.0


# --------------------------------------------------------- settings-driven


def test_changing_settings_changes_price(settings, make_spec):
    base = price_part(make_spec(), settings).breakdown
    pricier = settings.model_copy(update={"hourly_rate": 190.0, "markup_pct": 0})
    b = price_part(make_spec(), pricier).breakdown
    assert b.machine_cost == pytest.approx(base.machine_cost * 2)
    assert b.setup_cost == pytest.approx(base.setup_cost * 2)
    assert line_for(b, 10).unit_price == pytest.approx(line_for(b, 10).unit_cost)


# ------------------------------------------------------- display rounding


def test_price_rows_multiply_out_exactly(settings, make_spec):
    from decimal import Decimal

    from quoteshop.pricing import price_rows

    b = price_part(make_spec(quantity=37), settings).breakdown
    for row in price_rows(b):
        assert row.unit_price == row.unit_price.quantize(Decimal("0.01"))
        assert row.total == row.unit_price * row.quantity
        line = line_for(b, row.quantity)
        assert abs(float(row.unit_price) - line.unit_price) <= 0.005


def test_price_rows_never_undercut_minimum(settings, make_spec):
    from quoteshop.pricing import price_rows

    # $100 minimum over 3 parts: 33.33 x 3 = 99.99 would undercut, so round up to 33.34.
    s = settings.model_copy(update={"minimum_order": 100.0, "quantity_breaks": [3, 7, 9]})
    tiny = make_spec(material_key="delrin", stock_x=0.5, stock_y=0.5, stock_z=0.25,
                     features=Features(), finish_treatment=None, tightest_tolerance=None)
    rows = {r.quantity: r for r in price_rows(price_part(tiny, s).breakdown)}
    assert rows[3].minimum_applied
    assert str(rows[3].unit_price) == "33.34"
    for r in rows.values():
        assert r.total >= 100


def test_price_rows_exact_minimum_not_bumped(settings, make_spec):
    from quoteshop.pricing import price_rows

    tiny = make_spec(material_key="delrin", stock_x=0.5, stock_y=0.5, stock_z=0.25,
                     features=Features(), finish_treatment=None, tightest_tolerance=None)
    rows = {r.quantity: r for r in price_rows(price_part(tiny, settings).breakdown)}
    assert str(rows[10].unit_price) == "15.00"  # 150 / 10, no float-noise round-up
    assert str(rows[10].total) == "150.00"


def test_price_rows_guard_unflagged_row_just_over_minimum(settings, make_spec):
    """A total a hair over the minimum isn't flagged, but rounding the unit price
    to the nearest cent would land under it. It must round up instead."""
    from quoteshop.pricing import price_rows
    from quoteshop.schema import QuoteLine

    b = price_part(make_spec(), settings).breakdown
    line = QuoteLine(quantity=3, setup_per_part=0, unit_cost=0, calc_unit_price=100.001 / 3,
                     minimum_applied=False, unit_price=100.001 / 3, total=100.001)
    b = b.model_copy(update={"minimum_order": 100.0, "lines": [line]})
    (row,) = price_rows(b)
    assert str(row.unit_price) == "33.34"  # nearest-cent 33.33 x 3 = 99.99 would undercut
    assert row.total >= 100


def test_longer_finish_name_wins():
    adders = {"anodize": 8.0, "hard anodize": 15.0, "passivate": 3.0}
    assert finish_matches("HARD ANODIZE, passivate", adders) == {"hard anodize": 15.0, "passivate": 3.0}
    assert finish_matches("clear anodize", adders) == {"anodize": 8.0}
