"""Cloth-finishing arithmetic: shrinkage, calender, pile and shear.

Finishing decides the hand and dimensions the buyer measures. The
settings stated here -- residual shrinkage after sanforizing,
calender pressure, pile density after raising, blade life on the
shearing machine -- are the numbers a finishing range is set by.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped

C = grouped("production")


@C("initial_shrinkage_bp:bp sanforize_reduction_bp:bp tolerance_bp:bp=300")
def sanforize_residual_shrinkage(values: Values) -> CalcResult:
    """Residual shrinkage left after compressive sanforizing.

    Sanforizing pre-shrinks cloth so the garment does not; what
    remains against the buyer tolerance is the claim risk, stated
    in basis points the lab report already uses.
    """
    initial = values.bp_frac("initial_shrinkage_bp")
    reduction = values.bp_frac("sanforize_reduction_bp")
    tolerance = values.bp_frac("tolerance_bp")
    residual = initial * (1 - reduction)
    return "shrinkage_claim_risk" if residual > tolerance else "within_tolerance", {
        "residual_shrinkage_bp": v.quantize(residual * 10_000, "1"),
        "residual_shrinkage_pct": v.quantize(residual * 100),
        "tolerance_headroom_bp": v.quantize((tolerance - residual) * 10_000, "1"),
    }


@C("nip_force_kn roll_width_m gloss_target_gu")
def calender_pressure_gloss(values: Values) -> CalcResult:
    """Calender nip pressure per metre of roll width for gloss.

    Gloss comes from pressure at the nip spread over the cloth
    width; stating force per metre lets a narrow cloth run the
    same finish as a wide one without re-trialing the range.
    """
    nip_force = values.positive("nip_force_kn")
    roll_width = values.positive("roll_width_m")
    gloss_target = values.positive("gloss_target_gu")
    pressure = nip_force / roll_width
    return "high_gloss" if gloss_target >= 60 else "matte_finish", {
        "nip_pressure_kn_per_m": v.quantize(pressure),
        "force_per_cm_n": v.quantize(nip_force * 10 / roll_width),
        "gloss_target_gu": v.quantize(gloss_target),
    }


@C("pile_height_mm fibres_per_cm2 fabric_gsm")
def raising_pile_density(values: Values) -> CalcResult:
    """Raised pile mass from height, fibre count and cloth weight.

    Raising lifts fibre ends into a pile; its mass share of the
    cloth states whether the finish is a light brush or a fleece
    surface the dye recipe must then colour evenly.
    """
    pile_height = values.positive("pile_height_mm")
    fibres = values.positive("fibres_per_cm2")
    cloth_gsm = values.positive("fabric_gsm")
    pile_gsm = pile_height * fibres / 100
    return "fleece_pile" if pile_gsm > cloth_gsm / 4 else "brushed_surface", {
        "pile_gsm": v.quantize(pile_gsm),
        "pile_share_pct": v.quantize(pile_gsm * 100 / cloth_gsm),
        "total_gsm": v.quantize(cloth_gsm + pile_gsm),
    }


@C("blade_hours cloth_metres_per_hour regrind_cost_cents:m")
def shearing_blade_life(values: Values) -> CalcResult:
    """Cloth metres per shearing blade life and regrind cost rate.

    The shearing blade levels raised pile and dulls by metres run;
    cost per thousand metres is the finishing charge the style
    costing should carry for a sheared surface.
    """
    blade_hours = values.positive("blade_hours")
    metres_hour = values.positive("cloth_metres_per_hour")
    regrind_cost = values.positive_int("regrind_cost_cents")
    metres_per_blade = blade_hours * metres_hour
    return "short_blade_life" if blade_hours < 40 else "blade_life_ok", {
        "metres_per_blade": v.quantize(metres_per_blade, "1"),
        "regrind_cents_per_1000m": ceil(Decimal(regrind_cost) * 1000 / metres_per_blade),
        "blades_per_100km": v.quantize(Decimal(100_000) / metres_per_blade),
    }


@C("cloth_kg gas_mj_per_kg fabric_width_m speed_m_per_minute")
def singeing_gas_use(values: Values) -> CalcResult:
    """Singeing gas per kilogram and per metre of cloth run.

    Singeing burns surface fibre with a gas flame; energy per
    kilogram at the stated range speed is the utility figure the
    finishing cost and the carbon account both consume.
    """
    cloth_kg = values.positive("cloth_kg")
    gas_per_kg = values.positive("gas_mj_per_kg")
    cloth_width = values.positive("fabric_width_m")
    range_speed = values.positive("speed_m_per_minute")
    total_gas = cloth_kg * gas_per_kg
    return "gas_heavy" if gas_per_kg > 3 else "gas_lean", {
        "total_gas_mj": v.quantize(total_gas),
        "gas_mj_per_metre": v.quantize(total_gas / (range_speed * 60) * cloth_width),
        "run_minutes_at_speed": v.quantize(cloth_kg / cloth_width / range_speed * 10),
    }


@C("caustic_kg recovery_bp:bp cloth_kg")
def mercerize_caustic_recovery(values: Values) -> CalcResult:
    """Caustic recovered from mercerizing wash water for reuse.

    Mercerizing strength comes from caustic the wash then dilutes;
    the recovered share is bought once and reused, so net caustic
    per kilogram of cloth is the chemical cost that remains.
    """
    caustic_kg = values.positive("caustic_kg")
    recovery = values.bp_frac("recovery_bp")
    cloth_kg = values.positive("cloth_kg")
    recovered = caustic_kg * recovery
    return "recovery_strong" if recovery >= Decimal("0.7") else "caustic_lost", {
        "recovered_caustic_kg": v.quantize(recovered),
        "net_caustic_kg": v.quantize(caustic_kg - recovered),
        "net_caustic_per_kg_cloth": v.quantize((caustic_kg - recovered) / cloth_kg, "0.0001"),
    }


CLOTH_FINISHING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
