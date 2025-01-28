"""Textile arithmetic: yarn counts, fabric construction and machine output.

The garment calculators elsewhere start from a stated GSM or SMV.
These models derive those inputs from the construction itself: yarn
count conversions between the indirect (Ne, Nm) and direct (tex,
denier) systems, fabric weight and cover from ends/picks and counts,
warp and weft consumption from crimp and width, and loom or knitting
machine output from speed and density. Constants are stated once:
tex = 590.54 / Ne for cotton count, one inch is 39.3701 picks per
metre at one pick per inch, and cover uses Peirce's relation
K = K1 + K2 - K1*K2/28. Every result is exact Decimal arithmetic;
square roots use Decimal.sqrt at context precision, never float.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")

# Cotton-count conversion and inch/metre density factors, stated once.
TEX_PER_NE = Decimal("590.54")
PER_METRE = Decimal("39.3701")
PI = Decimal("3.141592653589793")


def _tex(ne: Decimal) -> Decimal:
    """Direct count (grams per kilometre) for an English cotton count."""
    return TEX_PER_NE / ne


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


@C("epi ppi warp_ne weft_ne crimp_bp:bp=500")
def fabric_gsm_construction(values: Values) -> dict[str, object]:
    """Fabric GSM derived from ends/picks per inch and yarn counts.

    Each direction contributes density x tex grams per square metre
    (23.25 = 39.3701 x 590.54 / 1000); crimp lengthens both yarns, so
    the flat sum is scaled by one plus the crimp fraction. The warp
    and weft shares are stated separately because a construction that
    misses its GSM target is usually heavy in one direction only.
    """
    epi = values.positive("epi")
    ppi = values.positive("ppi")
    warp_ne = values.positive("warp_ne")
    weft_ne = values.positive("weft_ne")
    crimp = values.bp_frac("crimp_bp")
    factor = Decimal("23.25") * (1 + crimp)
    warp_gsm = factor * epi / warp_ne
    weft_gsm = factor * ppi / weft_ne
    total = warp_gsm + weft_gsm
    return verdict_payload(
        "light" if total < 120 else "medium" if total <= 220 else "heavy",
        gsm=v.quantize(total),
        warp_gsm=v.quantize(warp_gsm),
        weft_gsm=v.quantize(weft_gsm),
        warp_share_pct=pct(warp_gsm, total),
    )


@C("epi ppi warp_ne weft_ne")
def cover_factor(values: Values) -> dict[str, object]:
    """Peirce cover factor from thread density and yarn count.

    K1 = epi/sqrt(warp Ne) and K2 = ppi/sqrt(weft Ne); the fabric
    cover K = K1 + K2 - K1*K2/28 discounts the overlap where warp and
    weft cross. Below 18 the cloth is open, 18-24 is the balanced
    shirting range, above 24 the construction is tight and weaving
    efficiency usually suffers before the cover gain is worth it.
    """
    epi = values.positive("epi")
    ppi = values.positive("ppi")
    warp_ne = values.positive("warp_ne")
    weft_ne = values.positive("weft_ne")
    warp_cover = epi / warp_ne.sqrt()
    weft_cover = ppi / weft_ne.sqrt()
    total = warp_cover + weft_cover - warp_cover * weft_cover / 28
    return verdict_payload(
        "open" if total < 18 else "balanced" if total <= 24 else "tight",
        warp_cover=v.quantize(warp_cover),
        weft_cover=v.quantize(weft_cover),
        cover_factor=v.quantize(total),
        cover_pct=pct(total, Decimal(28)),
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


@C("fabric_length_m crimp_bp:bp waste_bp:bp=200")
def warp_length_required(values: Values) -> dict[str, object]:
    """Warp beam length for a fabric length, with crimp and waste.

    Warp yarn travels the crimped path, so beam length is fabric
    length scaled by crimp, then by weaving waste (beam ends, knots
    and loom stops). The extra metres are stated because they are
    bought and sized but never leave in the cloth.
    """
    length = values.positive("fabric_length_m")
    crimp = values.bp_frac("crimp_bp")
    waste = values.bp_frac("waste_bp")
    crimped = length * (1 + crimp)
    beam = crimped * (1 + waste)
    return {
        "fabric_length_m": v.quantize(length),
        "crimped_length_m": v.quantize(crimped),
        "beam_length_m": v.quantize(beam),
        "extra_m": v.quantize(beam - length),
        "extra_pct": pct(beam - length, length),
    }


@C("ppi width_cm length_m weft_ne")
def weft_consumption(values: Values) -> dict[str, object]:
    """Weft yarn length and weight woven into a fabric length.

    Picks per metre is ppi x 39.3701; each pick spans the fabric
    width, so total weft kilometres times tex gives kilograms. The
    per-metre figure is the costing input: weft cost per fabric
    metre is weft_kg_per_m times the yarn price per kilogram.
    """
    ppi = values.positive("ppi")
    width_cm = values.positive("width_cm")
    length = values.positive("length_m")
    weft_ne = values.positive("weft_ne")
    picks = ppi * PER_METRE * length
    weft_km = picks * (width_cm / 100) / 1000
    weft_kg = weft_km * _tex(weft_ne) / 1000
    return {
        "picks_total": ceil(picks),
        "weft_km": v.quantize(weft_km, "0.001"),
        "weft_kg": v.quantize(weft_kg, "0.001"),
        "weft_kg_per_m": v.quantize(weft_kg / length, "0.0001"),
    }


@C("length_m width_cm gsm")
def fabric_roll_weight(values: Values) -> dict[str, object]:
    """Roll weight from length, width and GSM, with metres per kg."""
    length = values.positive("length_m")
    width_cm = values.positive("width_cm")
    gsm = values.positive("gsm")
    kg_per_metre = gsm * (width_cm / 100) / 1000
    weight = length * kg_per_metre
    return verdict_payload(
        "light" if gsm < 120 else "medium" if gsm <= 220 else "heavy",
        roll_weight_kg=v.quantize(weight, "0.001"),
        kg_per_metre=v.quantize(kg_per_metre, "0.0001"),
        metres_per_kg=v.quantize(Decimal(1) / kg_per_metre),
        area_m2=v.quantize(length * width_cm / 100),
    )


@C("net_width_cm allowance_cm pieces:i length_m")
def seam_allowance_consumption(values: Values) -> dict[str, object]:
    """Extra fabric bought for seam allowances across a piece count.

    ``allowance_cm`` is the allowance on one side; the cut width
    carries it twice. The extra area over the run is what pattern
    engineering can win back by narrowing allowances where the seam
    construction allows it, stated in square metres and percent.
    """
    net_width = values.positive("net_width_cm")
    allowance = values.decimal("allowance_cm")
    pieces = values.positive_int("pieces")
    length = values.positive("length_m")
    gross_width = net_width + 2 * allowance
    net_area = net_width / 100 * length * pieces
    gross_area = gross_width / 100 * length * pieces
    return {
        "gross_width_cm": v.quantize(gross_width),
        "net_area_m2": v.quantize(net_area),
        "gross_area_m2": v.quantize(gross_area),
        "extra_area_m2": v.quantize(gross_area - net_area),
        "extra_pct": pct(gross_area - net_area, net_area),
    }


@C("repeat_cm garment_length_cm garments:i")
def stripe_repeat_waste(values: Values) -> dict[str, object]:
    """Length lost matching a stripe or check repeat per garment.

    A matched garment consumes whole repeats: the cut length rounds
    up to the next repeat boundary, and the difference is waste the
    marker cannot recover. A repeat that divides the garment length
    wastes nothing; the verdict names how much of the cloth the
    matching costs across the run.
    """
    repeat = values.positive("repeat_cm")
    garment = values.positive("garment_length_cm")
    garments = values.positive_int("garments")
    repeats = ceil(garment / repeat)
    cut_length = repeat * repeats
    waste_each = cut_length - garment
    waste_pct = pct(waste_each, cut_length)
    return verdict_payload(
        "matched" if waste_each == 0 else "minor" if waste_pct <= 5 else "costly",
        repeats_per_garment=repeats,
        cut_length_cm=v.quantize(cut_length),
        waste_per_garment_cm=v.quantize(waste_each),
        waste_pct=waste_pct,
        run_waste_m=v.quantize(waste_each * garments / 100),
    )


@C("gsm density=1.50 porosity_bp:bp=7000")
def fabric_thickness(values: Values) -> dict[str, object]:
    """Fabric thickness from GSM, fibre density and porosity.

    Solid fibre thickness is gsm/(1000 x density) mm; the cloth is
    mostly air, so dividing by the solid fraction (one minus
    porosity) gives the measured thickness a press or fusing line
    sees. Porosity near 0.70 is typical for woven cotton.
    """
    gsm = values.positive("gsm")
    density = values.positive("density")
    porosity = values.bp_frac("porosity_bp")
    if porosity >= 1:
        raise out_of_range("porosity_bp must be below 10000", field="porosity_bp")
    solid_mm = gsm / (1000 * density)
    thickness = solid_mm / (1 - porosity)
    return {
        "solid_thickness_mm": v.quantize(solid_mm, "0.001"),
        "thickness_mm": v.quantize(thickness, "0.001"),
        "bulk_cm3_per_g": v.quantize(thickness * 1000 / gsm, "0.001"),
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


@C("rpm:i ppi efficiency_bp:bp hours=8")
def loom_production(values: Values) -> dict[str, object]:
    """Loom output in metres from speed, pick density and efficiency.

    Picks inserted per hour is rpm x 60 x efficiency; dividing by
    picks per metre (ppi x 39.3701) gives metres per hour. The
    theoretical figure at full efficiency is stated beside the
    planned one so the efficiency loss is a number, not a footnote.
    """
    rpm = values.positive_int("rpm")
    ppi = values.positive("ppi")
    efficiency = values.bp_frac("efficiency_bp")
    hours = values.positive("hours")
    if efficiency <= 0:
        raise out_of_range("efficiency_bp must be positive", field="efficiency_bp")
    picks_per_metre = ppi * PER_METRE
    theoretical = Decimal(rpm * 60) / picks_per_metre
    planned = theoretical * efficiency
    return {
        "picks_per_hour": ceil(Decimal(rpm * 60) * efficiency),
        "theoretical_m_per_hour": v.quantize(theoretical),
        "metres_per_hour": v.quantize(planned),
        "metres_per_shift": v.quantize(planned * hours),
        "efficiency_loss_m": v.quantize((theoretical - planned) * hours),
    }


@C("feeders:i rpm:i courses_per_cm efficiency_bp:bp hours=8 width_m=1.8 gsm=180")
def knitting_production(values: Values) -> dict[str, object]:
    """Circular knitting output from feeders, speed and course density.

    Each revolution lays one course per feeder, so courses per hour
    is feeders x rpm x 60 x efficiency; dividing by courses per
    metre gives fabric metres. Course density is the lever buyers
    feel as GSM: tightening it slows output metre for metre.
    """
    feeders = values.positive_int("feeders")
    rpm = values.positive_int("rpm")
    courses_per_cm = values.positive("courses_per_cm")
    efficiency = values.bp_frac("efficiency_bp")
    hours = values.positive("hours")
    width_m = values.positive("width_m")
    gsm = values.positive("gsm")
    if efficiency <= 0:
        raise out_of_range("efficiency_bp must be positive", field="efficiency_bp")
    courses_per_hour = Decimal(feeders * rpm * 60) * efficiency
    metres_per_hour = courses_per_hour / (courses_per_cm * 100)
    return {
        "courses_per_hour": ceil(courses_per_hour),
        "metres_per_hour": v.quantize(metres_per_hour),
        "metres_per_shift": v.quantize(metres_per_hour * hours),
        "kg_per_shift": v.quantize(metres_per_hour * hours * width_m * gsm / 1000, "0.1"),
    }


TEXTILE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
