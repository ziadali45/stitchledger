"""Sewing arithmetic: stitch density, thread split by class, elastic stretch, buttonhole
and bartack cycles, needle selection, seam strength."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")

# One inch of stitching at one stitch per inch; thread split factors
# by stitch class are metres of thread per metre of seam for the
# needle, bobbin/looper and cover threads at balanced tension.

CM_PER_INCH = Decimal("2.54")


THREAD_SPLIT = {
    "lockstitch": (Decimal("1.6"), Decimal("1.6"), Decimal("0")),
    "overlock3": (Decimal("1.4"), Decimal("3.2"), Decimal("3.2")),
    "overlock5": (Decimal("2.8"), Decimal("4.5"), Decimal("4.5")),
    "coverstitch": (Decimal("3.2"), Decimal("2.4"), Decimal("1.8")),
}


@C("spi")
def stitch_density_convert(values: Values) -> dict[str, object]:
    """Convert stitches per inch to per centimetre and stitch length.

    Buyer specifications state SPI, machine dials state stitch
    length in millimetres, and seam-strength maths wants stitches
    per centimetre. One density, three spellings, stated together
    so a spec sheet and a machine setting can be checked directly.
    """
    spi = values.positive("spi")
    per_cm = spi / CM_PER_INCH
    length_mm = Decimal(10) / per_cm
    return verdict_payload(
        "fine" if spi >= 12 else "standard" if spi >= 8 else "coarse",
        spi=v.quantize(spi),
        stitches_per_cm=v.quantize(per_cm, "0.001"),
        stitch_length_mm=v.quantize(length_mm, "0.001"),
        stitches_per_metre=ceil(per_cm * 100),
    )


@C("seam_metres_per_garment garments:i stitch_class:t=lockstitch waste_bp:bp=500")
def seam_thread_split(values: Values) -> dict[str, object]:
    """Needle, looper and cover thread metres for a garment run.

    Thread per metre of seam depends on stitch class: a lockstitch
    splits evenly between needle and bobbin, overlock loopers carry
    most of the thread, coverstitch spreads it three ways. The
    factors are stated in the module table at balanced tension;
    waste covers cone ends, rethreading and seam repairs.
    """
    seam = values.positive("seam_metres_per_garment")
    garments = values.positive_int("garments")
    stitch_class = str(values["stitch_class"])
    waste = values.bp_frac("waste_bp")
    if stitch_class not in THREAD_SPLIT:
        raise out_of_range(
            f"stitch_class must be one of {', '.join(sorted(THREAD_SPLIT))}", field="stitch_class"
        )
    needle_factor, looper_factor, cover_factor = THREAD_SPLIT[stitch_class]
    seam_total = seam * garments * (1 + waste)
    needle = seam_total * needle_factor
    looper = seam_total * looper_factor
    cover = seam_total * cover_factor
    return {
        "stitch_class": stitch_class,
        "seam_metres": v.quantize(seam_total, "0.1"),
        "needle_thread_m": v.quantize(needle, "0.1"),
        "looper_thread_m": v.quantize(looper, "0.1"),
        "cover_thread_m": v.quantize(cover, "0.1"),
        "total_thread_m": v.quantize(needle + looper + cover, "0.1"),
        "thread_m_per_garment": v.quantize((needle + looper + cover) / garments),
    }


@C("relaxed_cm stretched_cm recovery_bp:bp=9500")
def elastic_stretch_ratio(values: Values) -> dict[str, object]:
    """Elastic stretch percentage and recovered length after release.

    Stretch is extension over relaxed length; recovery is how much
    of the extension the elastic gives back. A waistband elastic
    stretched past about 80% rarely recovers fully, so the verdict
    separates working stretch from over-stretch even when the
    recovery figure is stated optimistically.
    """
    relaxed = values.positive("relaxed_cm")
    stretched = values.positive("stretched_cm")
    recovery = values.bp_frac("recovery_bp")
    if stretched < relaxed:
        raise out_of_range("stretched_cm must not be below relaxed_cm", field="stretched_cm")
    if recovery > 1:
        raise out_of_range("recovery_bp must be within 10000", field="recovery_bp")
    extension = stretched - relaxed
    stretch_pct = pct(extension, relaxed)
    recovered = relaxed + extension * (1 - recovery)
    return verdict_payload(
        "over_stretched"
        if stretch_pct > 80
        else "working_stretch"
        if stretch_pct >= 25
        else "light_stretch",
        extension_cm=v.quantize(extension),
        stretch_pct=stretch_pct,
        recovered_length_cm=v.quantize(recovered),
        permanent_growth_cm=v.quantize(recovered - relaxed),
    )


@C("buttonholes_per_garment cycle_seconds handling_seconds garments:i")
def buttonhole_cycle_plan(values: Values) -> dict[str, object]:
    """Buttonhole machine output and run time for a garment quantity.

    Cycle time is sewing plus handling per buttonhole; handling
    usually exceeds sewing, which is why a second operator loading
    while the machine sews is priced by the utilisation split here.
    """
    per_garment = values.positive_int("buttonholes_per_garment")
    cycle = values.positive("cycle_seconds")
    handling = values.decimal("handling_seconds")
    garments = values.positive_int("garments")
    seconds_each = cycle + handling
    total_seconds = seconds_each * per_garment * garments
    return {
        "seconds_per_buttonhole": v.quantize(seconds_each, "0.1"),
        "buttonholes_total": per_garment * garments,
        "garments_per_hour": v.quantize(Decimal(3600) / (seconds_each * per_garment)),
        "run_hours": v.quantize(total_seconds / 3600),
        "sewing_share_pct": pct(cycle, seconds_each),
    }


@C("bartacks_per_garment stitches_per_bartack:i machine_rpm:i handling_seconds garments:i")
def bartack_capacity_plan(values: Values) -> dict[str, object]:
    """Bartack output from stitch count, machine speed and handling.

    Sewing seconds are stitches over revolutions per second; at
    typical bartack counts that is under two seconds, so handling
    sets capacity and the sewing share shows how little a faster
    machine would buy.
    """
    per_garment = values.positive_int("bartacks_per_garment")
    stitches = values.positive_int("stitches_per_bartack")
    rpm = values.positive_int("machine_rpm")
    handling = values.decimal("handling_seconds")
    garments = values.positive_int("garments")
    sewing_seconds = Decimal(stitches * 60) / Decimal(rpm)
    seconds_each = sewing_seconds + handling
    total_seconds = seconds_each * per_garment * garments
    return {
        "sewing_seconds_each": v.quantize(sewing_seconds, "0.001"),
        "seconds_per_bartack": v.quantize(seconds_each, "0.001"),
        "bartacks_total": per_garment * garments,
        "garments_per_hour": v.quantize(Decimal(3600) / (seconds_each * per_garment)),
        "run_hours": v.quantize(total_seconds / 3600),
        "sewing_share_pct": pct(sewing_seconds, seconds_each),
    }


@C("fabric_gsm plies:i")
def needle_size_select(values: Values) -> dict[str, object]:
    """Recommended needle size (Nm) from fabric weight and ply count.

    Stated table over total sewn weight (gsm x plies): under 200 is
    fine shirting at Nm 65-75, 200-450 standard at 75-90, 450-800
    heavy at 90-110, above that denim and canvas at 110-130. The
    midpoint is the starting needle; ballpoint versus sharp is a
    fabric-structure choice this weight table does not make.
    """
    gsm = values.positive("fabric_gsm")
    plies = values.positive_int("plies")
    total = gsm * plies
    if total < 200:
        low, high, verdict = 65, 75, "fine"
    elif total <= 450:
        low, high, verdict = 75, 90, "standard"
    elif total <= 800:
        low, high, verdict = 90, 110, "heavy"
    else:
        low, high, verdict = 110, 130, "extra_heavy"
    return verdict_payload(
        verdict,
        sewn_weight_gsm=v.quantize(total, "0.1"),
        needle_nm_low=low,
        needle_nm_high=high,
        needle_nm_start=(low + high) // 2,
        needle_singer_start=(low + high) // 2 * 10 // 16,
    )


@C("thread_tenacity_cn stitches_per_cm seam_efficiency_bp:bp=8500")
def seam_strength_estimate(values: Values) -> dict[str, object]:
    """Seam breaking strength per centimetre from thread and density.

    Each stitch carries two thread legs in a lockstitch; seam
    strength is legs x stitches per cm x thread tenacity, discounted
    by seam efficiency for needle damage and uneven loading. It is
    an estimate for comparing constructions, not a substitute for
    pulling the seam on a tensile tester.
    """
    tenacity = values.positive("thread_tenacity_cn")
    density = values.positive("stitches_per_cm")
    efficiency = values.bp_frac("seam_efficiency_bp")
    if efficiency <= 0 or efficiency > 1:
        raise out_of_range("seam_efficiency_bp must be within 1..10000", field="seam_efficiency_bp")
    strength_cn = 2 * density * tenacity * efficiency
    return verdict_payload(
        "strong" if strength_cn >= 2000 else "standard" if strength_cn >= 1000 else "weak",
        strength_cn_per_cm=v.quantize(strength_cn, "0.1"),
        strength_n_per_cm=v.quantize(strength_cn / 100, "0.01"),
        strength_kgf_per_cm=v.quantize(strength_cn / Decimal("980.665"), "0.001"),
        theoretical_cn_per_cm=v.quantize(2 * density * tenacity, "0.1"),
    )


SEWING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
