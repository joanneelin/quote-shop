"""Pydantic models shared by extraction, pricing, the UI and the quote PDF."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------- part spec


class Tolerance(BaseModel):
    feature: str  # e.g. "bore Ø0.500"
    plus: float  # in drawing units
    minus: float


class Features(BaseModel):
    holes: int = 0
    threaded_holes: int = 0
    pockets: int = 0
    slots: int = 0
    chamfers_fillets: int = 0
    other: list[str] = []  # free text, e.g. "knurl", "engraving"


class PartSpec(BaseModel):
    part_name: str | None
    part_number: str | None
    revision: str | None
    units: Literal["in", "mm"]
    material: str | None  # as written on the drawing, e.g. "AL 6061-T6"
    material_key: str | None  # normalized key into settings.materials, e.g. "al_6061"
    stock_x: float | None  # overall envelope, drawing units
    stock_y: float | None
    stock_z: float | None
    quantity: int | None
    tolerances: list[Tolerance] = []
    tightest_tolerance: float | None  # smallest +/- value, drawing units
    features: Features
    surface_finish: str | None  # e.g. "125 Ra"
    finish_treatment: str | None  # e.g. "anodize clear", "black oxide"
    notes: list[str] = []
    uncertain_fields: list[str] = []  # field names the model was not sure about


# ------------------------------------------------------------ shop settings


class Material(BaseModel):
    label: str
    density_lb_in3: float = Field(gt=0)
    price_per_lb: float = Field(ge=0)
    mrr_in3_min: float = Field(gt=0)  # material removal rate


class FeatureMinutes(BaseModel):
    holes: float = Field(1.0, ge=0)
    threaded_holes: float = Field(2.0, ge=0)
    pockets: float = Field(6.0, ge=0)
    slots: float = Field(4.0, ge=0)
    chamfers_fillets: float = Field(0.5, ge=0)
    other_each: float = Field(5.0, ge=0)


class ToleranceRule(BaseModel):
    max_tol_in: float = Field(gt=0)
    multiplier: float = Field(gt=0)


class ShopSettings(BaseModel):
    shop_name: str
    hourly_rate: float
    setup_minutes_default: float
    markup_pct: float
    stock_allowance_in: float
    minimum_order: float
    quote_valid_days: int
    lead_time_text: str
    materials: dict[str, Material]
    feature_minutes: FeatureMinutes
    removal_fraction: float
    tolerance_multipliers: list[ToleranceRule]
    finish_adders_per_part: dict[str, float]
    quantity_breaks: list[int]
    customized: list[str] = []  # fields the shop entered itself; the rest are still examples
    theme: Literal["system", "light", "dark"] = "system"


# ------------------------------------------------------------------ pricing


class QuoteLine(BaseModel):
    quantity: int
    setup_per_part: float  # setup_cost / Q
    unit_cost: float  # before markup
    calc_unit_price: float  # unit_cost with markup, before the minimum order floor
    minimum_applied: bool
    unit_price: float  # price shown to the customer: total / Q
    total: float


class CostBreakdown(BaseModel):
    """Every intermediate value, so the UI can show how each number was reached."""

    # geometry (inches)
    part_x_in: float
    part_y_in: float
    part_z_in: float
    stock_allowance_in: float
    stock_x_in: float
    stock_y_in: float
    stock_z_in: float
    stock_volume_in3: float

    # material
    material_key: str
    material_label: str
    density_lb_in3: float
    price_per_lb: float
    stock_weight_lb: float
    material_cost: float

    # machining time
    removal_fraction: float
    removed_volume_in3: float
    mrr_in3_min: float
    rough_minutes: float
    feature_minutes_detail: dict[str, float]  # feature type -> minutes
    feature_minutes: float
    tightest_tolerance_in: float | None
    tolerance_multiplier: float
    cycle_minutes: float
    hourly_rate: float
    machine_cost: float

    # finish
    finish_matches: dict[str, float]  # adder name -> $ per part
    finish_cost: float

    # setup (once per order)
    setup_minutes: float
    setup_cost: float

    # pricing
    markup_pct: float
    minimum_order: float
    lines: list[QuoteLine]


class PricingResult(BaseModel):
    """Either a breakdown, or the list of fields needed before pricing can run."""

    breakdown: CostBreakdown | None = None
    missing: list[str] = []

    @property
    def ok(self) -> bool:
        return self.breakdown is not None


# -------------------------------------------------------------------- quote


class Quote(BaseModel):
    quote_number: str  # Q-YYYYMMDD-###
    quote_date: date
    valid_until: date
    customer_name: str = ""
    customer_email: str = ""
    spec: PartSpec
    settings: ShopSettings  # snapshot at quote time
    breakdown: CostBreakdown
