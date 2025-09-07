"""People-model arithmetic: flexibility, wage cost and turnover.

Labour is the largest conversion cost in garment making and the
least fungible: an operator certified on one operation cannot cover
another. These calculators price flexibility, absence and churn
from stated counts instead of assuming operators interchange freely.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped, paired_lengths, pct
from stitchledger.errors import out_of_range, unusable

C = grouped("production")


@C("operators_per_operation:t operations:i")
def multi_skill_flexibility(values: Values) -> CalcResult:
    """Coverage depth of certified operators across line operations.

    The list names certified operators per operation; single-covered
    operations stop the line on one absence, so their share is the
    flexibility risk, and mean depth says how much rotation the line
    can absorb during style changeovers.
    """
    coverage = values.int_list("operators_per_operation")
    operations = values.positive_int("operations")
    if len(coverage) != operations:
        raise unusable(
            "length_mismatch",
            f"operators_per_operation has {len(coverage)} entries for {operations} operations",
        )
    if any(count < 0 for count in coverage):
        raise out_of_range("coverage counts cannot be negative")
    single = sum(1 for count in coverage if count == 1)
    uncovered = sum(1 for count in coverage if count == 0)
    mean_depth = Decimal(sum(coverage)) / operations
    return (
        "uncovered_present" if uncovered else "fragile" if single * 4 > operations else "flexible",
        {
            "operations": operations,
            "mean_coverage_depth": v.quantize(mean_depth, "0.0001"),
            "single_covered": single,
            "uncovered": uncovered,
            "single_covered_pct": pct(Decimal(single), Decimal(operations)),
        },
    )


@C("monthly_wage_cents:i attended_minutes:i efficiency_bp:bp")
def wage_per_earned_minute(values: Values) -> CalcResult:
    """Labour cost per earned standard minute at stated efficiency.

    Wages buy attended minutes; only the efficient share becomes
    earned SMV minutes that costing can charge to a garment. The gap
    between the two rates is the efficiency tax on every quote.
    """
    wage = Decimal(values.positive_int("monthly_wage_cents"))
    attended = Decimal(values.positive_int("attended_minutes"))
    efficiency = values.bp_frac("efficiency_bp")
    if not 0 < efficiency <= 1:
        raise out_of_range("efficiency_bp must be inside 1..10000")
    attended_rate = wage / attended
    earned_rate = wage / (attended * efficiency)
    return "efficiency_costly" if efficiency < Decimal("0.7") else "efficiency_ok", {
        "attended_rate_cents": v.quantize(attended_rate, "0.0001"),
        "earned_rate_cents": v.quantize(earned_rate, "0.0001"),
        "efficiency_tax_pct": pct(earned_rate - attended_rate, attended_rate),
        "earned_minutes": v.quantize(attended * efficiency),
    }


@C("operators:i leavers_per_year:i replacement_cost_cents:i training_days:i daily_output:i")
def operator_churn_cost(values: Values) -> CalcResult:
    """Annual cost of operator churn: replacement spend plus lost output.

    Each leaver costs recruitment and training cash and a training
    period at partial output, valued here in pieces so production and
    finance see the same churn bill in their own units.
    """
    operator_churn_operators = values.positive_int("operators")
    leavers = values.positive_int("leavers_per_year")
    replacement = Decimal(values.positive_int("replacement_cost_cents"))
    training_days = values.positive_int("training_days")
    daily_output = values.positive_int("daily_output")
    churn_rate = Decimal(leavers) / operator_churn_operators
    cash_cost = replacement * leavers
    # Trainees average half output across the training window.
    lost_pieces = Decimal(leavers * training_days * daily_output) / 2
    return "churn_high" if churn_rate > Decimal("0.25") else "churn_managed", {
        "churn_pct": pct(Decimal(leavers), Decimal(operator_churn_operators)),
        "replacement_cash_cents": ceil(cash_cost),
        "lost_pieces_training": v.quantize(lost_pieces),
        "cost_per_operator_cents": ceil(cash_cost / operator_churn_operators),
    }


@C("operators:i supervisors:i lines:i")
def supervision_span(values: Values) -> CalcResult:
    """Operators per supervisor against the span a line can absorb.

    Beyond roughly thirty operators a supervisor stops coaching and
    starts firefighting; the board also names supervisors per line,
    because a shared supervisor across lines is not the same cover
    as one standing on the line.
    """
    supervision_span_operators = values.positive_int("operators")
    supervisors = values.positive_int("supervisors")
    lines = values.positive_int("lines")
    span = Decimal(supervision_span_operators) / supervisors
    per_line = Decimal(supervisors) / lines
    return "span_wide" if span > 30 else "span_ok", {
        "operators_per_supervisor": v.quantize(span),
        "supervisors_per_line": v.quantize(per_line, "0.0001"),
        "operators_per_line": v.quantize(Decimal(supervision_span_operators) / lines),
    }


@C(
    "base_pieces_per_hour overtime_hours fatigue_bp_per_hour:bp=400 "
    "premium_bp:bp=5000 wage_cents_per_hour:i"
)
def overtime_output_curve(values: Values) -> CalcResult:
    """Marginal pieces and cost of overtime hours under fatigue.

    Each overtime hour produces at a rate decayed by the stated
    fatigue per hour already worked, while pay carries the premium
    from the first minute. The last hour's cost per piece is the
    number that decides whether overtime or subcontracting wins.
    """
    base_rate = values.positive("base_pieces_per_hour")
    overtime_output_hours = values.positive("overtime_hours")
    fatigue = values.bp_frac("fatigue_bp_per_hour")
    premium = values.bp_frac("premium_bp")
    wage = Decimal(values.positive_int("wage_cents_per_hour"))
    if overtime_output_hours > 8:
        raise out_of_range("overtime_hours above 8 is not planned")
    whole_hours = int(overtime_output_hours)
    overtime_output_pieces = Decimal(0)
    for hour in range(whole_hours):
        overtime_output_pieces += base_rate * (1 - fatigue * hour)
    fraction = overtime_output_hours - whole_hours
    if fraction:
        overtime_output_pieces += base_rate * (1 - fatigue * whole_hours) * fraction
    if overtime_output_pieces <= 0:
        raise out_of_range("fatigue rate drives overtime output to zero")
    pay = wage * (1 + premium) * overtime_output_hours
    last_rate = base_rate * (1 - fatigue * max(whole_hours - 1, 0))
    return (
        "overtime_dear" if pay / overtime_output_pieces > wage / base_rate * 2 else "overtime_ok",
        {
            "overtime_pieces": v.quantize(overtime_output_pieces),
            "overtime_pay_cents": ceil(pay),
            "cost_per_piece_cents": v.quantize(pay / overtime_output_pieces),
            "last_hour_rate": v.quantize(last_rate),
            "straight_cost_per_piece_cents": v.quantize(wage / base_rate),
        },
    )


@C("target_pieces_per_day ramp_weeks:i start_bp:bp=4000")
def trainee_ramp_output(values: Values) -> CalcResult:
    """Pieces a trainee produces across a linear ramp to target output.

    Efficiency climbs linearly from the stated start share to full
    target over the ramp weeks, five days a week. The shortfall
    against a mature operator is the capacity planning must not
    promise from a new hire's first month.
    """
    target = values.positive("target_pieces_per_day")
    weeks = values.positive_int("ramp_weeks")
    start = values.bp_frac("start_bp")
    if not 0 < start < 1:
        raise out_of_range("start_bp must be inside 1..9999", field="start_bp")
    trainee_ramp_days = weeks * 5
    average_share = (start + 1) / 2
    produced = target * trainee_ramp_days * average_share
    mature = target * trainee_ramp_days
    return "ramp_long" if weeks > 8 else "ramp_standard", {
        "ramp_days": trainee_ramp_days,
        "average_efficiency_pct": pct(average_share, Decimal(1)),
        "trainee_pieces": v.quantize(produced),
        "mature_pieces": v.quantize(mature),
        "shortfall_pieces": v.quantize(mature - produced),
    }


@C("operators:i absence_bp:bp daily_output_per_operator:i cover_cost_cents_per_day:i")
def absence_day_cost(values: Values) -> CalcResult:
    """Expected daily cost of absence: lost pieces plus cover spend.

    Expected absentees are operators times the absence rate; output
    lost is valued in pieces and cover is priced per absentee-day,
    so a floater pool can be compared against doing nothing.
    """
    absence_day_operators = values.positive_int("operators")
    absence = values.bp_frac("absence_bp")
    if not 0 < absence < 1:
        raise out_of_range("absence_bp must be inside 1..9999", field="absence_bp")
    output_each = values.positive("daily_output_per_operator")
    cover_cost = Decimal(values.positive_int("cover_cost_cents_per_day"))
    expected_absent = Decimal(absence_day_operators) * absence
    lost = expected_absent * output_each
    return "absence_high" if absence > Decimal("0.08") else "absence_managed", {
        "expected_absent": v.quantize(expected_absent),
        "lost_pieces_per_day": v.quantize(lost),
        "cover_spend_cents_per_day": ceil(expected_absent * cover_cost),
        "absence_pct": pct(absence, Decimal(1)),
    }


@C("grade_counts:t grade_wages_cents:t")
def skill_premium_mix(values: Values) -> CalcResult:
    """Blended wage of a grade mix and the premium over the lowest grade.

    Counts and monthly wages per grade blend to one average wage;
    the premium share says how much of the wage bill buys skill
    above the entry grade, which training plans should move.
    """
    counts = values.int_list("grade_counts")
    wages = values.int_list("grade_wages_cents")
    grades = paired_lengths(counts, wages, "grade_counts/grade_wages_cents")
    headcount = sum(counts)
    if headcount <= 0 or any(count < 0 for count in counts) or any(wage <= 0 for wage in wages):
        raise out_of_range("grade counts must total positive with positive wages")
    wage_bill = sum(counts[slot] * wages[slot] for slot in range(grades))
    blended = Decimal(wage_bill) / headcount
    entry_wage = Decimal(min(wages))
    premium_bill = wage_bill - entry_wage * headcount
    return "skill_heavy" if premium_bill * 4 > wage_bill else "entry_heavy", {
        "grades": grades,
        "headcount": headcount,
        "wage_bill_cents": wage_bill,
        "blended_wage_cents": ceil(blended),
        "premium_share_pct": pct(premium_bill, Decimal(wage_bill)),
    }


@C("wearers:i sets_per_wearer:i spare_bp:bp=0")
def uniform_issue_plan(values: Values) -> CalcResult:
    """Uniform sets to issue from wearer count, sets each and spare cover."""
    wearers = values.positive_int("wearers")
    sets = values.positive_int("sets_per_wearer")
    spare = values.integer("spare_bp")
    issued = wearers * sets
    spares = ceil(Decimal(issued) * spare / 10000)

    return "issue_with_spares" if spares else "issue_exact", {
        "issued_sets": issued,
        "spare_sets": spares,
        "total_sets": issued + spares,
    }


@C("laundry_cycles:i rated_cycles:i garments:i")
def uniform_service_life(values: Values) -> CalcResult:
    """Laundry cycles consumed against rated life across the issued fleet."""
    cycles = values.positive_int("laundry_cycles")
    rated = values.positive_int("rated_cycles")
    garments = values.positive_int("garments")

    return "uniform_end_of_life" if cycles >= rated else "uniform_in_service", {
        "life_used_pct": pct(Decimal(cycles), Decimal(rated)),
        "cycles_remaining": rated - cycles,
        "fleet_cycles": cycles * garments,
    }


@C("size_counts:t total_wearers:i")
def uniform_size_curve(values: Values) -> CalcResult:
    """Largest size share of the wearer population from the size curve."""
    counts = values.int_list("size_counts")
    wearers = values.positive_int("total_wearers")
    if any(count < 0 for count in counts) or not counts:
        raise out_of_range("size_counts entries must be non-negative")

    return "curve_balanced" if sum(counts) == wearers else "curve_unreconciled", {
        "sizes_offered": len(counts),
        "counted_wearers": sum(counts),
        "largest_share_pct": pct(Decimal(max(counts)), Decimal(wearers)),
    }


@C("embroidery_stitches:i machines:i stitches_per_minute:i")
def logo_embroidery_time(values: Values) -> CalcResult:
    """Embroidery minutes per logo and per machine-hour of output."""
    stitches = values.positive_int("embroidery_stitches")
    machines = values.positive_int("machines")
    speed = values.positive_int("stitches_per_minute")
    minutes = Decimal(stitches) / speed

    return "logo_dense" if stitches > 10000 else "logo_standard", {
        "minutes_per_logo": v.quantize(minutes, "0.01"),
        "logos_per_hour": v.quantize(Decimal(60) * machines / minutes, "0.1"),
    }


@C("name_tape_metres garments:i waste_bp:bp=0")
def name_tape_requirement(values: Values) -> CalcResult:
    """Name-tape metres for the issue, waste included."""
    metres = values.positive("name_tape_metres")
    garments = values.positive_int("garments")
    waste = values.integer("waste_bp")
    gross = metres * garments * (1 + Decimal(waste) / 10000)

    return "tape_bulk" if gross > 500 else "tape_standard", {
        "net_metres": v.quantize(metres * garments, "0.1"),
        "gross_metres": v.quantize(gross, "0.1"),
    }


@C("replacement_bp:bp fleet_sets:i unit_cost:m")
def uniform_replacement_budget(values: Values) -> CalcResult:
    """Annual replacement sets and budget from fleet size and wear rate."""
    rate = values.integer("replacement_bp")
    fleet = values.positive_int("fleet_sets")
    unit = values.integer("unit_cost")
    replacements = ceil(Decimal(fleet) * rate / 10000)

    return "replacement_heavy" if rate > 3000 else "replacement_standard", {
        "replacement_sets": replacements,
        "budget_cents": replacements * unit,
    }


@C("fit_sessions:i wearers:i minutes_per_session")
def uniform_fitting_capacity(values: Values) -> CalcResult:
    """Fitting-session capacity against the wearer population."""
    sessions = values.positive_int("fit_sessions")
    wearers = values.positive_int("wearers")
    minutes = values.positive("minutes_per_session")

    return "fitting_tight" if wearers > sessions * 20 else "fitting_planned", {
        "wearers_per_session": v.quantize(Decimal(wearers) / sessions, "0.1"),
        "total_minutes": v.quantize(minutes * sessions, "0.1"),
    }


@C("returned_sets:i issued_sets:i reusable_bp:bp")
def uniform_returns_recovery(values: Values) -> CalcResult:
    """Returned uniform sets recovered for reissue at the reusable share."""
    returned = values.nonnegative_int("returned_sets")
    issued = values.positive_int("issued_sets")
    reusable = values.integer("reusable_bp")
    recovered = returned * reusable // 10000

    return "returns_strong" if returned * 2 >= issued else "returns_weak", {
        "return_rate_pct": pct(Decimal(returned), Decimal(issued)),
        "recovered_sets": recovered,
    }


@C("wash_temp_c required_temp_c cycles:i")
def scrubs_hygiene_wash(values: Values) -> CalcResult:
    """Healthcare laundry temperature against the hygiene requirement."""
    temp = values.decimal("wash_temp_c")
    required = values.positive("required_temp_c")
    cycles = values.positive_int("cycles")
    return "hygiene_held" if temp >= required else "hygiene_short", {
        "margin_c": v.quantize(temp - required, "0.1"),
        "cycles": cycles,
    }


@C("fluid_ml strike_through_ml")
def scrubs_fluid_resistance(values: Values) -> CalcResult:
    """Fluid strike-through against the applied challenge volume."""
    fluid = values.positive("fluid_ml")
    through = values.decimal("strike_through_ml")
    return "fluid_blocked" if through == 0 else "fluid_penetrates", {
        "penetration_pct": pct(through, fluid)
    }


@C("pocket_count:i required_pockets:i")
def scrubs_pocket_provision(values: Values) -> CalcResult:
    """Pocket provision against the clinical role requirement."""
    pockets = values.nonnegative_int("pocket_count")
    required = values.positive_int("required_pockets")
    return "pockets_covered" if pockets >= required else "pockets_short", {
        "margin": pockets - required
    }


@C("colour_code:t departments:t")
def scrubs_colour_coding(values: Values) -> CalcResult:
    """Department colour code present in the stated coding list."""
    code = str(values["colour_code"])
    departments = str(values["departments"])
    coded = [part.strip() for part in departments.split(",") if part.strip()]
    return "colour_coded" if code in coded else "colour_uncoded", {"departments_coded": len(coded)}


@C("hat_height_cm required_height_cm")
def chef_hat_height(values: Values) -> CalcResult:
    """Chef hat height against the house standard."""
    height = values.positive("hat_height_cm")
    required = values.positive("required_height_cm")
    return "hat_standard" if height >= required else "hat_short", {
        "margin_cm": v.quantize(height - required, "0.1")
    }


@C("apron_length_cm knee_height_cm")
def chef_apron_coverage(values: Values) -> CalcResult:
    """Apron length against knee height for splash coverage."""
    apron = values.positive("apron_length_cm")
    knee = values.positive("knee_height_cm")
    return "apron_covers" if apron >= knee else "apron_short", {
        "margin_cm": v.quantize(apron - knee, "0.1")
    }


@C("jacket_layers:i kitchen_temp_c")
def chef_jacket_ventilation(values: Values) -> CalcResult:
    """Jacket layering against kitchen working temperature."""
    layers = values.positive_int("jacket_layers")
    temp = values.decimal("kitchen_temp_c")
    return "ventilation_needed" if temp >= 30 and layers > 1 else "ventilation_ok", {
        "layers": layers,
        "kitchen_temp_c": v.quantize(temp, "0.1"),
    }


@C("shoe_grip_coefficient required_coefficient")
def kitchen_shoe_grip(values: Values) -> CalcResult:
    """Kitchen shoe grip coefficient against the slip requirement."""
    grip = values.decimal("shoe_grip_coefficient")
    required = values.positive("required_coefficient")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("pupils:i blazer_share_bp:bp")
def school_blazer_demand(values: Values) -> CalcResult:
    """Blazer demand from pupil count and blazer-wearing share."""
    pupils = values.positive_int("pupils")
    share = values.integer("blazer_share_bp")
    blazers = ceil(Decimal(pupils) * share / 10000)
    return "blazer_bulk" if blazers > 500 else "blazer_standard", {"blazers": blazers}


@C("tie_length_cm pupil_height_cm")
def school_tie_length(values: Values) -> CalcResult:
    """Tie length proportion of pupil height."""
    tie = values.positive("tie_length_cm")
    height = values.positive("pupil_height_cm")
    return "tie_proportioned" if tie <= height / 3 else "tie_long", {
        "tie_share_pct": pct(tie, height)
    }


@C("skirt_length_cm knee_height_cm")
def school_skirt_length(values: Values) -> CalcResult:
    """Skirt length against the school knee rule."""
    skirt = values.positive("skirt_length_cm")
    knee = values.positive("knee_height_cm")
    return "skirt_compliant" if skirt >= knee else "skirt_short", {
        "margin_cm": v.quantize(skirt - knee, "0.1")
    }


@C("growth_cm term_months:i")
def school_growth_allowance(values: Values) -> CalcResult:
    """Growth allowance per term month for uniform sizing."""
    growth = values.decimal("growth_cm")
    months = values.positive_int("term_months")
    return "growth_fast" if growth / months >= 1 else "growth_steady", {
        "cm_per_month": v.quantize(growth / months, "0.01")
    }


@C("pe_kit_sets:i pupils:i wash_days:i")
def school_pe_kit_rotation(values: Values) -> CalcResult:
    """PE kit sets per pupil against the wash rotation."""
    sets = values.positive_int("pe_kit_sets")
    pupils = values.positive_int("pupils")
    wash = values.positive_int("wash_days")
    return "rotation_covered" if sets >= pupils * 2 else "rotation_tight", {
        "sets_per_pupil": v.quantize(Decimal(sets) / pupils, "0.01"),
        "wash_days": wash,
    }


@C("shoe_size_step sizes:i pupils:i")
def school_shoe_size_curve(values: Values) -> CalcResult:
    """Shoe size range and average pupils per size."""
    step = values.positive("shoe_size_step")
    sizes = values.positive_int("sizes")
    pupils = values.positive_int("pupils")
    return "curve_wide" if sizes >= 8 else "curve_standard", {
        "range_sizes": v.quantize(step * (sizes - 1), "0.1"),
        "pupils_per_size": v.quantize(Decimal(pupils) / sizes, "0.1"),
    }


@C("lost_items:i pupils:i term_weeks:i")
def school_lost_property(values: Values) -> CalcResult:
    """Lost uniform items per pupil per term week."""
    lost = values.nonnegative_int("lost_items")
    pupils = values.positive_int("pupils")
    weeks = values.positive_int("term_weeks")
    rate = Decimal(lost) / (pupils * weeks)
    return "loss_high" if rate > Decimal("0.05") else "loss_standard", {
        "items_per_pupil_week": v.quantize(rate, "0.001")
    }


@C("grant_cents:m uniform_cost:m pupils:i")
def school_uniform_grant(values: Values) -> CalcResult:
    """Uniform grant coverage of the full uniform cost."""
    grant = values.integer("grant_cents")
    cost = values.integer("uniform_cost")
    pupils = values.positive_int("pupils")
    return "grant_covers" if grant >= cost else "grant_partial", {
        "shortfall_per_pupil_cents": cost - grant,
        "total_shortfall_cents": (cost - grant) * pupils,
    }


@C("knee_patch_cm thigh_cm")
def equestrian_knee_patch(values: Values) -> CalcResult:
    """Knee patch coverage of the thigh for saddle grip."""
    patch = values.positive("knee_patch_cm")
    thigh = values.positive("thigh_cm")
    return "patch_full" if patch >= thigh / 2 else "patch_partial", {
        "patch_share_pct": pct(patch, thigh)
    }


@C("seat_grip_bp:bp required_bp:bp")
def equestrian_seat_grip(values: Values) -> CalcResult:
    """Full-seat grip share against the stability requirement."""
    grip = values.integer("seat_grip_bp")
    required = values.integer("required_bp")
    return "seat_secure" if grip >= required else "seat_slips", {"margin_bp": grip - required}


@C("boot_height_cm calf_cm")
def equestrian_boot_height(values: Values) -> CalcResult:
    """Riding boot height against calf measurement."""
    boot = values.positive("boot_height_cm")
    calf = values.positive("calf_cm")
    return "boot_tall" if boot >= calf else "boot_short", {
        "margin_cm": v.quantize(boot - calf, "0.1")
    }


@C("jacket_length_cm torso_cm")
def equestrian_show_jacket(values: Values) -> CalcResult:
    """Show jacket length share of torso."""
    jacket = values.positive("jacket_length_cm")
    torso = values.positive("torso_cm")
    return "jacket_classic" if jacket >= torso else "jacket_short", {
        "jacket_share_pct": pct(jacket, torso)
    }


@C("glove_grip_cn rein_tension_cn")
def equestrian_rein_grip(values: Values) -> CalcResult:
    """Glove grip force against rein tension."""
    grip = values.positive("glove_grip_cn")
    tension = values.positive("rein_tension_cn")
    return "rein_held" if grip >= tension else "rein_slips", {
        "margin_cn": v.quantize(grip - tension, "0.1")
    }


@C("helmet_circumference_cm head_circumference_cm")
def equestrian_helmet_fit(values: Values) -> CalcResult:
    """Riding helmet circumference ease over the head."""
    helmet = values.positive("helmet_circumference_cm")
    head = values.positive("head_circumference_cm")
    ease = helmet - head
    return "helmet_fits" if Decimal(0) <= ease <= 2 else "helmet_off", {
        "ease_cm": v.quantize(ease, "0.1")
    }


@C("breeches_waist_cm waist_cm rise_cm")
def equestrian_breeches_rise(values: Values) -> CalcResult:
    """Breeches waist ease and rise class."""
    breeches = values.positive("breeches_waist_cm")
    waist = values.positive("waist_cm")
    rise = values.positive("rise_cm")
    return "rise_high" if rise >= 28 else "rise_mid", {
        "waist_ease_cm": v.quantize(breeches - waist, "0.1")
    }


@C("stock_tie_length_cm neck_cm")
def equestrian_stock_tie(values: Values) -> CalcResult:
    """Stock tie length against neck circumference wraps."""
    tie = values.positive("stock_tie_length_cm")
    neck = values.positive("neck_cm")
    return "stock_wraps" if tie >= neck * 2 else "stock_short", {
        "wraps": v.quantize(tie / neck, "0.01")
    }


@C("skirt_length_cm thigh_cm")
def tennis_skirt_length(values: Values) -> CalcResult:
    """Tennis skirt length proportion of thigh."""
    skirt = values.positive("skirt_length_cm")
    thigh = values.positive("thigh_cm")
    return "skirt_match" if skirt >= thigh * Decimal("0.8") else "skirt_short", {
        "skirt_share_pct": pct(skirt, thigh)
    }


@C("ball_pocket_count:i balls:i")
def tennis_ball_pocket(values: Values) -> CalcResult:
    """Ball pocket provision against balls carried."""
    pockets = values.positive_int("ball_pocket_count")
    balls = values.positive_int("balls")
    return "balls_carried" if pockets >= balls else "balls_short", {"margin": pockets - balls}


@C("visor_brim_cm face_width_cm")
def tennis_visor_shade(values: Values) -> CalcResult:
    """Visor brim shade proportion of face width."""
    brim = values.positive("visor_brim_cm")
    face = values.positive("face_width_cm")
    return "visor_shades" if brim >= face / 2 else "visor_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("sweatband_absorbency_ml sweat_ml")
def tennis_sweatband_capacity(values: Values) -> CalcResult:
    """Sweatband absorbency against match sweat volume."""
    absorbency = values.positive("sweatband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "sweatband_holds" if absorbency >= sweat else "sweatband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("shoe_lateral_support_n required_n")
def tennis_shoe_lateral(values: Values) -> CalcResult:
    """Court shoe lateral support against change-of-direction load."""
    support = values.positive("shoe_lateral_support_n")
    required = values.positive("required_n")
    return "lateral_held" if support >= required else "lateral_rolls", {
        "margin_n": v.quantize(support - required, "0.1")
    }


@C("dress_stretch_bp:bp required_bp:bp")
def tennis_dress_stretch(values: Values) -> CalcResult:
    """Tennis dress stretch against serve movement requirement."""
    stretch = values.integer("dress_stretch_bp")
    required = values.integer("required_bp")
    return "stretch_held" if stretch >= required else "stretch_restricts", {
        "margin_bp": stretch - required
    }


@C("shorts_inseam_cm thigh_cm")
def tennis_shorts_inseam(values: Values) -> CalcResult:
    """Tennis shorts inseam proportion of thigh."""
    inseam = values.positive("shorts_inseam_cm")
    thigh = values.positive("thigh_cm")
    return "inseam_match" if inseam >= thigh / 2 else "inseam_short", {
        "inseam_share_pct": pct(inseam, thigh)
    }


@C("warmup_minutes:i match_minutes:i")
def tennis_warmup_ratio(values: Values) -> CalcResult:
    """Warm-up minutes as a share of match duration."""
    warmup = values.positive_int("warmup_minutes")
    match = values.positive_int("match_minutes")
    return "warmup_ample" if warmup >= 15 else "warmup_brief", {
        "warmup_share_pct": pct(Decimal(warmup), Decimal(match))
    }


@C("coat_length_cm torso_cm")
def winter_coat_length(values: Values) -> CalcResult:
    """Winter coat length share of torso for coverage class."""
    coat = values.positive("coat_length_cm")
    torso = values.positive("torso_cm")
    return "coat_long" if coat >= torso * Decimal("1.5") else "coat_short", {
        "coat_share_pct": pct(coat, torso)
    }


@C("glove_insulation_gsm:i temperature_c:s")
def winter_glove_insulation(values: Values) -> CalcResult:
    """Glove insulation weight against temperature class."""
    gsm = values.positive_int("glove_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "gloves_warm" if gsm >= 100 or temp >= 0 else "gloves_cold", {
        "gsm": gsm,
        "temperature_c": v.quantize(temp, "0.1"),
    }


@C("scarf_length_cm neck_cm wraps:i")
def winter_scarf_wraps(values: Values) -> CalcResult:
    """Scarf tails after neck wraps in winter styling."""
    scarf = values.positive("scarf_length_cm")
    neck = values.positive("neck_cm")
    wraps = values.positive_int("wraps")
    tail = (scarf - neck * wraps) / 2
    return "scarf_tails_long" if tail >= 25 else "scarf_tails_short", {
        "tail_cm": v.quantize(tail, "0.1")
    }


@C("boot_insulation_gsm:i temperature_c:s")
def winter_boot_insulation(values: Values) -> CalcResult:
    """Boot insulation weight against temperature class."""
    gsm = values.positive_int("boot_insulation_gsm")
    temp = values.decimal("temperature_c")
    return "boots_warm" if gsm >= 200 or temp >= 0 else "boots_cold", {"gsm": gsm}


@C("hat_coverage_bp:bp required_bp:bp")
def winter_hat_coverage(values: Values) -> CalcResult:
    """Hat ear coverage share against cold requirement."""
    coverage = values.integer("hat_coverage_bp")
    required = values.integer("required_bp")
    return "ears_covered" if coverage >= required else "ears_exposed", {
        "margin_bp": coverage - required
    }


@C("thermal_layers:i temperature_c:s")
def winter_layer_count(values: Values) -> CalcResult:
    """Thermal layer count against temperature class."""
    layers = values.positive_int("thermal_layers")
    temp = values.decimal("temperature_c")
    needed = 3 if temp < -10 else 2 if temp < 0 else 1
    return "layers_held" if layers >= needed else "layers_short", {
        "needed_layers": needed,
        "margin": layers - needed,
    }


@C("hand_warmer_hours required_hours")
def winter_hand_warmer(values: Values) -> CalcResult:
    """Hand warmer duration against outing requirement."""
    hours = values.positive("hand_warmer_hours")
    required = values.positive("required_hours")
    return "warmer_held" if hours >= required else "warmer_fades", {
        "margin_hours": v.quantize(hours - required, "0.1")
    }


@C("coat_fill_grams garment_area_m2")
def winter_coat_fill(values: Values) -> CalcResult:
    """Coat insulation fill weight per garment area."""
    fill = values.positive("coat_fill_grams")
    area = values.positive("garment_area_m2")
    density = fill / area
    return "fill_warm" if density >= 100 else "fill_light", {
        "grams_per_m2": v.quantize(density, "0.1")
    }


@C("arm_guard_length_cm forearm_cm")
def archery_arm_guard(values: Values) -> CalcResult:
    """Arm guard coverage of the forearm against string slap."""
    guard = values.positive("arm_guard_length_cm")
    forearm = values.positive("forearm_cm")
    return "forearm_covered" if guard >= forearm * Decimal("0.7") else "forearm_exposed", {
        "coverage_pct": pct(guard, forearm)
    }


@C("chest_guard_coverage_bp:bp required_bp:bp")
def archery_chest_guard(values: Values) -> CalcResult:
    """Chest guard coverage share against string clearance."""
    coverage = values.integer("chest_guard_coverage_bp")
    required = values.integer("required_bp")
    return "chest_covered" if coverage >= required else "chest_exposed", {
        "margin_bp": coverage - required
    }


@C("finger_tab_thickness_mm draw_weight_kg")
def archery_finger_tab(values: Values) -> CalcResult:
    """Finger tab thickness against draw weight protection."""
    thickness = values.positive("finger_tab_thickness_mm")
    draw = values.positive("draw_weight_kg")
    return "tab_protects" if thickness * 10 >= draw else "tab_thin", {
        "mm_per_kg": v.quantize(thickness / draw, "0.001")
    }


@C("quiver_capacity:i arrows:i")
def archery_quiver_capacity(values: Values) -> CalcResult:
    """Quiver capacity against arrows carried."""
    capacity = values.positive_int("quiver_capacity")
    arrows = values.positive_int("arrows")
    return "arrows_carried" if capacity >= arrows else "arrows_short", {"margin": capacity - arrows}


@C("sleeve_tightness_bp:bp required_bp:bp")
def archery_sleeve_clearance(values: Values) -> CalcResult:
    """Bow arm sleeve tightness for string clearance."""
    tightness = values.integer("sleeve_tightness_bp")
    required = values.integer("required_bp")
    return "sleeve_clear" if tightness >= required else "sleeve_catches", {
        "margin_bp": tightness - required
    }


@C("hat_brim_cm face_width_cm")
def archery_hat_brim(values: Values) -> CalcResult:
    """Archery hat brim shade without string interference."""
    brim = values.positive("hat_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("shoe_grip required_grip")
def archery_stance_grip(values: Values) -> CalcResult:
    """Stance shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "stance_held" if grip >= required else "stance_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("bow_sling_length_cm wrist_cm")
def archery_bow_sling(values: Values) -> CalcResult:
    """Bow sling length against wrist circumference."""
    sling = values.positive("bow_sling_length_cm")
    wrist = values.positive("wrist_cm")
    return "sling_retains" if sling >= wrist else "sling_tight", {
        "margin_cm": v.quantize(sling - wrist, "0.1")
    }


@C("shirt_number_height_cm required_cm")
def football_number_height(values: Values) -> CalcResult:
    """Shirt number height against visibility requirement."""
    height = values.positive("shirt_number_height_cm")
    required = values.positive("required_cm")
    return "number_visible" if height >= required else "number_small", {
        "margin_cm": v.quantize(height - required, "0.1")
    }


@C("shorts_length_cm thigh_cm")
def football_shorts_length(values: Values) -> CalcResult:
    """Football shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("sock_height_cm shin_cm")
def football_sock_height(values: Values) -> CalcResult:
    """Football sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("shin_pad_length_cm shin_cm")
def football_shin_pad(values: Values) -> CalcResult:
    """Shin pad length coverage of the shin bone."""
    pad = values.positive("shin_pad_length_cm")
    shin = values.positive("shin_cm")
    return "pad_covered" if pad >= shin * Decimal("0.7") else "pad_short", {
        "coverage_pct": pct(pad, shin)
    }


@C("boot_stud_length_mm pitch_hardness:i")
def football_stud_length(values: Values) -> CalcResult:
    """Boot stud length against pitch hardness class."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    return "studs_matched" if (stud >= 15) == (hardness <= 5) else "studs_mismatched", {
        "stud_mm": v.quantize(stud, "0.1")
    }


@C("goalkeeper_glove_size_cm hand_cm")
def football_goalkeeper_glove(values: Values) -> CalcResult:
    """Goalkeeper glove length ease over the hand."""
    glove = values.positive("goalkeeper_glove_size_cm")
    hand = values.positive("hand_cm")
    return "glove_fits" if glove >= hand else "glove_tight", {
        "ease_cm": v.quantize(glove - hand, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def football_kit_weight(values: Values) -> CalcResult:
    """Full kit weight share of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(kit, body * 1000)
    return "kit_light" if share <= 1 else "kit_heavy", {"share_pct": share}


@C("training_bib_count:i squad_size:i")
def football_training_bibs(values: Values) -> CalcResult:
    """Training bib provision against squad size."""
    bibs = values.positive_int("training_bib_count")
    squad = values.positive_int("squad_size")
    return "bibs_ample" if bibs >= squad else "bibs_short", {"margin": bibs - squad}


@C("jersey_length_cm torso_cm")
def basketball_jersey_length(values: Values) -> CalcResult:
    """Basketball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_long" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("shorts_length_cm thigh_cm")
def basketball_shorts_length(values: Values) -> CalcResult:
    """Basketball shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("shoe_ankle_height_cm ankle_cm")
def basketball_shoe_ankle(values: Values) -> CalcResult:
    """High-top shoe height above the ankle."""
    shoe = values.positive("shoe_ankle_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_supported" if shoe > ankle else "ankle_low", {
        "margin_cm": v.quantize(shoe - ankle, "0.1")
    }


@C("compression_tights_bp:bp required_bp:bp")
def basketball_compression_tights(values: Values) -> CalcResult:
    """Compression tights level against requirement."""
    compression = values.integer("compression_tights_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("headband_absorbency_ml sweat_ml")
def basketball_headband(values: Values) -> CalcResult:
    """Headband absorbency against game sweat volume."""
    absorbency = values.positive("headband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "headband_holds" if absorbency >= sweat else "headband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("warmup_pants_length_cm leg_cm")
def basketball_warmup_pants(values: Values) -> CalcResult:
    """Warm-up pants length coverage of the leg."""
    pants = values.positive("warmup_pants_length_cm")
    leg = values.positive("leg_cm")
    return "pants_full" if pants >= leg else "pants_short", {"coverage_pct": pct(pants, leg)}


@C("shooting_sleeve_compression_bp:bp required_bp:bp")
def basketball_shooting_sleeve(values: Values) -> CalcResult:
    """Shooting sleeve compression against requirement."""
    compression = values.integer("shooting_sleeve_compression_bp")
    required = values.integer("required_bp")
    return "sleeve_held" if compression >= required else "sleeve_light", {
        "margin_bp": compression - required
    }


@C("kit_weight_g body_weight_kg")
def basketball_kit_weight(values: Values) -> CalcResult:
    """Basketball kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 10 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("jersey_tightness_bp:bp required_bp:bp")
def rugby_jersey_tightness(values: Values) -> CalcResult:
    """Rugby jersey tightness against tackle-grab resistance."""
    tightness = values.integer("jersey_tightness_bp")
    required = values.integer("required_bp")
    return "jersey_held" if tightness >= required else "jersey_grabbed", {
        "margin_bp": tightness - required
    }


@C("shorts_length_cm thigh_cm")
def rugby_shorts_length(values: Values) -> CalcResult:
    """Rugby shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("scrum_cap_coverage_bp:bp required_bp:bp")
def rugby_scrum_cap(values: Values) -> CalcResult:
    """Scrum cap coverage share against requirement."""
    coverage = values.integer("scrum_cap_coverage_bp")
    required = values.integer("required_bp")
    return "cap_held" if coverage >= required else "cap_gap", {"margin_bp": coverage - required}


@C("shoulder_pad_thickness_mm required_mm")
def rugby_shoulder_pad(values: Values) -> CalcResult:
    """Shoulder pad thickness against impact requirement."""
    thickness = values.positive("shoulder_pad_thickness_mm")
    required = values.positive("required_mm")
    return "pad_held" if thickness >= required else "pad_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("boot_stud_length_mm pitch_hardness:i")
def rugby_stud_length(values: Values) -> CalcResult:
    """Rugby boot stud length against pitch hardness and scrum load."""
    stud = values.positive("boot_stud_length_mm")
    hardness = values.positive_int("pitch_hardness")
    grip_index = stud * 10 - hardness * 5
    return "studs_matched" if grip_index >= 100 else "studs_mismatched", {
        "grip_index": v.quantize(grip_index, "0.1")
    }


@C("sock_height_cm shin_cm")
def rugby_sock_height(values: Values) -> CalcResult:
    """Rugby sock height coverage of the shin."""
    sock = values.positive("sock_height_cm")
    shin = values.positive("shin_cm")
    return "shin_covered" if sock >= shin else "shin_exposed", {"coverage_pct": pct(sock, shin)}


@C("mouthguard_thickness_mm required_mm")
def rugby_mouthguard(values: Values) -> CalcResult:
    """Rugby mouthguard double-layer thickness against requirement."""
    thickness = values.positive("mouthguard_thickness_mm")
    required = values.positive("required_mm")
    layers = thickness / required
    return "mouthguard_held" if layers >= Decimal("1.2") else "mouthguard_thin", {
        "layer_ratio": v.quantize(layers, "0.001")
    }


@C("kit_weight_g body_weight_kg")
def rugby_kit_weight(values: Values) -> CalcResult:
    """Rugby kit weight including pads as share of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    share = pct(kit, body * 1000)
    return "kit_light" if share <= Decimal("1.2") else "kit_heavy", {"kit_share_pct": share}


@C("polo_shirt_length_cm torso_cm")
def golf_polo_length(values: Values) -> CalcResult:
    """Golf polo length share of torso for tuck retention."""
    polo = values.positive("polo_shirt_length_cm")
    torso = values.positive("torso_cm")
    return "polo_tucked" if polo >= torso else "polo_rides_up", {"polo_share_pct": pct(polo, torso)}


@C("trouser_break_cm inseam_cm")
def golf_trouser_break(values: Values) -> CalcResult:
    """Golf trouser break over the shoe as inseam share."""
    break_cm = values.decimal("trouser_break_cm")
    inseam = values.positive("inseam_cm")
    return "break_classic" if break_cm >= 2 else "break_short", {
        "break_share_pct": pct(break_cm, inseam)
    }


@C("spike_count:i sole_area_cm2")
def golf_spike_density(values: Values) -> CalcResult:
    """Golf shoe spike density over the sole."""
    spikes = values.positive_int("spike_count")
    sole = values.positive("sole_area_cm2")
    density = spikes * 100 / sole
    return "traction_held" if density >= 8 else "traction_sparse", {
        "spikes_per_100cm2": v.quantize(density, "0.01")
    }


@C("glove_thickness_mm grip_diameter_mm")
def golf_glove_thickness(values: Values) -> CalcResult:
    """Golf glove thickness against grip diameter feel."""
    thickness = values.positive("glove_thickness_mm")
    grip = values.positive("grip_diameter_mm")
    return "feel_held" if thickness <= Decimal("0.6") else "feel_dulled", {
        "thickness_share_pct": pct(thickness, grip)
    }


@C("cap_brim_cm face_width_cm")
def golf_cap_brim(values: Values) -> CalcResult:
    """Golf cap brim shade proportion."""
    brim = values.positive("cap_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("rain_jacket_head_mm required_mm")
def golf_rain_jacket(values: Values) -> CalcResult:
    """Golf rain jacket waterproof head against requirement."""
    head = values.positive("rain_jacket_head_mm")
    required = values.positive("required_mm")
    return "rain_held" if head >= required else "rain_leaks", {
        "margin_mm": v.quantize(head - required, "1")
    }


@C("sweater_weight_g body_weight_kg")
def golf_sweater_weight(values: Values) -> CalcResult:
    """Golf sweater weight in grams per kilogram of body weight."""
    sweater = values.positive("sweater_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = sweater / body
    return "sweater_light" if per_kg <= 8 else "sweater_heavy", {
        "g_per_kg": v.quantize(per_kg, "0.01")
    }


@C("shorts_length_cm thigh_cm")
def golf_shorts_length(values: Values) -> CalcResult:
    """Golf shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.9") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("jersey_length_cm torso_cm")
def baseball_jersey_length(values: Values) -> CalcResult:
    """Baseball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_tucked" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("pants_length_cm leg_cm")
def baseball_pants_length(values: Values) -> CalcResult:
    """Baseball pants length coverage of the leg."""
    pants = values.positive("pants_length_cm")
    leg = values.positive("leg_cm")
    return "pants_full" if pants >= leg else "pants_knicker", {"coverage_pct": pct(pants, leg)}


@C("cap_brim_cm face_width_cm")
def baseball_cap_brim(values: Values) -> CalcResult:
    """Baseball cap brim shade proportion."""
    brim = values.positive("cap_brim_cm")
    face = values.positive("face_width_cm")
    return "brim_shades" if brim >= face / 2 else "brim_narrow", {
        "brim_ratio": v.quantize(brim / face, "0.001")
    }


@C("batting_glove_thickness_mm required_mm")
def baseball_batting_glove(values: Values) -> CalcResult:
    """Batting glove thickness against grip requirement."""
    thickness = values.positive("batting_glove_thickness_mm")
    required = values.positive("required_mm")
    return "grip_held" if thickness >= required else "grip_thin", {
        "margin_mm": v.quantize(thickness - required, "0.01")
    }


@C("cleat_count:i sole_area_cm2")
def baseball_cleat_density(values: Values) -> CalcResult:
    """Baseball cleat density over the sole."""
    cleats = values.positive_int("cleat_count")
    sole = values.positive("sole_area_cm2")
    density = cleats * 100 / sole
    return "traction_held" if density >= 7 else "traction_sparse", {
        "cleats_per_100cm2": v.quantize(density, "0.01")
    }


@C("sliding_short_padding_mm required_mm")
def baseball_sliding_short(values: Values) -> CalcResult:
    """Sliding short padding against abrasion requirement."""
    padding = values.positive("sliding_short_padding_mm")
    required = values.positive("required_mm")
    return "slide_protected" if padding >= required else "slide_exposed", {
        "margin_mm": v.quantize(padding - required, "0.01")
    }


@C("undershirt_weight_g body_weight_kg")
def baseball_undershirt_weight(values: Values) -> CalcResult:
    """Undershirt weight in grams per kilogram of body weight."""
    shirt = values.positive("undershirt_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = shirt / body
    return "shirt_light" if per_kg <= 3 else "shirt_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("belt_length_cm waist_cm")
def baseball_belt_length(values: Values) -> CalcResult:
    """Baseball belt length ease over the waist."""
    belt = values.positive("belt_length_cm")
    waist = values.positive("waist_cm")
    return "belt_fits" if belt >= waist + 10 else "belt_short", {
        "ease_cm": v.quantize(belt - waist, "0.1")
    }


@C("jersey_length_cm torso_cm")
def volleyball_jersey_length(values: Values) -> CalcResult:
    """Volleyball jersey length share of torso."""
    jersey = values.positive("jersey_length_cm")
    torso = values.positive("torso_cm")
    return "jersey_long" if jersey >= torso else "jersey_short", {
        "jersey_share_pct": pct(jersey, torso)
    }


@C("shorts_length_cm thigh_cm")
def volleyball_shorts_length(values: Values) -> CalcResult:
    """Volleyball shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.7") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("knee_pad_coverage_bp:bp required_bp:bp")
def volleyball_knee_pad(values: Values) -> CalcResult:
    """Knee pad coverage share against dive requirement."""
    coverage = values.integer("knee_pad_coverage_bp")
    required = values.integer("required_bp")
    return "knee_covered" if coverage >= required else "knee_exposed", {
        "margin_bp": coverage - required
    }


@C("shoe_grip required_grip")
def volleyball_shoe_grip(values: Values) -> CalcResult:
    """Court shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("arm_sleeve_compression_bp:bp required_bp:bp")
def volleyball_arm_sleeve(values: Values) -> CalcResult:
    """Arm sleeve compression against requirement."""
    compression = values.integer("arm_sleeve_compression_bp")
    required = values.integer("required_bp")
    return "compression_held" if compression >= required else "compression_light", {
        "margin_bp": compression - required
    }


@C("sock_height_cm ankle_cm")
def volleyball_sock_height(values: Values) -> CalcResult:
    """Volleyball sock height above the ankle."""
    sock = values.positive("sock_height_cm")
    ankle = values.positive("ankle_cm")
    return "ankle_covered" if sock > ankle else "ankle_exposed", {
        "margin_cm": v.quantize(sock - ankle, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def volleyball_kit_weight(values: Values) -> CalcResult:
    """Volleyball kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 8 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("warmup_jacket_length_cm torso_cm")
def volleyball_warmup_jacket(values: Values) -> CalcResult:
    """Warm-up jacket length share of torso."""
    jacket = values.positive("warmup_jacket_length_cm")
    torso = values.positive("torso_cm")
    return "jacket_long" if jacket >= torso else "jacket_short", {
        "jacket_share_pct": pct(jacket, torso)
    }


@C("shoe_grip required_grip")
def squash_shoe_grip(values: Values) -> CalcResult:
    """Court shoe grip coefficient against requirement."""
    grip = values.decimal("shoe_grip")
    required = values.positive("required_grip")
    return "grip_held" if grip >= required else "grip_slips", {
        "margin": v.quantize(grip - required, "0.001")
    }


@C("eye_guard_coverage_bp:bp required_bp:bp")
def squash_eye_guard(values: Values) -> CalcResult:
    """Eye guard coverage share against requirement."""
    coverage = values.integer("eye_guard_coverage_bp")
    required = values.integer("required_bp")
    return "eyes_covered" if coverage >= required else "eyes_exposed", {
        "margin_bp": coverage - required
    }


@C("shirt_weight_g body_weight_kg")
def squash_shirt_weight(values: Values) -> CalcResult:
    """Squash shirt weight in grams per kilogram of body weight."""
    shirt = values.positive("shirt_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = shirt / body
    return "shirt_light" if per_kg <= 2 else "shirt_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


@C("shorts_length_cm thigh_cm")
def squash_shorts_length(values: Values) -> CalcResult:
    """Squash shorts length proportion of thigh."""
    shorts = values.positive("shorts_length_cm")
    thigh = values.positive("thigh_cm")
    return "shorts_classic" if shorts >= thigh * Decimal("0.8") else "shorts_short", {
        "shorts_share_pct": pct(shorts, thigh)
    }


@C("wristband_absorbency_ml sweat_ml")
def squash_wristband(values: Values) -> CalcResult:
    """Wristband absorbency against match sweat volume."""
    absorbency = values.positive("wristband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "wristband_holds" if absorbency >= sweat else "wristband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("sock_cushion_mm court_hours")
def squash_sock_cushion(values: Values) -> CalcResult:
    """Sock cushioning thickness against court hours."""
    cushion = values.positive("sock_cushion_mm")
    hours = values.positive("court_hours")
    return "cushion_held" if cushion >= 3 or hours <= 2 else "cushion_thin", {
        "mm_per_hour": v.quantize(cushion / hours, "0.01")
    }


@C("headband_absorbency_ml sweat_ml")
def squash_headband(values: Values) -> CalcResult:
    """Headband absorbency against match sweat volume."""
    absorbency = values.positive("headband_absorbency_ml")
    sweat = values.positive("sweat_ml")
    return "headband_holds" if absorbency >= sweat else "headband_saturated", {
        "margin_ml": v.quantize(absorbency - sweat, "0.1")
    }


@C("kit_weight_g body_weight_kg")
def squash_kit_weight(values: Values) -> CalcResult:
    """Squash kit weight in grams per kilogram of body weight."""
    kit = values.positive("kit_weight_g")
    body = values.positive("body_weight_kg")
    per_kg = kit / body
    return "kit_light" if per_kg <= 6 else "kit_heavy", {"g_per_kg": v.quantize(per_kg, "0.01")}


PEOPLE_MODEL_CALCS: tuple[Calc, ...] = C.calcs
