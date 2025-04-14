"""Embellishment arithmetic: embroidery, print and heat press.

Decoration is sold by the motif and costed by machine time.
These calculators state embroidery output, screen setup
amortisation, colour-count cost, heat-press cycles, sequin rate
and garment-dye variation so embellished styles price honestly.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped

C = grouped("production")


@C("heads:i stitches_per_minute:i stitches_per_garment:i efficiency_bp:bp")
def embroidery_machine_output(values: Values) -> CalcResult:
    """Embroidery garments per hour from heads, speed and stitch count.

    Heads times stitches per minute over stitches per garment,
    at stated efficiency, is decorated output; against order
    quantity it states machine days before the motif is sold.
    """
    head_count = values.positive_int("heads")
    speed = values.positive_int("stitches_per_minute")
    stitches_each = values.positive_int("stitches_per_garment")
    efficiency = values.bp_frac("efficiency_bp")
    garments_hour = Decimal(head_count * speed * 60) * efficiency / stitches_each
    return "output_slow" if garments_hour < 20 else "output_held", {
        "garments_per_hour": v.quantize(garments_hour),
        "minutes_per_garment": v.quantize(Decimal(60) / garments_hour, "0.0001"),
        "garments_per_shift": v.quantize(garments_hour * 8),
    }


@C("setup_cost:m garments:i colours:i")
def screen_setup_amortisation(values: Values) -> CalcResult:
    """Screen setup cost per garment over the print run, per colour.

    Screens are fixed cost; spread over garments and colours it
    states the run length below which printing loses to transfer
    or embroidery on the same motif.
    """
    setup_cents = values.positive_int("setup_cost")
    garment_count = values.positive_int("garments")
    colour_count = values.positive_int("colours")
    total_cents = setup_cents * colour_count
    return "setup_heavy" if total_cents / garment_count > 50 else "setup_spread", {
        "total_setup_cents": total_cents,
        "cents_per_garment": v.quantize(Decimal(total_cents) / garment_count),
        "cents_per_colour_garment": v.quantize(Decimal(setup_cents) / garment_count),
    }


@C("colours:i ink_cost_per_colour:m garments:i")
def print_colour_count_cost(values: Values) -> CalcResult:
    """Ink cost of a multi-colour print per garment and run.

    Each colour adds ink, screen and registration time; ink
    cost per garment at stated colours states what simplifying
    the artwork saves before the buyer approves it.
    """
    colour_count = values.positive_int("colours")
    ink_cents = values.positive_int("ink_cost_per_colour")
    garment_count = values.positive_int("garments")
    per_garment = colour_count * ink_cents
    return "colours_dear" if colour_count > 6 else "colours_standard", {
        "cents_per_garment": per_garment,
        "run_ink_cents": per_garment * garment_count,
        "colours": colour_count,
    }


@C("presses:i cycle_seconds garments:i")
def heat_press_cycle_output(values: Values) -> CalcResult:
    """Heat-press output per hour and elapsed time for a run.

    Presses over cycle seconds is decorated output; elapsed
    hours for the run states whether transfer work fits the
    shift or queues behind sewing.
    """
    press_count = values.positive_int("presses")
    cycle_seconds = values.positive("cycle_seconds")
    garment_count = values.positive_int("garments")
    per_hour = Decimal(press_count * 3600) / cycle_seconds
    return "press_slow" if per_hour < 60 else "press_held", {
        "garments_per_hour": v.quantize(per_hour),
        "elapsed_hours": v.quantize(Decimal(garment_count) / per_hour),
        "seconds_per_garment": v.quantize(cycle_seconds / press_count),
    }


@C("sequins_per_garment:i rate_per_minute:i garments:i")
def sequin_application_rate(values: Values) -> CalcResult:
    """Sequin application minutes per garment and run hours.

    Sequins per garment over application rate is decoration
    time; run hours state whether sequin work is a motif or a
    second production line hiding in the style.
    """
    sequins_each = values.positive_int("sequins_per_garment")
    rate = values.positive_int("rate_per_minute")
    garment_count = values.positive_int("garments")
    minutes_each = Decimal(sequins_each) / rate
    return "sequins_slow" if minutes_each > 10 else "sequins_held", {
        "minutes_per_garment": v.quantize(minutes_each),
        "run_hours": v.quantize(minutes_each * garment_count / 60),
        "total_sequins": sequins_each * garment_count,
    }


@C("shade_variation_bp:bp tolerance_bp:bp garments:i")
def garment_dye_variation(values: Values) -> CalcResult:
    """Garment-dye shade variation against tolerance, pieces at risk.

    Piece dyeing varies shade garment to garment; variation
    over tolerance with run size states expected seconds before
    the dye batch commits the whole order.
    """
    variation_share = values.bp_frac("shade_variation_bp")
    tolerance_share = values.bp_frac("tolerance_bp")
    garment_count = values.positive_int("garments")
    excess_share = max(variation_share - tolerance_share, Decimal(0))
    return "variation_over" if variation_share > tolerance_share else "variation_held", {
        "variation_pct": v.quantize(variation_share * 100),
        "excess_pct": v.quantize(excess_share * 100),
        "garments_at_risk": ceil(Decimal(garment_count) * excess_share),
    }


EMBELLISHMENT_MODEL_CALCS: tuple[Calc, ...] = C.calcs
