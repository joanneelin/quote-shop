"""Run real extraction on the sample drawings and compare with the expected specs.

Needs ANTHROPIC_API_KEY (paid) or GEMINI_API_KEY (has a free tier) and makes
one or two API calls per drawing.

Run:  python fixtures/check_real_extraction.py

M4 is done when the REQUIRED fields (material, units, stock size, quantity)
match on every sample. Other differences are reported for the README.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from quoteshop import config  # noqa: E402
from quoteshop.extract import ExtractionError, extract, load_mock_spec  # noqa: E402
from quoteshop.schema import PartSpec  # noqa: E402

SAMPLES = ("bracket", "spacer", "plate")
REQUIRED = ("material_key", "units", "stock size", "quantity")
OTHER = (
    "part_name", "part_number", "revision", "material", "tightest_tolerance",
    "features", "surface_finish", "finish_treatment",
)


def _close(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) <= 1e-6 * max(1.0, abs(b))


def compare(expected: PartSpec, actual: PartSpec) -> tuple[list[str], list[str]]:
    """Return (required-field mismatches, other-field mismatches)."""
    required = []
    for field in ("material_key", "units", "quantity"):
        if getattr(actual, field) != getattr(expected, field):
            required.append(f"{field}: expected {getattr(expected, field)!r}, got {getattr(actual, field)!r}")
    # The envelope's axis order is a convention, so compare sorted sizes.
    exp_dims = sorted([expected.stock_x, expected.stock_y, expected.stock_z])
    act_dims = [actual.stock_x, actual.stock_y, actual.stock_z]
    if None in act_dims or not all(_close(a, e) for a, e in zip(sorted(act_dims), exp_dims)):
        required.append(f"stock size: expected {exp_dims}, got {act_dims}")

    other = []
    for field in OTHER:
        exp, act = getattr(expected, field), getattr(actual, field)
        same = _close(act, exp) if isinstance(exp, float) else act == exp
        if not same:
            other.append(f"{field}: expected {exp!r}, got {act!r}")
    return required, other


def main() -> int:
    if config.is_mock():
        print("Mock mode is on (QUOTESHOP_MOCK=1 or no API key). Set a key in .env to run this.")
        return 2

    failed = False
    for name in SAMPLES:
        expected = load_mock_spec(config.FIXTURES_DIR / f"sample_spec_{name}.json")
        pdf = (config.FIXTURES_DIR / f"sample_{name}.pdf").read_bytes()
        print(f"\n== {name} ==")
        try:
            actual = extract(pdf, "application/pdf")
        except ExtractionError as e:
            print(f"  ERROR: {e}")
            failed = True
            continue
        required, other = compare(expected, actual)
        failed |= bool(required)
        print("  required fields: " + ("OK" if not required else "MISMATCH"))
        for line in required:
            print(f"    ✗ {line}")
        for line in other:
            print(f"    · {line}")
        if actual.uncertain_fields:
            print(f"    uncertain: {actual.uncertain_fields}")

    print("\nRESULT: " + ("FAIL, required fields wrong on at least one sample" if failed else f"PASS ({', '.join(REQUIRED)} correct on all samples)"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
