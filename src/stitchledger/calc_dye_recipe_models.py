"""Dye recipe arithmetic: recipe scale, salt and alkali dosing, colour strength, shade
correction, fixation yield, chemical cost, pH, hardness."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")

# Specific heat of water and latent heat of steam, stated once:
# heating one litre by one degree takes 4.186 kJ; condensing one
# kilogram of steam releases about 2.257 MJ at atmospheric pressure.
WATER_KJ_PER_LITRE_DEGREE = Decimal("4.186")
STEAM_MJ_PER_KG = Decimal("2.257")


def _bath_litres(fabric_kg: Decimal, liquor_ratio: Decimal) -> Decimal:
    """Bath volume for a fabric weight at a stated liquor ratio."""
    return fabric_kg * liquor_ratio


@C("fabric_kg dye_pct_owf salt_g_per_litre alkali_g_per_litre liquor_ratio")
def dye_recipe_scale(values: Values) -> dict[str, object]:
    """Scale a lab recipe to batch kilograms of dye, salt and alkali.

    Dye is percent on weight of fabric; salt and alkali are grams
    per litre of bath, so they scale with bath volume, not fabric
    weight. Confusing the two bases is the classic recipe error:
    doubling fabric at the same liquor ratio doubles both, but
    tightening the ratio cuts salt and alkali while dye is unchanged.
    """
    fabric = values.positive("fabric_kg")
    dye_pct = values.positive("dye_pct_owf")
    salt_g = values.decimal("salt_g_per_litre")
    alkali_g = values.decimal("alkali_g_per_litre")
    ratio = values.positive("liquor_ratio")
    bath = _bath_litres(fabric, ratio)
    return {
        "bath_litres": v.quantize(bath, "0.1"),
        "dye_kg": v.quantize(fabric * dye_pct / 100, "0.001"),
        "salt_kg": v.quantize(bath * salt_g / 1000, "0.001"),
        "alkali_kg": v.quantize(bath * alkali_g / 1000, "0.001"),
        "chemical_kg_per_kg_fabric": v.quantize(
            (fabric * dye_pct / 100 + bath * (salt_g + alkali_g) / 1000) / fabric, "0.0001"
        ),
    }


@C("bath_litres target_g_per_litre additions:i interval_minutes=10")
def salt_dosing_plan(values: Values) -> dict[str, object]:
    """Split salt into timed additions for level exhaustion.

    Salt drives dye onto cotton; adding it all at once strikes the
    shade unlevel. Three or more additions at a stated interval is
    the gradual profile; fewer is a strike risk the verdict names.
    The dosing span runs from first to last addition, so the cycle
    plan can place fixation after the final addition lands.
    """
    bath = values.positive("bath_litres")
    target = values.positive("target_g_per_litre")
    additions = values.positive_int("additions")
    interval = values.positive("interval_minutes")
    total_kg = bath * target / 1000
    per_addition = total_kg / additions
    return verdict_payload(
        "gradual" if additions >= 3 else "strike_risk",
        total_salt_kg=v.quantize(total_kg, "0.001"),
        per_addition_kg=v.quantize(per_addition, "0.001"),
        dosing_span_minutes=v.quantize(interval * (additions - 1), "0.1"),
        dosing_rate_kg_per_minute=v.quantize(per_addition / interval, "0.0001"),
    )


@C("fabric_kg liquor_ratio soda_ash_g_per_litre fixation_minutes temp_c")
def alkali_fixation_plan(values: Values) -> dict[str, object]:
    """Soda ash quantity and fixation window for reactive dyeing.

    Fixation needs alkali, time and temperature together: 45 minutes
    or more inside 55-65 C is the standard window. Outside it the
    verdict says which leg is short, because extending time does not
    rescue a cold bath and heat does not rescue a short fixation.
    """
    fabric = values.positive("fabric_kg")
    ratio = values.positive("liquor_ratio")
    soda_g = values.positive("soda_ash_g_per_litre")
    minutes = values.positive("fixation_minutes")
    temp = values.positive("temp_c")
    bath = _bath_litres(fabric, ratio)
    soda_kg = bath * soda_g / 1000
    in_window = Decimal(55) <= temp <= Decimal(65)
    if in_window and minutes >= 45:
        verdict = "fixation_window"
    elif not in_window:
        verdict = "temperature_outside_window"
    else:
        verdict = "fixation_too_short"
    return verdict_payload(
        verdict,
        bath_litres=v.quantize(bath, "0.1"),
        soda_ash_kg=v.quantize(soda_kg, "0.001"),
        soda_ash_g_per_kg_fabric=v.quantize(soda_kg * 1000 / fabric, "0.1"),
        fixation_minutes=v.quantize(minutes, "0.1"),
    )


@C("standard_strength_bp:bp batch_strength_bp:bp recipe_dye_kg")
def colour_strength_adjust(values: Values) -> dict[str, object]:
    """Adjust dye weight for measured batch colour strength.

    A batch at 9500 bp strength carries 95% of standard colour, so
    the recipe weight scales by standard/batch. Within two percent
    the batch is matched and no adjustment is worth the weighing
    error; outside it the adjusted weight and change are stated.
    """
    standard = values.bp_frac("standard_strength_bp")
    batch = values.bp_frac("batch_strength_bp")
    recipe = values.positive("recipe_dye_kg")
    if standard <= 0 or batch <= 0:
        raise out_of_range("strength must be positive")
    adjusted = recipe * standard / batch
    change_pct = pct(adjusted - recipe, recipe)
    return verdict_payload(
        "matched" if abs(change_pct) <= 2 else "increase_dye" if change_pct > 0 else "reduce_dye",
        adjusted_dye_kg=v.quantize(adjusted, "0.001"),
        change_kg=v.quantize(adjusted - recipe, "0.001"),
        change_pct=change_pct,
        batch_strength_pct=pct(batch, standard),
    )


@C("delta_e tolerance=1 sensitivity_pct_per_unit dye_kg")
def shade_correction_addition(values: Values) -> dict[str, object]:
    """Dye addition to correct an off-shade batch toward tolerance.

    The lab states a sensitivity: percent extra dye per unit of
    delta-E above tolerance. Inside tolerance nothing is added;
    beyond delta-E 3 the batch is a strip-and-redye decision, not
    an addition, and the verdict refuses to pretend otherwise.
    """
    delta = values.decimal("delta_e")
    tolerance = values.positive("tolerance")
    sensitivity = values.positive("sensitivity_pct_per_unit")
    dye = values.positive("dye_kg")
    excess = delta - tolerance
    if delta > 3:
        verdict = "strip_and_redye"
    elif excess <= 0:
        verdict = "within_tolerance"
    else:
        verdict = "addition_needed"
    addition_pct = max(excess, Decimal(0)) * sensitivity
    return verdict_payload(
        verdict,
        excess_delta_e=v.quantize(max(excess, Decimal(0)), "0.001"),
        addition_pct=v.quantize(addition_pct),
        addition_kg=v.quantize(dye * addition_pct / 100, "0.001"),
        corrected_dye_kg=v.quantize(dye * (1 + addition_pct / 100), "0.001"),
    )


@C("dye_kg exhaustion_bp:bp fixation_bp:bp")
def fixation_yield(values: Values) -> dict[str, object]:
    """Overall dye yield from exhaustion and fixation fractions.

    Exhaustion is dye leaving the bath onto fabric; fixation is the
    exhausted dye that bonds rather than hydrolysing. Yield is the
    product, and the unfixed remainder is the coloured effluent load
    wash-off must remove. Either fraction alone flatters the process.
    """
    dye = values.positive("dye_kg")
    exhaustion = values.bp_frac("exhaustion_bp")
    fixation = values.bp_frac("fixation_bp")
    if exhaustion > 1 or fixation > 1:
        raise out_of_range("exhaustion and fixation must be within 10000 bp")
    fixed = dye * exhaustion * fixation
    unfixed = dye - fixed
    yield_pct = pct(fixed, dye)
    return verdict_payload(
        "high_yield" if yield_pct >= 75 else "standard" if yield_pct >= 60 else "low_yield",
        fixed_dye_kg=v.quantize(fixed, "0.001"),
        unfixed_dye_kg=v.quantize(unfixed, "0.001"),
        yield_pct=yield_pct,
        hydrolysed_kg=v.quantize(dye * exhaustion * (1 - fixation), "0.001"),
        bath_residual_kg=v.quantize(dye * (1 - exhaustion), "0.001"),
    )


@C(
    "fabric_kg dye_kg dye_price_cents_per_kg:m salt_kg salt_price_cents_per_kg:m "
    "alkali_kg alkali_price_cents_per_kg:m"
)
def chemical_cost_per_kg_fabric(values: Values) -> dict[str, object]:
    """Dye, salt and alkali cost of a batch in exact cents per kg.

    Prices are integer cents per kilogram of chemical; each leg is
    rounded to whole cents once, at the leg, so the batch total is
    the sum a stores ledger would post. Dye share is stated because
    salt and alkali are cheap enough that a rising share means the
    recipe, not the market, moved.
    """
    fabric = values.positive("fabric_kg")
    legs = []
    for amount_name, price_name in (
        ("dye_kg", "dye_price_cents_per_kg"),
        ("salt_kg", "salt_price_cents_per_kg"),
        ("alkali_kg", "alkali_price_cents_per_kg"),
    ):
        amount = values.decimal(amount_name)
        price_cents = Decimal(values.integer(price_name))
        legs.append((amount * price_cents).quantize(Decimal("1")))
    dye_cents, salt_cents, alkali_cents = legs
    total = dye_cents + salt_cents + alkali_cents
    return {
        "dye_cents": int(dye_cents),
        "salt_cents": int(salt_cents),
        "alkali_cents": int(alkali_cents),
        "total_cents": int(total),
        "cents_per_kg_fabric": v.quantize(total / fabric),
        "dye_share_pct": pct(dye_cents, total) if total else Decimal("0.00"),
    }


@C("bath_litres current_ph target_ph dose_ml_per_litre_per_ph=0.5")
def ph_adjustment_dose(values: Values) -> dict[str, object]:
    """Acid or alkali dose to move bath pH by a stated lab factor.

    pH is logarithmic, so this is not chemistry from first
    principles: the lab states millilitres per litre per pH unit for
    the actual bath chemistry, and the model scales it to the bath.
    Direction is named because dosing acid into an alkali correction
    is the expensive mistake. Within 0.1 pH, no dose is advised.
    """
    bath = values.positive("bath_litres")
    current = values.decimal("current_ph")
    target = values.decimal("target_ph")
    factor = values.positive("dose_ml_per_litre_per_ph")
    if not (0 <= current <= 14 and 0 <= target <= 14):
        raise out_of_range("pH must be within 0..14")
    delta = target - current
    dose_ml = bath * abs(delta) * factor
    verdict = (
        "no_dose" if abs(delta) <= Decimal("0.1") else "add_alkali" if delta > 0 else "add_acid"
    )
    return verdict_payload(
        verdict,
        ph_delta=v.quantize(delta, "0.01"),
        dose_ml=v.quantize(dose_ml, "0.1"),
        dose_litres=v.quantize(dose_ml / 1000, "0.001"),
    )


@C("bath_litres hardness_mg_per_litre sequestrant_mg_per_mg=0.5")
def water_hardness_softening(values: Values) -> dict[str, object]:
    """Sequestrant dose to bind hardness in a dye bath fill.

    Hardness is milligrams per litre as calcium carbonate; the
    sequestrant factor is milligrams of product per milligram of
    hardness from the chemical supplier's sheet. Above 150 mg/L the
    water is hard enough that softening at source usually beats
    dosing every bath, and the verdict says so.
    """
    bath = values.positive("bath_litres")
    hardness = values.decimal("hardness_mg_per_litre")
    factor = values.positive("sequestrant_mg_per_mg")
    dose_kg = bath * hardness * factor / 1_000_000
    return verdict_payload(
        "soft" if hardness < 60 else "moderate" if hardness <= 150 else "hard",
        hardness_load_kg=v.quantize(bath * hardness / 1_000_000, "0.001"),
        sequestrant_kg=v.quantize(dose_kg, "0.001"),
        sequestrant_g_per_litre=v.quantize(dose_kg * 1000 / bath, "0.0001"),
    )


DYE_RECIPE_CALCS: tuple[Calc, ...] = C.calcs
