"""Garment laundry arithmetic: load, dose, extraction and drying.

Wash recipes state chemistry; these models judge the machine load
and consumables around them. Load ratio against rated capacity,
enzyme and softener dose on weight of fabric, pumice consumption
over reuse cycles, hydro-extractor moisture against target, dryer
loads in a shift, and bleach dilution from stock strength. Money is
integer cents; doses are exact Decimal products of stated rates.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range

C = grouped("production")


@C("garment_kg machine_capacity_kg liquor_ratio")
def wash_load_ratio(values: Values) -> CalcResult:
    """Machine load against rated capacity, with bath water stated.

    An overloaded washer cannot tumble, so wash effect falls however
    correct the recipe; an underloaded one wastes water, chemical
    and steam per garment. Liquor ratio gives bath litres directly
    from garment weight.
    """
    garment = values.positive("garment_kg")
    capacity = values.positive("machine_capacity_kg")
    liquor = values.positive("liquor_ratio")
    load = pct(garment, capacity)
    return "overloaded" if load > 100 else "underloaded" if load < 60 else "load_optimal", {
        "load_pct": load,
        "bath_litres": v.quantize(garment * liquor, "0.1"),
        "headroom_kg": v.quantize(capacity - garment, "0.1"),
        "garments_at_capacity_note": "capacity is rated dry garment weight",
    }


@C("garment_kg dose_pct_owf bath_litres enzyme_cost_cents_per_kg:i")
def enzyme_dose_plan(values: Values) -> CalcResult:
    """Enzyme dose on weight of fabric, concentration and cost.

    Dose percent on weight of fabric scales with the load, not the
    bath; concentration in the bath is stated beside it because
    enzyme activity answers to both. Cost follows kilograms dosed.
    """
    garment = values.positive("garment_kg")
    dose_pct = values.positive("dose_pct_owf")
    bath = values.positive("bath_litres")
    cost_per_kg = values.positive_int("enzyme_cost_cents_per_kg")
    if dose_pct >= 100:
        raise out_of_range("dose_pct_owf must be below 100", field="dose_pct_owf")
    enzyme_kg = garment * dose_pct / 100
    return "enzyme_dosed", {
        "enzyme_kg": v.quantize(enzyme_kg, "0.001"),
        "concentration_g_per_litre": v.quantize(enzyme_kg * 1000 / bath),
        "liquor_ratio": v.quantize(bath / garment),
        "enzyme_cost_cents": ceil(enzyme_kg * cost_per_kg),
        "cost_per_garment_kg_cents": v.quantize(enzyme_kg * cost_per_kg / garment),
    }


@C("garments:i pumice_kg_per_garment reuse_cycles:i pumice_cost_cents_per_kg:i")
def stone_wash_pumice(values: Values) -> CalcResult:
    """Pumice consumption over reuse cycles, net of recovered stone.

    Pumice is charged per load and recovered for reuse until it
    rounds away. Gross charge overstates consumption; net kilograms
    divide by stated reuse cycles, and cost follows the net figure
    the store actually issues.
    """
    garments = values.positive_int("garments")
    per_garment = values.positive("pumice_kg_per_garment")
    cycles = values.positive_int("reuse_cycles")
    cost_per_kg = values.positive_int("pumice_cost_cents_per_kg")
    gross = Decimal(garments) * per_garment
    net = gross / cycles
    return "pumice_costed", {
        "gross_pumice_kg": v.quantize(gross, "0.1"),
        "net_pumice_kg": v.quantize(net, "0.1"),
        "net_kg_per_garment": v.quantize(net / garments, "0.001"),
        "pumice_cost_cents": ceil(net * cost_per_kg),
    }


@C("wet_kg dryer_capacity_kg cycle_minutes dryers:i shift_minutes:i=480")
def dryer_capacity_plan(values: Values) -> CalcResult:
    """Dryer loads and shift minutes to clear a wet batch.

    Loads round up: a part load still occupies a dryer for a full
    cycle. Minutes needed spread loads across dryers in whole
    cycles, so three loads on two dryers is two cycle times, not
    one and a half.
    """
    wet = values.positive("wet_kg")
    capacity = values.positive("dryer_capacity_kg")
    cycle = values.positive("cycle_minutes")
    dryers = values.positive_int("dryers")
    shift = values.positive_int("shift_minutes")
    loads = ceil(wet / capacity)
    rounds = ceil(Decimal(loads) / dryers)
    minutes_needed = Decimal(rounds) * cycle
    capacity_kg = capacity * dryers * (Decimal(shift) / cycle)
    return "capacity_sufficient" if minutes_needed <= shift else "capacity_shortfall", {
        "loads": loads,
        "rounds": rounds,
        "minutes_needed": v.quantize(minutes_needed, "0.1"),
        "shift_capacity_kg": v.quantize(capacity_kg, "0.1"),
        "utilisation_pct": pct(minutes_needed, Decimal(shift)),
    }


@C("wet_kg dry_kg target_moisture_bp:bp=6000")
def hydro_extractor_moisture(values: Values) -> CalcResult:
    """Moisture content after extraction against a drying target.

    Moisture is water over dry weight, the basis dryer energy
    answers to. Water still to remove is wet weight less the weight
    at target moisture; every kilogram named here is a kilogram the
    dryer does not have to evaporate if extraction improves.
    """
    wet = values.positive("wet_kg")
    dry = values.positive("dry_kg")
    target = values.bp_frac("target_moisture_bp")
    if wet < dry:
        raise out_of_range("wet_kg must be at least dry_kg", field="wet_kg")
    if target < 0 or target > 2:
        raise out_of_range("target_moisture_bp must be inside 0..20000")
    moisture = (wet - dry) / dry
    target_wet = dry * (1 + target)
    to_remove = max(wet - target_wet, Decimal(0))
    return "extraction_sufficient" if moisture <= target else "extraction_shortfall", {
        "moisture_pct": v.quantize(moisture * 100),
        "target_moisture_pct": v.quantize(target * 100),
        "water_held_kg": v.quantize(wet - dry, "0.1"),
        "water_to_remove_kg": v.quantize(to_remove, "0.1"),
        "weight_at_target_kg": v.quantize(target_wet, "0.1"),
    }


@C("garment_kg dose_ml_per_kg bath_litres softener_cost_cents_per_litre:i")
def softener_dose_cost(values: Values) -> CalcResult:
    """Softener dose by garment weight, bath concentration and cost.

    Dose millilitres per kilogram scales with load; concentration
    in the bath states what the fabric actually meets. Both are
    reported because a correct dose in an oversized bath still
    under-softens.
    """
    garment = values.positive("garment_kg")
    dose_ml = values.positive("dose_ml_per_kg")
    bath = values.positive("bath_litres")
    cost_per_litre = values.positive_int("softener_cost_cents_per_litre")
    total_ml = garment * dose_ml
    litres = total_ml / 1000
    return "softener_dosed", {
        "softener_ml": v.quantize(total_ml, "0.1"),
        "softener_litres": v.quantize(litres, "0.001"),
        "concentration_ml_per_litre": v.quantize(total_ml / bath),
        "liquor_ratio": v.quantize(bath / garment),
        "softener_cost_cents": ceil(litres * cost_per_litre),
    }


@C("stock_strength_bp:bp target_strength_bp:bp bath_litres")
def bleach_strength_dilution(values: Values) -> CalcResult:
    """Stock bleach volume to dilute to target bath strength.

    Dilution is exact proportion: stock volume is bath volume times
    target over stock strength. A target at or above stock strength
    cannot be reached by adding water and is refused, not rounded.
    """
    stock = values.bp_frac("stock_strength_bp")
    target = values.bp_frac("target_strength_bp")
    bath = values.positive("bath_litres")
    if stock <= 0 or target <= 0 or target >= stock:
        raise out_of_range("target_strength_bp must be positive and below stock strength")
    stock_litres = bath * target / stock
    return "dilution_planned", {
        "stock_litres": v.quantize(stock_litres),
        "water_litres": v.quantize(bath - stock_litres),
        "dilution_ratio": v.quantize(stock / target),
        "stock_share_pct": pct(stock_litres, bath),
    }


@C("garments:i garment_weight_kg machine_capacity_kg")
def denim_stone_wash_load(values: Values) -> CalcResult:
    """Stone-wash batches and load share for a denim order.

    Denim washes by weight, not pieces: garment count times unit
    weight over rated machine capacity states the batch count, and
    a part batch still occupies a full cycle of water and time.
    """
    garments = values.positive_int("garments")
    unit_kg = values.positive("garment_weight_kg")
    capacity_kg = values.positive("machine_capacity_kg")
    total_kg = Decimal(garments) * unit_kg
    batches = ceil(total_kg / capacity_kg)
    return "wash_overloaded" if total_kg > capacity_kg * batches else "wash_planned", {
        "total_kg": v.quantize(total_kg, "0.1"),
        "batches": batches,
        "kg_per_batch": v.quantize(total_kg / batches, "0.1"),
        "load_pct": v.quantize(total_kg * 100 / (capacity_kg * batches)),
    }


@C("fabric_kg dose_g_per_kg enzyme_rate_cents_per_kg:m")
def denim_enzyme_dose(values: Values) -> CalcResult:
    """Cellulase dose and cost for a denim enzyme wash.

    Dose is stated on weight of fabric, so grams scale with the
    load; cost at the enzyme rate states whether the bio-stone
    route really undercuts pumice on this order.
    """
    fabric_kg = values.positive("fabric_kg")
    dose_g = values.positive("dose_g_per_kg")
    rate_cents = values.positive_int("enzyme_rate_cents_per_kg")
    enzyme_g = fabric_kg * dose_g
    cost_cents = ceil(enzyme_g * rate_cents / 1000)
    return "enzyme_dear" if cost_cents > 50000 else "enzyme_standard", {
        "enzyme_grams": v.quantize(enzyme_g, "0.1"),
        "enzyme_cost_cents": cost_cents,
        "cents_per_kg_fabric": v.quantize(Decimal(cost_cents) / fabric_kg),
    }


@C("bleach_litres neutraliser_g_per_litre")
def denim_bleach_neutraliser(values: Values) -> CalcResult:
    """Neutraliser grams to quench a bleach bath before discharge.

    Residual hypochlorite keeps eating fibre after the wash stops;
    neutraliser dosed per litre of bleach states the quench the
    operator weighs out before the bath drains.
    """
    bleach = values.positive("bleach_litres")
    grams_per_litre = values.positive("neutraliser_g_per_litre")
    total_g = bleach * grams_per_litre
    return "quench_large" if total_g > 5000 else "quench_standard", {
        "neutraliser_grams": v.quantize(total_g, "0.1"),
        "neutraliser_kg": v.quantize(total_g / 1000, "0.001"),
    }


@C("before_cm after_cm tolerance_bp:bp")
def denim_shrinkage_grade(values: Values) -> CalcResult:
    """Wash shrinkage share against the buyer's tolerance.

    Shrinkage is lost length over the pre-wash length; against
    tolerance it decides whether the size spec survives the wash
    recipe or the pattern allowance has to grow.
    """
    before = values.positive("before_cm")
    after = values.positive("after_cm")
    tolerance = values.bp_frac("tolerance_bp")
    if after > before:
        raise out_of_range("after length cannot exceed before length", field="after_cm")
    shrink = (before - after) / before
    return "shrinkage_beyond_tolerance" if shrink > tolerance else "shrinkage_within", {
        "shrinkage_pct": v.quantize(shrink * 100),
        "lost_cm": v.quantize(before - after),
        "tolerance_pct": v.quantize(tolerance * 100),
    }


@C("garments:i minutes_each operators:i")
def denim_whisker_time(values: Values) -> CalcResult:
    """Hand-sanding elapsed hours for whisker and fading work.

    Whiskers are operator-paced, so total minutes over operators
    is elapsed time; against a shift it states whether the dry
    process gates the wash schedule.
    """
    garments = values.positive_int("garments")
    minutes_each = values.positive("minutes_each")
    operators = values.positive_int("operators")
    total_minutes = Decimal(garments) * minutes_each
    elapsed = total_minutes / operators
    return "dry_process_gate" if elapsed > 480 else "dry_process_held", {
        "total_minutes": v.quantize(total_minutes, "0.1"),
        "elapsed_hours": v.quantize(elapsed / 60),
        "garments_per_operator_hour": v.quantize(Decimal(60) / minutes_each),
    }


@C("bath_litres rinses:i garments:i")
def denim_water_per_garment(values: Values) -> CalcResult:
    """Wash and rinse water litres charged to each garment.

    Bath volume times fills (wash plus rinses) over garments is
    the water footprint buyers audit; stated per garment it
    compares recipes without hiding behind batch size.
    """
    bath = values.positive("bath_litres")
    rinses = values.nonnegative_int("rinses")
    garments = values.positive_int("garments")
    total_litres = bath * (1 + rinses)
    per_garment = total_litres / garments
    return "water_heavy" if per_garment > 70 else "water_held", {
        "total_litres": v.quantize(total_litres, "0.1"),
        "litres_per_garment": v.quantize(per_garment, "0.1"),
        "fills": 1 + rinses,
    }


@C("pumice_kg loss_bp:bp cycles:i")
def denim_pumice_reuse(values: Values) -> CalcResult:
    """Pumice remaining after repeated stone-wash cycles.

    Stones lose a share of their mass each cycle to abrasion and
    screening; compounding the retained share states when the
    charge must be topped up to keep the wash effect.
    """
    pumice_kg = values.positive("pumice_kg")
    loss = values.bp_frac("loss_bp")
    cycles = values.positive_int("cycles")
    if loss >= 1:
        raise out_of_range("loss cannot reach the whole charge", field="loss_bp")
    remaining = pumice_kg * (1 - loss) ** cycles
    return "pumice_spent" if remaining < pumice_kg / 2 else "pumice_serviceable", {
        "remaining_kg": v.quantize(remaining, "0.1"),
        "lost_kg": v.quantize(pumice_kg - remaining, "0.1"),
        "retained_pct": v.quantize(remaining * 100 / pumice_kg),
    }


@C("initial_lightness after_lightness target_delta")
def denim_colour_loss(values: Values) -> CalcResult:
    """Lightness gain from washing against the target fade.

    Washing lifts lightness as indigo leaves; the gain against
    the buyer's target delta states whether the recipe under- or
    over-fades before bulk approval is signed.
    """
    initial = values.positive("initial_lightness")
    after = values.positive("after_lightness")
    target = values.positive("target_delta")
    if after < initial:
        raise out_of_range("after lightness cannot fall below initial", field="after_lightness")
    delta = after - initial
    return "fade_beyond_target" if delta > target else "fade_within_target", {
        "lightness_delta": v.quantize(delta),
        "delta_vs_target": v.quantize(delta - target),
        "fade_share_pct": v.quantize(delta * 100 / target),
    }


LAUNDRY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
