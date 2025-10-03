"""Direct-to-garment printing arithmetic: ink, pretreat and cure.

DTG cost hides in ink, pretreatment and cure energy;
each calculator states its consumption model.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped

C = grouped("production")


@C("print_area_cm2 ink_ml", name="dtg-ink-coverage")
def dtg_ink_coverage(values: Values) -> CalcResult:
    """Ink volume per print area for DTG coverage planning."""
    area = values.positive("print_area_cm2")
    ink = values.positive("ink_ml")
    per_100 = ink / area * 100
    return "dtg_ink_heavy" if per_100 > 4 else "dtg_ink_lean", {
        "ink_ml_per_100cm2": v.quantize(per_100, "0.001"),
        "ink_ml": v.quantize(ink, "0.001"),
    }


@C("pretreat_ml garment_area_m2", name="dtg-pretreat-dose")
def dtg_pretreat_dose(values: Values) -> CalcResult:
    """Pretreatment dose per square metre of garment surface."""
    pretreat = values.positive("pretreat_ml")
    area = values.positive("garment_area_m2")
    dose = pretreat / area
    return "pretreat_wet" if dose > 60 else "pretreat_dry", {
        "pretreat_ml_per_m2": v.quantize(dose, "0.1"),
        "pretreat_ml": v.quantize(pretreat, "0.1"),
    }


@C("underbase_ml colour_ink_ml", name="dtg-white-underbase")
def dtg_white_underbase(values: Values) -> CalcResult:
    """White underbase share of total DTG ink laid down."""
    underbase = values.positive("underbase_ml")
    colour = values.positive("colour_ink_ml")
    total = underbase + colour
    share = underbase / total * 100
    return "underbase_heavy" if share > 60 else "underbase_balanced", {
        "total_ink_ml": v.quantize(total, "0.001"),
        "underbase_share_pct": v.quantize(share),
    }


@C("cure_seconds heater_kw garments:i", name="dtg-cure-energy")
def dtg_cure_energy(values: Values) -> CalcResult:
    """Cure tunnel energy per garment at stated heater power."""
    seconds = values.positive("cure_seconds")
    power = values.positive("heater_kw")
    garments = values.positive_int("garments")
    kwh_each = power * seconds / 3600
    batch = kwh_each * garments
    return "cure_energy_high" if kwh_each > Decimal("0.05") else "cure_energy_standard", {
        "kwh_per_garment": v.quantize(kwh_each, "0.001"),
        "batch_kwh": v.quantize(batch),
    }


@C("print_height_cm carriage_cm_per_second passes:i", name="dtg-print-speed")
def dtg_print_speed(values: Values) -> CalcResult:
    """Print time from height, carriage speed and pass count."""
    height = values.positive("print_height_cm")
    speed = values.positive("carriage_cm_per_second")
    passes = values.positive_int("passes")
    seconds = height / speed * passes
    return "dtg_slow_print" if seconds > 90 else "dtg_fast_print", {
        "print_seconds": v.quantize(seconds, "0.1"),
        "prints_per_hour": v.quantize(Decimal(3600) / seconds, "0.1"),
    }


@C("total_nozzles:i blocked_nozzles:i", name="dtg-nozzle-health")
def dtg_nozzle_health(values: Values) -> CalcResult:
    """Blocked nozzle share for printhead maintenance calls."""
    total = values.positive_int("total_nozzles")
    blocked = values.nonnegative_int("blocked_nozzles")
    share = Decimal(blocked) / total * 100
    return "head_clean_needed" if share > 2 else "head_healthy", {
        "blocked_share_pct": v.quantize(share),
        "working_nozzles": total - blocked,
    }


@C("ink_ml ink_cents_per_litre", name="dtg-ink-cost")
def dtg_ink_cost(values: Values) -> CalcResult:
    """Ink cost per print from volume and litre price."""
    ink = values.positive("ink_ml")
    rate = values.positive("ink_cents_per_litre")
    cost = ink / 1000 * rate
    return "dtg_cost_high" if cost > 150 else "dtg_cost_standard", {
        "ink_cost_cents": v.quantize(cost, "1"),
        "ink_ml": v.quantize(ink, "0.001"),
    }


@C("dpi:i dot_volume_pl", name="dtg-resolution-dot")
def dtg_resolution_dot(values: Values) -> CalcResult:
    """Dot pitch from print resolution for artwork checks."""
    dpi = values.positive_int("dpi")
    volume = values.positive("dot_volume_pl")
    pitch_um = Decimal(25400) / dpi
    return "dtg_fine_detail" if dpi >= 1200 else "dtg_coarse_detail", {
        "dot_pitch_um": v.quantize(pitch_um, "0.1"),
        "dot_volume_pl": v.quantize(volume, "0.1"),
    }


@C("load_seconds print_seconds unload_seconds", name="dtg-garment-loading")
def dtg_garment_loading(values: Values) -> CalcResult:
    """Operator cycle share spent loading against printing."""
    load = values.positive("load_seconds")
    print_s = values.positive("print_seconds")
    unload = values.positive("unload_seconds")
    cycle = load + print_s + unload
    share = load / cycle * 100
    return "loading_bottleneck" if share > 25 else "loading_balanced", {
        "cycle_seconds": v.quantize(cycle, "0.1"),
        "loading_share_pct": v.quantize(share),
    }


@C("initial_density washed_density washes:i", name="dtg-wash-fastness")
def dtg_wash_fastness(values: Values) -> CalcResult:
    """Print density retained per wash cycle average."""
    initial = values.positive("initial_density")
    washed = values.positive("washed_density")
    washes = values.positive_int("washes")
    retained = washed / initial * 100
    per_wash = (100 - retained) / washes
    return "dtg_fade_fast" if per_wash > 1 else "dtg_fade_slow", {
        "retained_density_pct": v.quantize(retained),
        "loss_per_wash_pct": v.quantize(per_wash, "0.001"),
    }


@C("print_width_cm platen_width_cm print_height_cm platen_height_cm", name="dtg-platen-size")
def dtg_platen_size(values: Values) -> CalcResult:
    """Print area share of platen area for placement planning."""
    pw = values.positive("print_width_cm")
    plw = values.positive("platen_width_cm")
    ph = values.positive("print_height_cm")
    plh = values.positive("platen_height_cm")
    print_area = pw * ph
    share = print_area / (plw * plh) * 100
    return "platen_full" if share > 85 else "platen_roomy", {
        "print_area_cm2": v.quantize(print_area, "0.1"),
        "platen_share_pct": v.quantize(share),
    }


@C("room_humidity_bp:bp target_bp:bp", name="dtg-humidity-window")
def dtg_humidity_window(values: Values) -> CalcResult:
    """Room humidity deviation from the DTG target window."""
    room = values.bp_frac("room_humidity_bp")
    target = values.bp_frac("target_bp")
    deviation = (room - target) * 100
    return "humidity_outside" if abs(deviation) > 10 else "humidity_inside", {
        "deviation_points": v.quantize(deviation),
        "room_humidity_pct": v.quantize(room * 100),
    }


@C("flush_ml prints:i ink_used_ml", name="dtg-ink-waste-flush")
def dtg_ink_waste_flush(values: Values) -> CalcResult:
    """Flush waste share of ink used across a print run."""
    flush = values.positive("flush_ml")
    prints = values.positive_int("prints")
    used = values.positive("ink_used_ml")
    share = flush / used * 100
    per_print = flush / prints
    return "flush_wasteful" if share > 8 else "flush_lean", {
        "flush_share_pct": v.quantize(share),
        "flush_ml_per_print": v.quantize(per_print, "0.001"),
    }


@C("covered_colours:i palette_colours:i", name="dtg-colour-gamut")
def dtg_colour_gamut(values: Values) -> CalcResult:
    """Palette colours inside the DTG gamut share."""
    covered = values.positive_int("covered_colours")
    palette = values.positive_int("palette_colours")
    share = Decimal(covered) / palette * 100
    return "gamut_wide" if share >= 90 else "gamut_narrow", {
        "gamut_coverage_pct": v.quantize(share),
        "outside_colours": palette - covered,
    }


@C("wet_ml evaporation_ml_per_minute", name="dtg-pretreat-dry-time")
def dtg_pretreat_dry_time(values: Values) -> CalcResult:
    """Pretreatment drying minutes at stated evaporation rate."""
    wet = values.positive("wet_ml")
    rate = values.positive("evaporation_ml_per_minute")
    minutes = wet / rate
    return "pretreat_slow_dry" if minutes > 5 else "pretreat_quick_dry", {
        "dry_minutes": v.quantize(minutes, "0.1"),
        "wet_ml": v.quantize(wet, "0.1"),
    }


@C("printers:i prints_per_hour:i shift_hours", name="dtg-batch-throughput")
def dtg_batch_throughput(values: Values) -> CalcResult:
    """Batch output per shift across the DTG printer fleet."""
    printers = values.positive_int("printers")
    rate = values.positive_int("prints_per_hour")
    shift = values.positive("shift_hours")
    output = printers * rate * shift
    return "dtg_capacity_high" if output > 1000 else "dtg_capacity_low", {
        "prints_per_shift": v.quantize(output, "1"),
        "prints_per_printer": v.quantize(rate * shift, "1"),
    }


DTG_PRINTING_MODELS_CALCS: tuple[Calc, ...] = C.calcs
