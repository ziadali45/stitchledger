"""Exact calculator arithmetic shared by declared calculators.

Percent, ratio, ceiling and floor over Decimal, paired-list length
checks and the named constants model rows may state. The safe
expression evaluator behind declared rows lives in
:mod:`stitchledger.calc_model_expr`.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from stitchledger import validate as v
from stitchledger.errors import fail


def pct(part: Decimal, whole: Decimal) -> Decimal:
    if whole == 0:
        fail("division_by_zero", "denominator must not be zero")
    return v.quantize(part * 100 / whole)


def ratio(part: Decimal, whole: Decimal, places: str = "0.0001") -> Decimal:
    if whole == 0:
        fail("division_by_zero", "denominator must not be zero")
    return v.quantize(part / whole, places)


def paired_lengths(
    left: list[Decimal] | list[int], right: list[Decimal] | list[int], names: str
) -> int:
    """Refuse paired lists of different lengths; return the common length."""
    if len(left) != len(right):
        fail(
            "length_mismatch",
            f"{names} must have the same number of entries ({len(left)} != {len(right)})",
        )
    return len(left)


def ceil(value: Decimal) -> int:
    """Smallest whole unit at or above ``value`` (pieces, cents, people)."""
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def floor(value: Decimal) -> int:
    """Largest whole unit at or below ``value``."""
    return int(value.to_integral_value(rounding=ROUND_FLOOR))


# Cotton-count conversion and inch/metre density factors, stated once
# for every yarn and fabric-construction calculator.
TEX_PER_NE = Decimal("590.54")
# Specific heat of water and latent heat of steam: heating one litre
# by one degree takes 4.186 kJ; condensing one kilogram of steam
# releases about 2.257 MJ at atmospheric pressure.
WATER_KJ_PER_LITRE_DEGREE = Decimal("4.186")
STEAM_MJ_PER_KG = Decimal("2.257")
KJ_PER_KWH = Decimal(3600)
PER_METRE = Decimal("39.3701")
PI = Decimal("3.141592653589793")
CM_PER_INCH = Decimal("2.54")
# Grey-scale colourfastness grade to approximate delta-E, the
# conventional paired-comparison equivalents used in lab reports.
GREY_SCALE_DELTA_E = {
    Decimal("5"): Decimal("0.0"),
    Decimal("4.5"): Decimal("0.8"),
    Decimal("4"): Decimal("1.7"),
    Decimal("3.5"): Decimal("2.5"),
    Decimal("3"): Decimal("3.4"),
    Decimal("2.5"): Decimal("4.8"),
    Decimal("2"): Decimal("6.8"),
    Decimal("1.5"): Decimal("9.6"),
    Decimal("1"): Decimal("13.6"),
}

# Named exact constants declared model rows may reference.
MODEL_CONSTANTS = {
    "TEX_PER_NE": TEX_PER_NE,
    "WATER_KJ_PER_LITRE_DEGREE": WATER_KJ_PER_LITRE_DEGREE,
    "STEAM_MJ_PER_KG": STEAM_MJ_PER_KG,
    "KJ_PER_KWH": KJ_PER_KWH,
    "PER_METRE": PER_METRE,
    "PI": PI,
    "CM_PER_INCH": CM_PER_INCH,
    "GREY_SCALE_DELTA_E": GREY_SCALE_DELTA_E,
}


def bath_litres(fabric_kg: Decimal, liquor_ratio: Decimal) -> Decimal:
    """Bath volume for a fabric weight at a stated liquor ratio."""
    return fabric_kg * liquor_ratio


def tex_from_ne(ne: Decimal) -> Decimal:
    """Direct count (grams per kilometre) for an English cotton count."""
    return TEX_PER_NE / ne


def poisson_acceptance(sample_size: int, accept_no: int, defect_rate: Decimal) -> Decimal:
    """Poisson probability of accepting a lot at a true defect rate.

    One home for the approximation the AQL, rectifying and switching
    arithmetic share; ``defect_rate`` is a fraction, not a percent.
    """
    lam = Decimal(sample_size) * defect_rate
    if lam == 0:
        return Decimal(1)
    term = (-lam).exp()
    prob = term
    # Declared rows hand integral Decimals; the count is whole either way.
    for k in range(1, int(accept_no) + 1):
        term = term * lam / k
        prob += term
    return prob


# Acklam's rational approximation coefficients for the inverse normal
# CDF, stated as exact decimal text. The approximation error is below
# 1e-8 absolute over the probability range calculators state
# (1e-6..1-1e-6); tests pin it against published quantiles, so the
# bound is evidence, not a claim. Binary float never enters: the
# rational form evaluates in Decimal at context precision.
_NORMAL_A = tuple(
    Decimal(text)
    for text in (
        "-3.969683028665376e+01",
        "2.209460984245205e+02",
        "-2.759285104469687e+02",
        "1.383577518672690e+02",
        "-3.066479806614716e+01",
        "2.506628277459239e+00",
    )
)
_NORMAL_B = tuple(
    Decimal(text)
    for text in (
        "-5.447609879822406e+01",
        "1.615858368580409e+02",
        "-1.556989798598866e+02",
        "6.680131188771972e+01",
        "-1.328068155288572e+01",
    )
)
_NORMAL_C = tuple(
    Decimal(text)
    for text in (
        "-7.784894002430293e-03",
        "-3.223964580411365e-01",
        "-2.400758277161838e+00",
        "-2.549732539343734e+00",
        "4.374664141464968e+00",
        "2.938163982698783e+00",
    )
)
_NORMAL_D = tuple(
    Decimal(text)
    for text in (
        "7.784695709041462e-03",
        "3.224671290700398e-01",
        "2.445134137142996e+00",
        "3.754408661907416e+00",
    )
)


def _poly(coeffs: tuple[Decimal, ...], value: Decimal) -> Decimal:
    result = coeffs[0]
    for coeff in coeffs[1:]:
        result = result * value + coeff
    return result


def normal_quantile(probability: Decimal) -> Decimal:
    """Standard-normal quantile (z score) at a stated probability.

    One home for the service-level arithmetic the newsvendor,
    lead-time and sigma calculators share. Probabilities outside
    (0, 1) refuse loudly instead of clamping to a finite z.
    """
    if not 0 < probability < 1:
        fail("bad_probability", f"probability {probability} must be inside (0, 1)")
    low = Decimal("0.02425")
    if probability < low:
        root = (-2 * probability.ln()).sqrt()
        return _poly(_NORMAL_C, root) / (_poly(_NORMAL_D, root) * root + 1)
    if probability > 1 - low:
        root = (-2 * (1 - probability).ln()).sqrt()
        return -_poly(_NORMAL_C, root) / (_poly(_NORMAL_D, root) * root + 1)
    offset = probability - Decimal("0.5")
    return (
        _poly(_NORMAL_A, offset * offset)
        * offset
        / (_poly(_NORMAL_B, offset * offset) * offset * offset + 1)
    )


def atan_degrees(ratio: Decimal) -> Decimal:
    """Arctangent of a Decimal ratio, answered in degrees.

    Decimal has no atan, so the angle is computed by two half-angle
    reductions into the Taylor series' fast range, all in Decimal at
    context precision; the residual is far below the 0.001-degree
    quantum callers state. Sign follows the ratio.
    """
    if ratio == 0:
        return Decimal(0)
    sign = Decimal(-1) if ratio < 0 else Decimal(1)
    value = abs(ratio)
    complement = value > 1
    if complement:
        value = 1 / value
    for _ in range(2):
        value = value / (1 + (1 + value * value).sqrt())
    term = value
    total = value
    power = value
    for step in range(3, 40, 2):
        power *= value * value
        term = power / step
        total = total - term if (step // 2) % 2 else total + term
        if term < Decimal("1e-30"):
            break
    angle = total * 4
    if complement:
        angle = PI / 2 - angle
    return sign * angle * 180 / PI
