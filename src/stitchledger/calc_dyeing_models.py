"""Dyehouse arithmetic: recipes, dosing, fixation and bath energy.

A dye recipe is stated in the lab as percent on weight of fabric
(owf) for dye and grams per litre for salt and alkali; production
needs kilograms per batch. These models scale the recipe to the
batch, split salt and alkali additions so exhaustion stays level,
adjust for measured colour strength, price the chemicals per
kilogram of fabric, and cost the water and steam the bath consumes.
Liquor ratio is litres of bath per kilogram of fabric throughout.
Money stays integer cents; every other result is exact Decimal.
"""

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


@C("fabric_kg liquor_ratio rinses:i hot_wash_ratio=6")
def wash_off_water(values: Values) -> dict[str, object]:
    """Wash-off and rinse water for a dyed batch, per kg of fabric.

    Reactive dyeing wash-off is where the water goes: one hot wash
    at the stated ratio plus cold rinses at the dyeing ratio.
    Litres per kilogram is the figure effluent consent and water
    costing share, so it is stated beside the batch total.
    """
    fabric = values.positive("fabric_kg")
    ratio = values.positive("liquor_ratio")
    rinses = values.integer("rinses")
    hot_ratio = values.positive("hot_wash_ratio")
    if rinses < 0:
        raise out_of_range("rinses must not be negative", field="rinses")
    hot_litres = fabric * hot_ratio
    rinse_litres = fabric * ratio * rinses
    total = hot_litres + rinse_litres
    return verdict_payload(
        "efficient"
        if total / fabric <= 40
        else "standard"
        if total / fabric <= 60
        else "water_heavy",
        hot_wash_litres=v.quantize(hot_litres, "0.1"),
        rinse_litres=v.quantize(rinse_litres, "0.1"),
        total_litres=v.quantize(total, "0.1"),
        litres_per_kg=v.quantize(total / fabric),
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


@C("bath_litres reuse_cycles:i salt_g_per_litre heating_kwh_per_litre=0.07")
def bath_reuse_saving(values: Values) -> dict[str, object]:
    """Water, salt and heating saved by reusing a standing bath.

    Each reuse cycle saves one bath fill, the salt already dissolved
    in it, and the energy to heat fresh water to dyeing temperature.
    The saving is stated per batch run so it can be weighed against
    the shade-continuity risk a reused bath carries.
    """
    bath = values.positive("bath_litres")
    cycles = values.positive_int("reuse_cycles")
    salt_g = values.decimal("salt_g_per_litre")
    heating = values.decimal("heating_kwh_per_litre")
    return {
        "water_saved_litres": v.quantize(bath * cycles, "0.1"),
        "salt_saved_kg": v.quantize(bath * cycles * salt_g / 1000, "0.001"),
        "heating_saved_kwh": v.quantize(bath * cycles * heating, "0.1"),
        "fills_avoided": cycles,
    }


@C(
    "start_temp_c target_temp_c heat_rate_c_per_minute hold_minutes "
    "cool_rate_c_per_minute drain_minutes=10"
)
def dyeing_cycle_time(values: Values) -> dict[str, object]:
    """Dyeing cycle minutes from heating, hold, cooling and drain.

    Heating and cooling rates, not the hold, usually set machine
    throughput on pale shades. The legs are stated separately so a
    faster heat exchanger can be priced against the minutes it buys.
    A target below the start temperature is a cooling-only cycle and
    the heating leg is zero, never negative.
    """
    start = values.decimal("start_temp_c")
    target = values.positive("target_temp_c")
    heat_rate = values.positive("heat_rate_c_per_minute")
    hold = values.positive("hold_minutes")
    cool_rate = values.positive("cool_rate_c_per_minute")
    drain = values.decimal("drain_minutes")
    rise = max(target - start, Decimal(0))
    fall = max(target - Decimal(40), Decimal(0))
    heating = rise / heat_rate
    cooling = fall / cool_rate
    total = heating + hold + cooling + drain
    return {
        "heating_minutes": v.quantize(heating, "0.1"),
        "hold_minutes": v.quantize(hold, "0.1"),
        "cooling_minutes": v.quantize(cooling, "0.1"),
        "drain_minutes": v.quantize(drain, "0.1"),
        "total_minutes": v.quantize(total, "0.1"),
        "cycles_per_shift": v.quantize(Decimal(480) / total),
    }


@C("bath_litres start_temp_c target_temp_c efficiency_bp:bp=8500")
def steam_for_dye_bath(values: Values) -> dict[str, object]:
    """Steam kilograms to heat a dye bath through a temperature rise.

    Energy is bath litres x 4.186 kJ per degree; steam mass divides
    by the 2.257 MJ/kg latent heat and by boiler/heat-exchanger
    efficiency. The kWh equivalent lets the dyehouse compare steam
    against electric heating on one basis.
    """
    bath = values.positive("bath_litres")
    start = values.decimal("start_temp_c")
    target = values.positive("target_temp_c")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise out_of_range("efficiency_bp must be within 1..10000", field="efficiency_bp")
    rise = target - start
    if rise < 0:
        raise out_of_range("target_temp_c must not be below start_temp_c", field="target_temp_c")
    energy_mj = bath * WATER_KJ_PER_LITRE_DEGREE * rise / 1000
    steam_kg = energy_mj / STEAM_MJ_PER_KG / efficiency
    return {
        "temperature_rise_c": v.quantize(rise, "0.1"),
        "energy_mj": v.quantize(energy_mj, "0.1"),
        "energy_kwh": v.quantize(energy_mj / Decimal("3.6"), "0.1"),
        "steam_kg": v.quantize(steam_kg, "0.1"),
        "steam_kg_per_1000_litres": v.quantize(steam_kg * 1000 / bath, "0.1"),
    }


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


@C("machine_capacity_kg fabric_kg liquor_ratio")
def dye_machine_load_plan(values: Values) -> dict[str, object]:
    """Machine load percentage and bath volume for a fabric batch.

    Jet and overflow machines dye level between roughly 70% and 95%
    of rated fabric capacity: underloaded batches waste water and
    chemicals per kilogram, overloaded batches rope-mark. The bath
    volume at the stated ratio is what the water meter will see.
    """
    capacity = values.positive("machine_capacity_kg")
    fabric = values.positive("fabric_kg")
    ratio = values.positive("liquor_ratio")
    load_pct = pct(fabric, capacity)
    verdict = "overloaded" if load_pct > 100 else "optimal" if load_pct >= 70 else "underloaded"
    return verdict_payload(
        verdict,
        load_pct=load_pct,
        bath_litres=v.quantize(_bath_litres(fabric, ratio), "0.1"),
        headroom_kg=v.quantize(capacity - fabric, "0.1"),
        batches_for_1000kg=v.quantize(Decimal(1000) / fabric),
    )


DYEING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
