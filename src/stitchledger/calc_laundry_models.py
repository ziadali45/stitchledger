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
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")


@C("garment_kg machine_capacity_kg liquor_ratio")
def wash_load_ratio(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "overloaded" if load > 100 else "underloaded" if load < 60 else "load_optimal",
        load_pct=load,
        bath_litres=v.quantize(garment * liquor, "0.1"),
        headroom_kg=v.quantize(capacity - garment, "0.1"),
        garments_at_capacity_note="capacity is rated dry garment weight",
    )


@C("garment_kg dose_pct_owf bath_litres enzyme_cost_cents_per_kg:i")
def enzyme_dose_plan(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "enzyme_dosed",
        enzyme_kg=v.quantize(enzyme_kg, "0.001"),
        concentration_g_per_litre=v.quantize(enzyme_kg * 1000 / bath),
        liquor_ratio=v.quantize(bath / garment),
        enzyme_cost_cents=ceil(enzyme_kg * cost_per_kg),
        cost_per_garment_kg_cents=v.quantize(enzyme_kg * cost_per_kg / garment),
    )


@C("garments:i pumice_kg_per_garment reuse_cycles:i pumice_cost_cents_per_kg:i")
def stone_wash_pumice(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "pumice_costed",
        gross_pumice_kg=v.quantize(gross, "0.1"),
        net_pumice_kg=v.quantize(net, "0.1"),
        net_kg_per_garment=v.quantize(net / garments, "0.001"),
        pumice_cost_cents=ceil(net * cost_per_kg),
    )


@C("wet_kg dryer_capacity_kg cycle_minutes dryers:i shift_minutes:i=480")
def dryer_capacity_plan(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "capacity_sufficient" if minutes_needed <= shift else "capacity_shortfall",
        loads=loads,
        rounds=rounds,
        minutes_needed=v.quantize(minutes_needed, "0.1"),
        shift_capacity_kg=v.quantize(capacity_kg, "0.1"),
        utilisation_pct=pct(minutes_needed, Decimal(shift)),
    )


@C("wet_kg dry_kg target_moisture_bp:bp=6000")
def hydro_extractor_moisture(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "extraction_sufficient" if moisture <= target else "extraction_shortfall",
        moisture_pct=v.quantize(moisture * 100),
        target_moisture_pct=v.quantize(target * 100),
        water_held_kg=v.quantize(wet - dry, "0.1"),
        water_to_remove_kg=v.quantize(to_remove, "0.1"),
        weight_at_target_kg=v.quantize(target_wet, "0.1"),
    )


@C("garment_kg dose_ml_per_kg bath_litres softener_cost_cents_per_litre:i")
def softener_dose_cost(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "softener_dosed",
        softener_ml=v.quantize(total_ml, "0.1"),
        softener_litres=v.quantize(litres, "0.001"),
        concentration_ml_per_litre=v.quantize(total_ml / bath),
        liquor_ratio=v.quantize(bath / garment),
        softener_cost_cents=ceil(litres * cost_per_litre),
    )


@C("stock_strength_bp:bp target_strength_bp:bp bath_litres")
def bleach_strength_dilution(values: Values) -> dict[str, object]:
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
    return verdict_payload(
        "dilution_planned",
        stock_litres=v.quantize(stock_litres),
        water_litres=v.quantize(bath - stock_litres),
        dilution_ratio=v.quantize(stock / target),
        stock_share_pct=pct(stock_litres, bath),
    )


LAUNDRY_MODEL_CALCS: tuple[Calc, ...] = C.calcs
