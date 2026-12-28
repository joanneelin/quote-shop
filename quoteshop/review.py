"""Helpers for showing a spec and its price, shared by every UI."""

from quoteshop.pricing import FEATURE_TYPES
from quoteshop.quote_pdf import plain_number
from quoteshop.schema import CostBreakdown, PartSpec

FEATURE_LABELS = {
    "holes": "Plain holes",
    "threaded_holes": "Threaded holes",
    "pockets": "Pockets",
    "slots": "Slots",
    "chamfers_fillets": "Chamfers / fillets",
}


def money(x: float) -> str:
    return f"${x:,.2f}"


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


def breakdown_steps(b: CostBreakdown) -> list[tuple[str, str, str]]:
    """(step, how, value) for every number behind the per-part cost."""
    a = b.stock_allowance_in
    fm = " + ".join(f"{FEATURE_LABELS.get(t, 'Other')} {v:g}" for t, v in b.feature_minutes_detail.items() if v) or "none"
    tol = f'{plain_number(b.tightest_tolerance_in)}"' if b.tightest_tolerance_in is not None else "not set"
    finish = ", ".join(f"{n} {money(v)}" for n, v in b.finish_matches.items()) or "no matching finish adder"
    return [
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
