"""Fastness and durability arithmetic for the testing laboratory.

Colour fastness, zipper cycles, elastic recovery and dimensional
stability are graded against buyer minima. These calculators state
the margin over the minimum and the cycles or washes a specimen
survives, so a borderline result is a number before it is a claim.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("quality")


@C("grade min_grade washes:i")
def wash_fastness_margin(values: Values) -> CalcResult:
    """Colour-change grade margin over the buyer minimum after washing.

    Fastness grades run one to five in half steps; the margin in
    grade points over the minimum, held over the stated wash count,
    is what a retest dispute is settled with.
    """
    grade = values.positive("grade")
    min_grade = values.positive("min_grade")
    wash_count = values.positive_int("washes")
    if grade > 5 or min_grade > 5:
        raise out_of_range("fastness grades run to 5 at most", field="grade")
    grade_margin = grade - min_grade
    return "fastness_fail" if grade_margin < 0 else "fastness_pass", {
        "grade_margin": v.quantize(grade_margin),
        "half_steps_over_minimum": ceil(grade_margin * 2),
        "washes_tested": wash_count,
    }


@C("stretched_cm recovered_cm original_cm cycles:i")
def elastic_recovery_cycles(values: Values) -> CalcResult:
    """Elastic recovery share after the stated stretch cycles.

    Elastic that does not recover leaves waistbands loose; recovery
    is the regained length over the stretch applied, measured after
    cycling rather than on the first pull.
    """
    stretched = values.positive("stretched_cm")
    recovered = values.positive("recovered_cm")
    original = values.positive("original_cm")
    cycle_count = values.positive_int("cycles")
    if stretched <= original:
        raise out_of_range("stretched_cm must exceed original_cm", field="stretched_cm")
    recovery_share = (stretched - recovered) / (stretched - original)
    return "elastic_tired" if recovery_share < Decimal("0.9") else "elastic_recovers", {
        "recovery_pct": v.quantize(recovery_share * 100),
        "permanent_growth_cm": v.quantize(recovered - original),
        "cycles_tested": cycle_count,
    }


@C("before_cm after_cm washes:i tolerance_bp:bp=300")
def dimensional_stability_cycles(values: Values) -> CalcResult:
    """Dimensional change after washing against the tolerance.

    Shrinkage or growth after the stated wash count is the fit the
    customer keeps; change beyond tolerance in either direction is
    a returns reason, not a laboratory footnote.
    """
    before = values.positive("before_cm")
    after = values.positive("after_cm")
    wash_count = values.positive_int("washes")
    tolerance = values.bp_frac("tolerance_bp")
    change_share = (after - before) / before
    verdict = (
        "shrunk" if change_share < -tolerance else "grown" if change_share > tolerance else "stable"
    )
    return verdict, {
        "change_pct": v.quantize(change_share * 100),
        "change_cm": v.quantize(after - before),
        "change_per_wash_pct": v.quantize(change_share * 100 / wash_count, "0.0001"),
    }


@C("pilling_grade min_grade box_cycles:i")
def pilling_box_cycles(values: Values) -> CalcResult:
    """Pilling grade after the stated box cycles against minimum.

    Pilling is graded after tumbling in the pilling box; grade
    margin at the stated cycles is the appearance the garment keeps
    after the wear the box simulates.
    """
    pilling_grade = values.positive("pilling_grade")
    min_grade = values.positive("min_grade")
    box_cycles = values.positive_int("box_cycles")
    if pilling_grade > 5:
        raise out_of_range("pilling grades run to 5 at most", field="pilling_grade")
    return "pills" if pilling_grade < min_grade else "surface_clean", {
        "grade_margin": v.quantize(pilling_grade - min_grade),
        "box_cycles": box_cycles,
        "grade_per_1000_cycles": v.quantize(pilling_grade * 1000 / box_cycles),
    }


C.pairs(
    "rain-hood-coverage|hood_brim_cm face_width_cm|positive,positive|"
    "hood_sheds hood_short a>=b/2|coverage_ratio ratio 0.001|"
    "Hood brim projection against face width for rain shedding."
)


C.models(
    "perspiration-fastness-margin|acid_grade alkaline_grade min_grade|"
    "acid_grade:positive:acid_grade,alkaline_grade:positive:alkaline_grade,"
    "min_grade:positive:min_grade|worst_grade=min(acid_grade, alkaline_grade)|"
    "perspiration_fail perspiration_pass worst_grade < min_grade|"
    "worst_grade=v.quantize(worst_grade);grade_spread=v.quantize(abs(acid_grade - "
    "alkaline_grade));margin_over_minimum=v.quantize(worst_grade - min_grade)|Worst of acid "
    "and alkaline perspiration grades against minimum.~Perspiration fastness is tested in acid "
    "and alkaline solutions and the worse result governs, averaging the two would pass cloth "
    "that fails on the skin chemistry it actually meets.",
    "light-fastness-exposure|exposure_hours grade_loss_per_100h min_grade start_grade=5|"
    "exposure_hours:positive:exposure_hours,loss_rate:positive:grade_loss_per_100h,"
    "min_grade:positive:min_grade,start_grade:positive:start_grade|remaining=start_grade - "
    "loss_rate * exposure_hours / 100;hours_to_minimum=(start_grade - min_grade) * 100 / "
    "loss_rate|faded_below_minimum colour_holds remaining < min_grade|"
    "remaining_grade=v.quantize(remaining);hours_to_minimum=v.quantize(hours_to_minimum, '1');"
    "grade_lost=v.quantize(start_grade - remaining)|Grade remaining after stated light "
    "exposure at a fading rate.~Display and window exposure fade cloth by the hour, projecting "
    "the grade at the stated exposure against the minimum states how long a garment can hang "
    "before the colour claim expires.",
    "zipper-cycle-life|cycles_tested required_cycles:i failures:i|"
    "cycles_tested:positive:cycles_tested,required_cycles:positive_int:required_cycles,"
    "failure_count:integer:failures|cycle_margin=cycles_tested - required_cycles|"
    "zipper_short_lived zipper_durable cycle_margin < 0 or failure_count|"
    "cycle_margin=v.quantize(cycle_margin, '1');life_multiple=v.quantize(cycles_tested / "
    "required_cycles, '0.0001');failures_in_sample=failure_count|Zipper cycle life margin and "
    "failure share in the sample.~A zip is cycled open and closed to the buyer requirement, "
    "the margin over required cycles and the failures in sample together state whether the "
    "slider or the teeth end the garment's life.",
    "skew-bow-percent|skew_cm width_cm bow_cm tolerance_bp:bp=300|skew:decimal:skew_cm,"
    "cloth_width:positive:width_cm,bow:decimal:bow_cm,tolerance:bp_frac:tolerance_bp|"
    "skew_share=abs(skew) / cloth_width;bow_share=abs(bow) / cloth_width;"
    "worst_share=max(skew_share, bow_share)|skew_bow_fail grain_straight worst_share > "
    "tolerance|skew_pct=v.quantize(skew_share * 100);bow_pct=v.quantize(bow_share * 100);"
    "worst_pct=v.quantize(worst_share * 100)|Skew and bow as shares of cloth width against "
    "tolerance.~Skewed weft twists garments after washing and bowed weft bends stripes, both "
    "are measured as displacement over width and the worse of the two governs the fabric "
    "acceptance.",
    "bursting-strength-ball|burst_pressure_kpa required_kpa specimen_area_cm2|"
    "burst_pressure:positive:burst_pressure_kpa,required_pressure:positive:required_kpa,"
    "specimen_area:positive:specimen_area_cm2|pressure_margin=burst_pressure - "
    "required_pressure|burst_weak burst_holds pressure_margin < 0|"
    "pressure_margin_kpa=v.quantize(pressure_margin);margin_pct=v.quantize(pressure_margin * "
    "100 / required_pressure);burst_force_n=v.quantize(burst_pressure * specimen_area / 10)|"
    "Ball-burst pressure margin over the buyer requirement.~Knitted cloth fails by bursting, "
    "not tearing, pressure margin and the force over the specimen area state whether the "
    "fabric weight or the yarn strength is the limiting choice.",
    "abrasion-endpoint-margin|cycles_to_endpoint required_cycles:i mass_loss_bp:bp|"
    "endpoint_cycles:positive:cycles_to_endpoint,required_cycles:positive_int:required_cycles,"
    "mass_loss:bp_frac:mass_loss_bp|cycle_margin=endpoint_cycles - required_cycles|"
    "abrades_early abrasion_durable cycle_margin < 0|cycle_margin=v.quantize(cycle_margin, "
    "'1');life_multiple=v.quantize(endpoint_cycles / required_cycles, '0.0001');"
    "mass_loss_pct=v.quantize(mass_loss * 100)|Abrasion cycles to endpoint against the "
    "required cycles.~Martindale abrasion runs to a stated endpoint of broken threads, cycles "
    "beyond requirement with the mass lost on the way state whether the cloth surface or its "
    "weight carries the result.",
    "snagging-resistance|snags_per_100cm2 max_snags_per_100cm2|"
    "snag_density:decimal:snags_per_100cm2,max_snags:positive:max_snags_per_100cm2|"
    "snag_margin=max_snags - snag_density|snags snag_resistant snag_margin < 0|"
    "snag_margin_per_100cm2=v.quantize(snag_margin);"
    "density_share_of_max_pct=v.quantize(snag_density * 100 / max_snags);"
    "snags_per_m2=v.quantize(snag_density * 100, '1')|Snag density against the buyer maximum "
    "per stated area.~Snagged loops show on filament fabrics after wear, density over the "
    "inspected area against the maximum states whether the yarn choice or the weave density "
    "needs to change.",
    "button-impact-margin|impact_energy_j required_energy_j buttons:i|"
    "impact_energy:positive:impact_energy_j,required_energy:positive:required_energy_j,"
    "button_count:positive_int:buttons|energy_margin=impact_energy - required_energy|"
    "button_cracks button_survives energy_margin < 0|energy_margin_j=v.quantize(energy_margin, "
    "'0.0001');margin_pct=v.quantize(energy_margin * 100 / required_energy);"
    "garment_buttons=button_count|Button impact energy margin against the breakage "
    "requirement.~Buttons crack under impact in laundering and pressing, energy margin over "
    "the requirement across the garment's buttons states whether the button material survives "
    "the wash plant.",
    "rain-spray-rating|spray_rating:i required_rating:i washes:i|"
    "rating:positive_int:spray_rating,required:positive_int:required_rating,"
    "washes:nonnegative_int:washes|-|spray_held spray_wet_out rating >= required|"
    "rating_margin=rating - required;washes=washes|Spray-test rating after washing against the "
    "rainwear requirement..",
    "rain-head-retention|head_before_mm:i head_after_mm:i|before:positive_int:head_before_mm,"
    "after:nonnegative_int:head_after_mm|retained=pct(Decimal(after), Decimal(before))|"
    "head_retained head_degraded retained >= 80|retained_pct=retained;loss_mm=before - after|"
    "Hydrostatic head retained after washing and abrasion..",
    "rain-seam-leak|seam_leak_minutes:i required_minutes:i pressure_mm:i|"
    "minutes:nonnegative_int:seam_leak_minutes,required:positive_int:required_minutes,"
    "pressure:positive_int:pressure_mm|-|seam_sealed seam_leaks minutes >= required|"
    "margin_minutes=minutes - required;pressure_mm=pressure|Minutes to first seam leak under "
    "the stated water pressure..",
    "dwr-repellency-decay|dwr_grade:i initial_grade:i|grade:nonnegative_int:dwr_grade,"
    "initial:positive_int:initial_grade|-|dwr_held dwr_decayed grade >= initial - 1|"
    "grade_loss=initial - grade|Durable water repellency grade decay from the initial finish..",
    "rain-membrane-breathability|membrane_mvtr:i required_mvtr:i|"
    "mvtr:positive_int:membrane_mvtr,required:positive_int:required_mvtr|-|membrane_breathes "
    "membrane_clammy mvtr >= required|surplus=mvtr - required;ratio=v.quantize(Decimal(mvtr) / "
    "required, '0.001')|Membrane vapour transmission against the activity requirement..",
    "rain-cuff-seal|cuff_circumference_cm wrist_circumference_cm|"
    "cuff:positive:cuff_circumference_cm,wrist:positive:wrist_circumference_cm|ease=cuff - "
    "wrist|cuff_sealed cuff_open Decimal(0) <= ease <= 3|ease_cm=v.quantize(ease, '0.1')|Cuff "
    "circumference against wrist for a rain seal without binding..",
    "rain-weight-gain|garment_weight_g rain_uptake_g|weight:positive:garment_weight_g,"
    "uptake:decimal:rain_uptake_g|gain=pct(uptake, weight)|shell_sheds shell_soaks gain <= 10|"
    "gain_pct=gain;wet_weight_g=v.quantize(weight + uptake, '0.1')|Wet weight gain of the "
    "shell after rain exposure..",
)

FASTNESS_MODEL_CALCS: tuple[Calc, ...] = C.calcs
