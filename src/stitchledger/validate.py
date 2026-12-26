"""Input validation: one home for parsing and range rules.

Every parser fails loudly with a typed error. Money is integer cents
(buyer currency for buyer-linked rows, USD for factory money);
decimal quantities (metres, minutes, kilograms) are exact ``Decimal`` and
are stored as text so no binary float ever touches a quantity. Decimal
text is plain notation only (``12``, ``12.5``, ``-0.5``): underscores,
scientific notation and infinities refuse, so stored text always reads
back as the quantity that was stated.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from stitchledger.errors import fail, out_of_range, unusable

_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,63}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DECIMAL_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")
# C0 controls other than tab/newline, plus DEL: never legitimate in a
# name, code or note, and they corrupt CSV cells, audit detail text
# and terminal rendering downstream. Refused at the one text gate.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# A stated quantity needs at most this many digits; beyond it the
# value is a paste error or an attack on Decimal context limits
# (quantize raises InvalidOperation), not a factory quantity.
_MAX_DECIMAL_DIGITS = 30
# Stored dates drive board arithmetic (ageing buckets, due windows);
# years outside this band overflow timedelta maths at the extremes
# and no order, certificate or roster legitimately states them.
_MIN_YEAR, _MAX_YEAR = 1900, 2200


def require_text(value: object, field: str, *, max_len: int = 200) -> str:
    if not isinstance(value, str) or not value.strip():
        fail("blank_field", f"{field} must be a non-blank text", field=field)
    text = value.strip()
    if _CONTROL_RE.search(text):
        fail("control_character", f"{field} contains control characters", field=field)
    if len(text) > max_len:
        fail("field_too_long", f"{field} exceeds {max_len} characters", field=field)
    return text


def optional_text(value: object, field: str, *, max_len: int = 200) -> str:
    if value is None or value == "":
        return ""
    return require_text(value, field, max_len=max_len)


def require_code(value: object, field: str = "code") -> str:
    text = require_text(value, field, max_len=64)
    if not _CODE_RE.match(text):
        fail(
            "bad_code",
            f"{field} {text!r} must use letters, digits, '.', '_', '-' or '/'",
            field=field,
        )
    return text


def require_email(value: object, field: str = "email") -> str:
    text = require_text(value, field, max_len=254)
    if not _EMAIL_RE.match(text):
        fail("bad_email", f"{field} {text!r} is not an email address", field=field)
    return text


def parse_int(value: object, field: str) -> int:
    if isinstance(value, bool):
        fail("bad_integer", f"{field} must be an integer", field=field)
    if isinstance(value, int):
        if abs(value) >= 10**18:
            fail("bad_integer", f"{field} exceeds the supported integer range", field=field)
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
        # Digit cap before int(): an unbounded digit string hits
        # Python's conversion limit as a bare ValueError, not the
        # typed refusal every other bad input answers.
        if len(value.strip().lstrip("+-")) > 18:
            fail("bad_integer", f"{field} exceeds the supported integer range", field=field)
        return int(value.strip())
    fail("bad_integer", f"{field} must be an integer, got {value!r}", field=field)


def require_range(value: int, field: str, low: int, high: int) -> int:
    if not low <= value <= high:
        raise out_of_range(f"{field} must be between {low} and {high}, got {value}", field=field)
    return value


def int_range(value: object, field: str, low: int, high: int) -> int:
    """Parse an integer parameter and range-check it in one home."""
    return require_range(parse_int(value, field), field, low, high)


def int_ranges(**specs: tuple[object, int, int]) -> tuple[int, ...]:
    """Several integer parameters range-checked as one declared table.

    Each entry names its field once -- ``horizon_days=(value, 1, 52)``
    -- and entries validate in stated order, so the first refusal
    is the one the sequential checks would have raised, with the
    same code, message and field.
    """
    return tuple(int_range(value, field, low, high) for field, (value, low, high) in specs.items())


def positive_int(value: object, field: str, *, high: int = 10_000_000) -> int:
    return require_range(parse_int(value, field), field, 1, high)


def nonnegative_int(value: object, field: str, *, high: int = 10_000_000) -> int:
    return require_range(parse_int(value, field), field, 0, high)


def parse_decimal(value: object, field: str) -> Decimal:
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int) and not isinstance(value, bool):
        result = Decimal(value)
    elif isinstance(value, str) and _DECIMAL_RE.match(value.strip()):
        digits = value.strip().lstrip("+-").replace(".", "").lstrip("0")
        if len(digits) > _MAX_DECIMAL_DIGITS:
            fail(
                "bad_decimal",
                f"{field} exceeds {_MAX_DECIMAL_DIGITS} significant digits",
                field=field,
            )
        result = Decimal(value.strip())
    elif isinstance(value, str):
        raise unusable(
            "bad_decimal", f"{field} must be a plain decimal number, got {value!r}", field=field
        )
    else:
        fail("bad_decimal", f"{field} must be a decimal number", field=field)
    if not result.is_finite():
        fail("bad_decimal", f"{field} must be finite", field=field)
    if len(result.as_tuple().digits) > _MAX_DECIMAL_DIGITS:
        fail(
            "bad_decimal", f"{field} exceeds {_MAX_DECIMAL_DIGITS} significant digits", field=field
        )
    return result


def decimal_range(
    value: object, field: str, low: str, high: str, *, allow_zero: bool = False
) -> Decimal:
    result = parse_decimal(value, field)
    low_d, high_d = Decimal(low), Decimal(high)
    if result < low_d or result > high_d or (result == 0 and not allow_zero and low_d == 0):
        bound = "positive" if low_d == 0 and not allow_zero else f"between {low} and {high}"
        raise out_of_range(f"{field} must be {bound}, got {result}", field=field)
    return result


def decimal_ranges(
    **specs: tuple[object, str, str] | tuple[object, str, str, bool],
) -> tuple[Decimal, ...]:
    """Several decimal parameters range-checked as one declared table.

    Each entry is ``field=(value, low, high)``, with a fourth
    ``True`` where zero is a stated quantity rather than an absent
    one. Entries validate in stated order, so refusals keep the
    code, message and field of the sequential checks.
    """
    checked: list[Decimal] = []
    for field, spec in specs.items():
        value, low, high = spec[0], spec[1], spec[2]
        checked.append(
            decimal_range(value, field, low, high, allow_zero=len(spec) > 3 and bool(spec[3]))
        )
    return tuple(checked)


def parse_money_cents(value: object, field: str) -> int:
    """Parse a USD amount like ``12.34`` into exact integer cents.

    Fractional cents (``12.345``) are refused rather than rounded.
    """
    amount = parse_decimal(value, field)
    cents = amount * 100
    if cents != cents.to_integral_value():
        fail("fractional_cents", f"{field} {value!r} has fractional cents", field=field)
    return int(cents)


def money_range(value: object, field: str, *, allow_zero: bool = False) -> int:
    cents = parse_money_cents(value, field)
    low = 0 if allow_zero else 1
    if cents < low or cents > 100_000_000_00:
        raise out_of_range(f"{field} is outside the supported money range", field=field)
    return cents


def format_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_date(value: object, field: str) -> date:
    """Strict YYYY-MM-DD only: compact and week dates refuse.

    ``date.fromisoformat`` also accepts ``20260331`` and
    ``2026-W14-2``; stored text and string comparisons assume the
    one canonical shape, so anything else is a typed refusal.
    """
    if isinstance(value, date) and not isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and _DATE_RE.match(value.strip()):
        try:
            parsed = date.fromisoformat(value.strip())
        except ValueError:
            parsed = None
    else:
        parsed = None
    if parsed is not None:
        if not _MIN_YEAR <= parsed.year <= _MAX_YEAR:
            fail(
                "bad_date", f"{field} year must be between {_MIN_YEAR} and {_MAX_YEAR}", field=field
            )
        return parsed
    fail("bad_date", f"{field} must be an ISO date (YYYY-MM-DD)", field=field)


def require_choice(value: object, field: str, choices: tuple[str, ...]) -> str:
    text = require_text(value, field, max_len=64)
    if text not in choices:
        fail(
            "bad_choice", f"{field} must be one of {', '.join(choices)}, got {text!r}", field=field
        )
    return text


def bp_range(value: object, field: str) -> int:
    """Basis points: 0..10000, where 10000 is 100 percent."""
    return require_range(parse_int(value, field), field, 0, 10_000)


def bp_fraction(value: object, field: str) -> Decimal:
    """Basis points as an exact Decimal fraction, validated once here.

    Efficiency and overhead rates state bp at the boundary and work
    as fractions inside; converting in one home keeps the 10_000
    divisor and its validation from drifting between domain rules.
    """
    return Decimal(bp_range(value, field)) / Decimal(10_000)


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so user search text matches literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def quantize(value: Decimal, places: str = "0.01") -> Decimal:
    """Quantize half-up: the one rounding mode for money and percents.

    Decimal's context default is half-even, which would round an
    exact half-cent differently from the SQL ``dec_round`` reports;
    stating half-up here keeps calculator, domain and report
    arithmetic in agreement at every boundary.
    """
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def percent_text(part: int, whole: int, *, zero: str = "0.00") -> str:
    """Exact percentage text for integer counts; zero denominator is
    the caller's declared answer, never a silent division error."""
    if whole <= 0:
        return zero
    return str(quantize(Decimal(part * 100) / Decimal(whole)))
