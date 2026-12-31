"""Load and save shop settings as JSON."""

import json
from pathlib import Path

from quoteshop import config
from quoteshop.schema import ShopSettings

# Example values. The UI shows them as gray placeholders and prices with them until
# the shop enters its own.
DEFAULT_SETTINGS: dict = {
    "shop_name": "Your Shop Name",
    "hourly_rate": 95.0,
    "setup_minutes_default": 45,
    "markup_pct": 20,
    "stock_allowance_in": 0.125,
    "minimum_order": 150.0,
    "quote_valid_days": 30,
    "lead_time_text": "2-3 weeks ARO",
    "materials": {  # rough starting prices, for the shop to replace with what it pays
        "al_6061": {"label": "Aluminum 6061", "density_lb_in3": 0.098, "price_per_lb": 4.50, "mrr_in3_min": 2.0},
        "al_7075": {"label": "Aluminum 7075", "density_lb_in3": 0.102, "price_per_lb": 7.50, "mrr_in3_min": 1.8},
        "ss_304": {"label": "Stainless 304", "density_lb_in3": 0.289, "price_per_lb": 5.00, "mrr_in3_min": 0.4},
        "ss_316": {"label": "Stainless 316", "density_lb_in3": 0.289, "price_per_lb": 6.50, "mrr_in3_min": 0.35},
        "steel_1018": {"label": "Steel 1018", "density_lb_in3": 0.284, "price_per_lb": 1.50, "mrr_in3_min": 0.8},
        "steel_4140": {"label": "Alloy steel 4140", "density_lb_in3": 0.284, "price_per_lb": 2.50, "mrr_in3_min": 0.6},
        "brass_360": {"label": "Brass 360", "density_lb_in3": 0.307, "price_per_lb": 7.00, "mrr_in3_min": 2.5},
        "copper_110": {"label": "Copper 110", "density_lb_in3": 0.323, "price_per_lb": 9.00, "mrr_in3_min": 1.0},
        "ti_6al4v": {"label": "Titanium Ti-6Al-4V", "density_lb_in3": 0.16, "price_per_lb": 30.00, "mrr_in3_min": 0.2},
        "delrin": {"label": "Delrin (acetal plastic)", "density_lb_in3": 0.051, "price_per_lb": 6.00, "mrr_in3_min": 3.0},
    },
    "feature_minutes": {"holes": 1.0, "threaded_holes": 2.0, "pockets": 6.0, "slots": 4.0, "chamfers_fillets": 0.5, "other_each": 5.0},
    "removal_fraction": 0.4,
    "tolerance_multipliers": [
        {"max_tol_in": 0.0005, "multiplier": 1.5},
        {"max_tol_in": 0.001, "multiplier": 1.3},
        {"max_tol_in": 0.005, "multiplier": 1.1},
    ],
    "finish_adders_per_part": {"anodize": 8.0, "black oxide": 4.0, "powder coat": 12.0, "passivate": 3.0},
    "quantity_breaks": [1, 10, 25, 100],
}


# Settings that start as gray examples in the UI, with their labels.
PLACEHOLDER_FIELDS = {
    "shop_name": "Shop name",
    "hourly_rate": "Hourly rate",
    "markup_pct": "Markup",
    "setup_minutes_default": "Setup time",
    "minimum_order": "Minimum order",
    "lead_time_text": "Lead time",
    "materials": "Materials",
}


def default_settings() -> ShopSettings:
    return ShopSettings.model_validate(DEFAULT_SETTINGS)


def load_settings(path: Path | None = None) -> ShopSettings:
    """Read settings.json, creating it from defaults on first run."""
    path = path or config.SETTINGS_PATH
    if not path.exists():
        settings = default_settings()
        save_settings(settings, path)
        return settings
    return parse_settings(json.loads(path.read_text()))


def parse_settings(data: dict) -> ShopSettings:
    if isinstance(data, dict) and "customized" not in data:  # file from before this was tracked
        data["customized"] = [f for f in PLACEHOLDER_FIELDS if f in data and data[f] != DEFAULT_SETTINGS[f]]
    return ShopSettings.model_validate(data)


def save_settings(settings: ShopSettings, path: Path | None = None) -> None:
    """Write atomically so a crash mid-save can't leave a half-written file."""
    path = path or config.SETTINGS_PATH
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(settings.model_dump(mode="json"), indent=2) + "\n")
    tmp.replace(path)
