"""Yarn arithmetic: count conversion between Ne, Nm, tex and denier, twist multiplier, yarn
diameter, breaking force."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")

# Cotton-count conversion and inch/metre density factors, stated once.


def _tex(ne: Decimal) -> Decimal:
    """Direct count (grams per kilometre) for an English cotton count."""
    return TEX_PER_NE / ne


TEX_PER_NE = Decimal("590.54")


PER_METRE = Decimal("39.3701")


PI = Decimal("3.141592653589793")


@C("ne")
def yarn_count_convert(values: Values) -> dict[str, object]:
    """Convert English cotton count to tex, denier, dtex and Nm."""
    ne = values.positive("ne")
    tex = _tex(ne)
    return verdict_payload(
        "fine" if ne >= 40 else "medium" if ne >= 20 else "coarse",
        ne=v.quantize(ne),
        tex=v.quantize(tex),
        denier=v.quantize(tex * 9),
        dtex=v.quantize(tex * 10),
        nm=v.quantize(Decimal(1000) / tex),
    )


@C("tpi ne")
def twist_multiplier(values: Values) -> dict[str, object]:
    """Twist multiplier from turns per inch and cotton count.

    TM = tpi/sqrt(Ne) normalises twist across counts: under 3.2 is a
    soft hosiery twist, 3.2-4.2 the standard weaving range, above
    4.2 a hard twist that buys strength with torque and cost.
    """
    tpi = values.positive("tpi")
    ne = values.positive("ne")
    multiplier = tpi / ne.sqrt()
    return verdict_payload(
        "soft"
        if multiplier < Decimal("3.2")
        else "standard"
        if multiplier <= Decimal("4.2")
        else "hard",
        twist_multiplier=v.quantize(multiplier, "0.001"),
        turns_per_metre=v.quantize(tpi * PER_METRE, "0.1"),
        helix_turns_per_cm=v.quantize(tpi / Decimal("2.54"), "0.001"),
    )


@C("ne density=1.52 packing_bp:bp=6000")
def yarn_diameter(values: Values) -> dict[str, object]:
    """Yarn diameter from count, fibre density and packing fraction.

    The yarn cross-section is tex/(1000 x density x packing) mm2:
    linear density over the effective density of the packed fibres.
    Cotton packs near 0.60 at density 1.52 g/cm3; a loftier yarn
    states a lower packing fraction and reads thicker at the same
    count, which is what reed and dent calculations need.
    """
    ne = values.positive("ne")
    density = values.positive("density")
    packing = values.bp_frac("packing_bp")
    if packing <= 0 or packing > 1:
        raise out_of_range("packing_bp must be within 1..10000", field="packing_bp")
    tex = _tex(ne)
    area_mm2 = tex / (1000 * density * packing)
    diameter = 2 * (area_mm2 / PI).sqrt()
    return {
        "tex": v.quantize(tex),
        "area_mm2": v.quantize(area_mm2, "0.0001"),
        "diameter_mm": v.quantize(diameter, "0.001"),
        "diameter_inch": v.quantize(diameter / Decimal("25.4"), "0.0001"),
    }


@C("ne tenacity_cn_per_tex")
def yarn_breaking_force(values: Values) -> dict[str, object]:
    """Single-yarn breaking force from count and tenacity.

    Breaking force in centinewtons is tenacity (cN/tex) times tex.
    Under 12 cN/tex the yarn is weak for weaving warp, 12-18 is the
    standard carded range, above 18 is combed or synthetic strength
    that can carry a lighter construction.
    """
    ne = values.positive("ne")
    tenacity = values.positive("tenacity_cn_per_tex")
    tex = _tex(ne)
    force_cn = tenacity * tex
    return verdict_payload(
        "weak" if tenacity < 12 else "standard" if tenacity <= 18 else "strong",
        tex=v.quantize(tex),
        breaking_force_cn=v.quantize(force_cn, "0.1"),
        breaking_force_kgf=v.quantize(force_cn / Decimal("980.665"), "0.001"),
        quality_length_km=v.quantize(tenacity, "0.1"),
    )


YARN_MODEL_CALCS: tuple[Calc, ...] = C.calcs
