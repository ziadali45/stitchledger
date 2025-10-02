"""Lingerie construction arithmetic: wire, band, strap and cup.

Support garments are sized by load paths and elastic
moduli; each calculator states its fit model.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped, pct

C = grouped("production")


@C("cup_arc_cm wire_allowance_cm", name="lingerie-underwire-length")
def lingerie_underwire_length(values: Values) -> CalcResult:
    """Underwire length from cup arc plus channel allowance."""
    arc = values.positive("cup_arc_cm")
    allowance = values.positive("wire_allowance_cm")
    wire = arc + allowance * 2
    return "wire_long" if wire > 28 else "wire_standard", {
        "wire_length_cm": v.quantize(wire, "0.1"),
        "arc_share_pct": pct(arc, wire),
    }


@C("band_rest_cm band_stretched_cm", name="lingerie-band-stretch")
def lingerie_band_stretch(values: Values) -> CalcResult:
    """Band stretch share from rest to stretched length."""
    rest = values.positive("band_rest_cm")
    stretched = values.positive("band_stretched_cm")
    stretch = (stretched - rest) / rest * 100
    return "band_firm" if stretch < 25 else "band_soft", {
        "band_stretch_pct": v.quantize(stretch),
        "extension_cm": v.quantize(stretched - rest, "0.1"),
    }


@C("bust_weight_kg strap_width_mm", name="lingerie-strap-load")
def lingerie_strap_load(values: Values) -> CalcResult:
    """Strap load per millimetre of strap width at bust weight."""
    weight = values.positive("bust_weight_kg")
    width = values.positive("strap_width_mm")
    per_strap = weight / 2
    per_mm = per_strap * 1000 / width
    return "strap_digging" if per_mm > 90 else "strap_comfortable", {
        "load_per_strap_kg": v.quantize(per_strap, "0.001"),
        "grams_per_mm": v.quantize(per_mm, "0.1"),
    }


@C("cup_depth_cm cup_width_cm cup_height_cm", name="lingerie-cup-volume")
def lingerie_cup_volume(values: Values) -> CalcResult:
    """Cup volume estimate from depth, width and height ellipsoid."""
    depth = values.positive("cup_depth_cm")
    width = values.positive("cup_width_cm")
    height = values.positive("cup_height_cm")
    volume = Decimal("0.5236") * depth * width * height
    return "cup_full" if volume > 600 else "cup_shallow", {
        "cup_volume_ml": v.quantize(volume, "0.1"),
        "depth_share_pct": pct(depth, width),
    }


@C("elastic_width_mm extension_bp:bp force_n", name="lingerie-elastic-tension")
def lingerie_elastic_tension(values: Values) -> CalcResult:
    """Elastic tension per millimetre at stated extension."""
    width = values.positive("elastic_width_mm")
    extension = values.bp_frac("extension_bp")
    force = values.positive("force_n")
    per_mm = force / width
    modulus = force / extension
    return "elastic_harsh" if per_mm > Decimal("0.4") else "elastic_gentle", {
        "tension_n_per_mm": v.quantize(per_mm, "0.001"),
        "modulus_n": v.quantize(modulus),
    }


@C("lace_length_m garments:i waste_bp:bp", name="lingerie-lace-consumption")
def lingerie_lace_consumption(values: Values) -> CalcResult:
    """Lace metres per garment including cutting waste."""
    lace = values.positive("lace_length_m")
    garments = values.positive_int("garments")
    waste = values.bp_frac("waste_bp")
    net = lace / garments
    gross = net * (1 + waste)
    return "lace_heavy_use" if gross > 2 else "lace_lean_use", {
        "net_lace_m": v.quantize(net, "0.001"),
        "gross_lace_m": v.quantize(gross, "0.001"),
    }


@C("rows:i hook_spacing_mm band_depth_mm", name="lingerie-hook-eye-rows")
def lingerie_hook_eye_rows(values: Values) -> CalcResult:
    """Hook-and-eye column depth against band depth."""
    rows = values.positive_int("rows")
    spacing = values.positive("hook_spacing_mm")
    depth = values.positive("band_depth_mm")
    column = rows * spacing
    share = column / depth * 100
    return "closure_deep" if share > 90 else "closure_shallow", {
        "column_depth_mm": v.quantize(column, "0.1"),
        "band_share_pct": v.quantize(share),
    }


@C("foam_sheets:i cups_per_sheet:i reject_bp:bp", name="lingerie-moulded-cup-yield")
def lingerie_moulded_cup_yield(values: Values) -> CalcResult:
    """Moulded cups yielded per foam sheet after rejects."""
    sheets = values.positive_int("foam_sheets")
    per_sheet = values.positive_int("cups_per_sheet")
    rejects = values.bp_frac("reject_bp")
    gross = sheets * per_sheet
    good = Decimal(gross) * (1 - rejects)
    return "moulding_efficient" if rejects < Decimal("0.05") else "moulding_wasteful", {
        "gross_cups": gross,
        "good_cups": v.quantize(good, "1"),
    }


@C("layers:i layer_thickness_mm", name="lingerie-seam-bulk")
def lingerie_seam_bulk(values: Values) -> CalcResult:
    """Seam bulk thickness across stacked lingerie layers."""
    layers = values.positive_int("layers")
    thickness = values.positive("layer_thickness_mm")
    bulk = layers * thickness
    return "seam_bulky" if bulk > 3 else "seam_flat", {
        "seam_bulk_mm": v.quantize(bulk, "0.001"),
        "layer_count": layers,
    }


@C("force_n extension_cm width_cm", name="lingerie-powernet-modulus")
def lingerie_powernet_modulus(values: Values) -> CalcResult:
    """Powernet modulus from force over extension and width."""
    force = values.positive("force_n")
    extension = values.positive("extension_cm")
    width = values.positive("width_cm")
    modulus = force / extension
    per_cm = force / width
    return "powernet_firm" if modulus > 2 else "powernet_soft", {
        "modulus_n_per_cm": v.quantize(modulus, "0.001"),
        "force_per_cm_width": v.quantize(per_cm, "0.001"),
    }


@C("apex_height_cm cup_height_cm", name="lingerie-apex-position")
def lingerie_apex_position(values: Values) -> CalcResult:
    """Apex height share of cup height for pattern balance."""
    apex = values.positive("apex_height_cm")
    cup = values.positive("cup_height_cm")
    share = apex / cup * 100
    return "apex_high" if share > 60 else "apex_centred", {
        "apex_share_pct": v.quantize(share),
        "apex_height_cm": v.quantize(apex, "0.1"),
    }


@C("gore_cm bust_spacing_cm", name="lingerie-gore-width")
def lingerie_gore_width(values: Values) -> CalcResult:
    """Centre gore width against bust point spacing."""
    gore = values.positive("gore_cm")
    spacing = values.positive("bust_spacing_cm")
    share = gore / spacing * 100
    return "gore_wide" if share > 15 else "gore_narrow", {
        "gore_share_pct": v.quantize(share),
        "gore_width_cm": v.quantize(gore, "0.1"),
    }


@C("channel_width_mm wire_diameter_mm", name="lingerie-wire-channel")
def lingerie_wire_channel(values: Values) -> CalcResult:
    """Wire channel clearance over wire diameter for insertion."""
    channel = values.positive("channel_width_mm")
    wire = values.positive("wire_diameter_mm")
    clearance = channel - wire
    share = clearance / wire * 100
    return "channel_loose" if share > 60 else "channel_snug", {
        "clearance_mm": v.quantize(clearance, "0.001"),
        "clearance_share_pct": v.quantize(share),
    }


@C("leg_opening_cm elastic_rest_cm", name="lingerie-brief-leg-elastic")
def lingerie_brief_leg_elastic(values: Values) -> CalcResult:
    """Leg elastic negative ease against opening circumference."""
    opening = values.positive("leg_opening_cm")
    elastic = values.positive("elastic_rest_cm")
    ease = (elastic - opening) / opening * 100
    return "leg_tight" if ease < -15 else "leg_relaxed", {
        "negative_ease_pct": v.quantize(ease),
        "elastic_length_cm": v.quantize(elastic, "0.1"),
    }


@C("strap_load_n friction_bp:bp", name="lingerie-adjuster-slip")
def lingerie_adjuster_slip(values: Values) -> CalcResult:
    """Adjuster holding force from strap load and friction share."""
    load = values.positive("strap_load_n")
    friction = values.bp_frac("friction_bp")
    holding = load * friction
    slip = load - holding
    return "adjuster_slips" if slip > holding else "adjuster_holds", {
        "holding_force_n": v.quantize(holding, "0.001"),
        "slip_force_n": v.quantize(slip, "0.001"),
    }


@C("units_by_size total_units:i", name="lingerie-size-ratio")
def lingerie_size_ratio(values: Values) -> CalcResult:
    """Size ratio share of a production run for one size."""
    units = values.positive_int("units_by_size")
    total = values.positive_int("total_units")
    share = Decimal(units) / total * 100
    return "size_core" if share >= 15 else "size_tail", {
        "size_share_pct": v.quantize(share),
        "other_units": total - units,
    }


LINGERIE_MODELS_CALCS: tuple[Calc, ...] = C.calcs
