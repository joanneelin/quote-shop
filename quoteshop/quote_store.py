"""Create, number and save quotes as quotes/<quote_number>.json."""

import re
from datetime import date, timedelta
from pathlib import Path

from quoteshop import config
from quoteshop.schema import CostBreakdown, PartSpec, Quote, ShopSettings


def _quotes_dir(quotes_dir: Path | None) -> Path:
    return quotes_dir or config.QUOTES_DIR


def next_quote_number(today: date, quotes_dir: Path | None = None) -> str:
    """Q-YYYYMMDD-### with ### one past the highest number saved that day."""
    prefix = f"Q-{today:%Y%m%d}-"
    pattern = re.compile(re.escape(prefix) + r"(\d{3,})")
    d = _quotes_dir(quotes_dir)
    seqs = [int(m.group(1)) for p in d.glob(f"{prefix}*.json") if (m := pattern.fullmatch(p.stem))] if d.exists() else []
    return f"{prefix}{max(seqs, default=0) + 1:03d}"


def build_quote(
    number: str,
    today: date,
    spec: PartSpec,
    settings: ShopSettings,
    breakdown: CostBreakdown,
    customer_name: str = "",
    customer_email: str = "",
) -> Quote:
    return Quote(
        quote_number=number,
        quote_date=today,
        valid_until=today + timedelta(days=settings.quote_valid_days),
        customer_name=customer_name.strip(),
        customer_email=customer_email.strip(),
        spec=spec,
        settings=settings,
        breakdown=breakdown,
    )


def create_quote(
    spec: PartSpec,
    settings: ShopSettings,
    breakdown: CostBreakdown,
    customer_name: str = "",
    customer_email: str = "",
    today: date | None = None,
    quotes_dir: Path | None = None,
) -> Quote:
    """Build a quote with the next free number and save it."""
    today = today or date.today()
    d = _quotes_dir(quotes_dir)
    d.mkdir(parents=True, exist_ok=True)
    while True:
        number = next_quote_number(today, d)
        quote = build_quote(number, today, spec, settings, breakdown, customer_name, customer_email)
        try:
            # "x" mode fails if the file exists, so two quotes can't share a number.
            with open(d / f"{quote.quote_number}.json", "x") as f:
                f.write(quote.model_dump_json(indent=2) + "\n")
            return quote
        except FileExistsError:
            continue


def load_quote(quote_number: str, quotes_dir: Path | None = None) -> Quote:
    return Quote.model_validate_json((_quotes_dir(quotes_dir) / f"{quote_number}.json").read_text())
