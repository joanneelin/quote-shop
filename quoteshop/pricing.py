"""Deterministic pricing engine. Pure functions, no I/O.

Every number comes from ShopSettings or PartSpec. Lengths are converted to
inches internally. Money stays unrounded until price_rows(), which does the
display-time rounding for anything a customer sees.
"""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import NamedTuple

from quoteshop.config import MM_PER_IN
from quoteshop.schema import (
    CostBreakdown,
    PartSpec,
    PricingResult,
    QuoteLine,
    ShopSettings,
    ToleranceRule,
)

FEATURE_TYPES = ("holes", "threaded_holes", "pockets", "slots", "chamfers_fillets")


def to_inches(value: float, units: str) -> float:
    return value / MM_PER_IN if units == "mm" else value


def missing_fields(spec: PartSpec, settings: ShopSettings) -> list[str]:
    """Fields that must be filled in before the part can be priced."""
    missing = []
    if not spec.material_key or spec.material_key not in settings.materials:
        missing.append("material_key")
    for name in ("stock_x", "stock_y", "stock_z"):
        value = getattr(spec, name)
        if value is None or value <= 0:
            missing.append(name)
    return missing


def tolerance_multiplier(tightest_in: float | None, rules: list[ToleranceRule]) -> float:
    """First rule (tightest tier first) whose max_tol_in >= the tolerance, else 1.0.

    Rules are sorted by max_tol_in so the result doesn't depend on the order
    the shop typed them in.
    """
    if tightest_in is None:
        return 1.0
    for rule in sorted(rules, key=lambda r: r.max_tol_in):
        if rule.max_tol_in >= abs(tightest_in):
            return rule.multiplier
    return 1.0


def finish_matches(treatment: str | None, adders: dict[str, float]) -> dict[str, float]:
    """Every adder whose name appears in the treatment text (case-insensitive).

    "hard anodize" wins over "anodize", so one finish isn't charged twice.
    """
    if not treatment:
        return {}
    text = treatment.lower()
    found = [name for name in adders if name.lower() in text]
    return {n: adders[n] for n in found if not any(n.lower() in o.lower() for o in found if o != n)}


def quantities(spec: PartSpec, settings: ShopSettings) -> list[int]:
    """Quantity breaks plus the drawing's quantity, sorted and de-duplicated."""
    qtys = {q for q in settings.quantity_breaks if q > 0}
    if spec.quantity and spec.quantity > 0:
        qtys.add(spec.quantity)
    return sorted(qtys)


def price_part(spec: PartSpec, settings: ShopSettings) -> PricingResult:
    missing = missing_fields(spec, settings)
    if missing:
        return PricingResult(missing=missing)

    material = settings.materials[spec.material_key]
    a = settings.stock_allowance_in

    # geometry
    part_x = to_inches(spec.stock_x, spec.units)
    part_y = to_inches(spec.stock_y, spec.units)
    part_z = to_inches(spec.stock_z, spec.units)
    stock_x, stock_y, stock_z = part_x + 2 * a, part_y + 2 * a, part_z + 2 * a
    stock_volume = stock_x * stock_y * stock_z

    # material
    stock_weight = stock_volume * material.density_lb_in3
    material_cost = stock_weight * material.price_per_lb

    # machining time
    removed_volume = stock_volume * settings.removal_fraction
    rough_minutes = removed_volume / material.mrr_in3_min

    fm = settings.feature_minutes
    detail = {t: getattr(spec.features, t) * getattr(fm, t) for t in FEATURE_TYPES}
    detail["other"] = len(spec.features.other) * fm.other_each
    feature_minutes = sum(detail.values())

    tightest_in = (
        to_inches(spec.tightest_tolerance, spec.units)
        if spec.tightest_tolerance is not None
        else None
    )
    multiplier = tolerance_multiplier(tightest_in, settings.tolerance_multipliers)
    cycle_minutes = (rough_minutes + feature_minutes) * multiplier
    machine_cost = cycle_minutes / 60 * settings.hourly_rate

    # finish
    matches = finish_matches(spec.finish_treatment, settings.finish_adders_per_part)
    finish_cost = sum(matches.values())

    # setup, once per order
    setup_cost = settings.setup_minutes_default / 60 * settings.hourly_rate

    per_part = material_cost + machine_cost + finish_cost
    lines = [
        _quote_line(q, per_part, setup_cost, settings.markup_pct, settings.minimum_order)
        for q in quantities(spec, settings)
    ]

    return PricingResult(
        breakdown=CostBreakdown(
            part_x_in=part_x,
            part_y_in=part_y,
            part_z_in=part_z,
            stock_allowance_in=a,
            stock_x_in=stock_x,
            stock_y_in=stock_y,
            stock_z_in=stock_z,
            stock_volume_in3=stock_volume,
            material_key=spec.material_key,
            material_label=material.label,
            density_lb_in3=material.density_lb_in3,
            price_per_lb=material.price_per_lb,
            stock_weight_lb=stock_weight,
            material_cost=material_cost,
            removal_fraction=settings.removal_fraction,
            removed_volume_in3=removed_volume,
            mrr_in3_min=material.mrr_in3_min,
            rough_minutes=rough_minutes,
            feature_minutes_detail=detail,
            feature_minutes=feature_minutes,
            tightest_tolerance_in=tightest_in,
            tolerance_multiplier=multiplier,
            cycle_minutes=cycle_minutes,
            hourly_rate=settings.hourly_rate,
            machine_cost=machine_cost,
            finish_matches=matches,
            finish_cost=finish_cost,
            setup_minutes=settings.setup_minutes_default,
            setup_cost=setup_cost,
            markup_pct=settings.markup_pct,
            minimum_order=settings.minimum_order,
            lines=lines,
        )
    )


def _quote_line(
    q: int, per_part: float, setup_cost: float, markup_pct: float, minimum_order: float
) -> QuoteLine:
    setup_per_part = setup_cost / q
    unit_cost = per_part + setup_per_part
    calc_unit_price = unit_cost * (1 + markup_pct / 100)
    calc_total = calc_unit_price * q
    minimum_applied = calc_total < minimum_order
    total = max(calc_total, minimum_order)
    return QuoteLine(
        quantity=q,
        setup_per_part=setup_per_part,
        unit_cost=unit_cost,
        calc_unit_price=calc_unit_price,
        minimum_applied=minimum_applied,
        # When the minimum order kicks in, raise the unit price so qty x unit = total.
        unit_price=total / q,
        total=total,
    )


# ------------------------------------------------------------ display rounding

CENT = Decimal("0.01")


class PriceRow(NamedTuple):
    quantity: int
    unit_price: Decimal
    total: Decimal
    minimum_applied: bool


def price_rows(breakdown: CostBreakdown) -> list[PriceRow]:
    """Customer-facing prices, rounded to cents so quantity x unit price = total exactly.

    When the minimum order applies, the unit price is rounded up, so the total
    never drops below the minimum.
    """
    minimum = Decimal(str(breakdown.minimum_order))
    rows = []
    for line in breakdown.lines:
        # round(…, 6) drops float noise (15.000000000000002) before rounding to cents
        exact = Decimal(str(round(line.unit_price, 6)))
        unit = exact.quantize(CENT, rounding=ROUND_HALF_UP)
        if line.minimum_applied or unit * line.quantity < minimum:
            unit = exact.quantize(CENT, rounding=ROUND_CEILING)
        rows.append(PriceRow(line.quantity, unit, unit * line.quantity, line.minimum_applied))
    return rows
