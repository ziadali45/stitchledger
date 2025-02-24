"""Finishing arithmetic: fusing and ironing capacity, folding throughput, polybag, hanger,
tape and desiccant quantities."""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, Values, ceil, grouped, pct
from stitchledger.errors import out_of_range
from stitchledger.render import verdict_payload

C = grouped("production")


@C("pieces_per_cycle cycle_seconds temp_c pressure_bar dwell_seconds")
def fusing_press_plan(values: Values) -> dict[str, object]:
    """Fusing press throughput with temperature/pressure/dwell window.

    Interlining fusing bonds inside a window: roughly 140-160 C,
    2-4 bar, 10-20 seconds dwell for woven interlinings. Outside
    it the verdict names the leg that is out, because raising
    temperature to rescue short dwell scorches face fabric.
    """
    pieces = values.positive_int("pieces_per_cycle")
    cycle = values.positive("cycle_seconds")
    temp = values.positive("temp_c")
    pressure = values.positive("pressure_bar")
    dwell = values.positive("dwell_seconds")
    if not Decimal(140) <= temp <= Decimal(160):
        verdict = "temperature_outside_window"
    elif not Decimal(2) <= pressure <= Decimal(4):
        verdict = "pressure_outside_window"
    elif not Decimal(10) <= dwell <= Decimal(20):
        verdict = "dwell_outside_window"
    else:
        verdict = "fusing_window"
    return verdict_payload(
        verdict,
        pieces_per_hour=v.quantize(Decimal(pieces * 3600) / cycle),
        pieces_per_shift=v.quantize(Decimal(pieces * 3600 * 8) / cycle),
        dwell_share_pct=pct(dwell, cycle) if dwell <= cycle else Decimal("100.00"),
    )


@C("garments:i steam_g_per_garment ironers:i efficiency_bp:bp=8500")
def ironing_steam_use(values: Values) -> dict[str, object]:
    """Finishing steam kilograms and boiler load for a garment run.

    Steam per garment times quantity is the batch load; spread over
    the ironers at planned efficiency it becomes the hourly boiler
    demand finishing adds to dyehouse and laundry peaks.
    """
    garments = values.positive_int("garments")
    steam_g = values.positive("steam_g_per_garment")
    ironers = values.positive_int("ironers")
    efficiency = values.bp_frac("efficiency_bp")
    if efficiency <= 0:
        raise out_of_range("efficiency_bp must be positive", field="efficiency_bp")
    total_kg = Decimal(garments) * steam_g / 1000
    return {
        "total_steam_kg": v.quantize(total_kg, "0.1"),
        "steam_kg_per_ironer": v.quantize(total_kg / ironers, "0.1"),
        "effective_ironers": v.quantize(Decimal(ironers) * efficiency),
        "kg_per_1000_garments": v.quantize(steam_g, "0.1"),
    }


@C("folders:i seconds_per_garment efficiency_bp:bp garments:i")
def folding_throughput_plan(values: Values) -> dict[str, object]:
    """Folding-table output and hours to clear a garment quantity."""
    folders = values.positive_int("folders")
    seconds = values.positive("seconds_per_garment")
    efficiency = values.bp_frac("efficiency_bp")
    garments = values.positive_int("garments")
    if efficiency <= 0:
        raise out_of_range("efficiency_bp must be positive", field="efficiency_bp")
    per_hour = Decimal(folders * 3600) * efficiency / seconds
    return {
        "garments_per_hour": v.quantize(per_hour),
        "garments_per_shift": v.quantize(per_hour * 8),
        "hours_to_clear": v.quantize(Decimal(garments) / per_hour),
        "folder_hours": v.quantize(Decimal(garments) * seconds / 3600 / efficiency),
    }


@C("folded_length_cm folded_width_cm folded_thickness_cm clearance_cm=2 film_microns=40")
def polybag_size_plan(values: Values) -> dict[str, object]:
    """Polybag dimensions and film weight for a folded garment.

    Bag width wraps the folded width plus thickness; bag length is
    folded length plus flap clearance. Film weight from area times
    gauge at polyethylene density 0.92 g/cm3 gives bags per kilogram
    of film, the unit film is bought in.
    """
    length = values.positive("folded_length_cm")
    width = values.positive("folded_width_cm")
    thickness = values.positive("folded_thickness_cm")
    clearance = values.decimal("clearance_cm")
    microns = values.positive("film_microns")
    bag_width = width + thickness + clearance
    bag_length = length + clearance * 2
    area_cm2 = bag_width * bag_length * 2
    film_g = area_cm2 * (microns / 10000) * Decimal("0.92")
    return {
        "bag_width_cm": v.quantize(bag_width, "0.1"),
        "bag_length_cm": v.quantize(bag_length, "0.1"),
        "film_area_cm2": v.quantize(area_cm2, "0.1"),
        "film_g_per_bag": v.quantize(film_g, "0.001"),
        "bags_per_kg_film": v.quantize(Decimal(1000) / film_g),
    }


@C("garments:i garment_thickness_cm rail_length_cm carton_cbm")
def hanger_pack_cube(values: Values) -> dict[str, object]:
    """Hanger-packed garments per rail and carton cube per garment.

    Garments on hangers pack by thickness along the rail; the cube
    figure compares hanger pack against flat pack for freight, where
    hanger garments usually cost two to three times the volume.
    """
    garments = values.positive_int("garments")
    thickness = values.positive("garment_thickness_cm")
    rail = values.positive("rail_length_cm")
    carton_cbm = values.positive("carton_cbm")
    per_rail = int(rail / thickness)
    if per_rail <= 0:
        raise out_of_range(
            "garment_thickness_cm exceeds rail_length_cm", field="garment_thickness_cm"
        )
    rails = ceil(Decimal(garments) / per_rail)
    return {
        "garments_per_rail": per_rail,
        "rails_required": rails,
        "last_rail_garments": garments - (rails - 1) * per_rail,
        "cbm_per_garment": v.quantize(carton_cbm / per_rail, "0.0001"),
        "total_cbm": v.quantize(carton_cbm * rails, "0.001"),
    }


@C("carton_length_cm carton_width_cm carton_height_cm overlap_cm=10 cartons:i roll_metres=100")
def carton_seal_tape(values: Values) -> dict[str, object]:
    """Sealing-tape metres and rolls for a carton quantity.

    Tape runs the carton length plus end overlaps, top and bottom
    for an H-seal. Rolls are whole: the part roll left over is
    stated because tape is ordered by the roll, not the metre.
    """
    length = values.positive("carton_length_cm")
    width = values.positive("carton_width_cm")
    height = values.positive("carton_height_cm")
    overlap = values.decimal("overlap_cm")
    cartons = values.positive_int("cartons")
    roll_metres = values.positive("roll_metres")
    if width <= 0 or height <= 0:
        raise out_of_range("carton dimensions must be positive")
    per_carton_m = 2 * (length + 2 * overlap) / 100
    total_m = per_carton_m * cartons
    rolls = ceil(total_m / roll_metres)
    return {
        "tape_m_per_carton": v.quantize(per_carton_m, "0.001"),
        "total_tape_m": v.quantize(total_m, "0.1"),
        "rolls_required": rolls,
        "leftover_m": v.quantize(rolls * roll_metres - total_m, "0.1"),
        "carton_face_cm2": v.quantize(length * width, "0.1"),
    }


@C("carton_cbm moisture_factor_g_per_cbm=120 sachet_g=10 cartons:i")
def desiccant_quantity_plan(values: Values) -> dict[str, object]:
    """Desiccant sachets per carton from cube and moisture factor.

    The moisture factor is grams of desiccant per cubic metre for
    the route and season, stated by the packaging supplier; sachets
    round up per carton because a part sachet cannot be shared
    between cartons once they are sealed.
    """
    cbm = values.positive("carton_cbm")
    factor = values.positive("moisture_factor_g_per_cbm")
    sachet = values.positive("sachet_g")
    cartons = values.positive_int("cartons")
    grams_each = cbm * factor
    sachets_each = ceil(grams_each / sachet)
    return verdict_payload(
        "humid_route" if factor > 150 else "standard_route",
        grams_per_carton=v.quantize(grams_each, "0.1"),
        sachets_per_carton=sachets_each,
        total_sachets=sachets_each * cartons,
        total_desiccant_kg=v.quantize(Decimal(sachets_each * cartons) * sachet / 1000, "0.001"),
    )


FINISHING_MODEL_CALCS: tuple[Calc, ...] = C.calcs
