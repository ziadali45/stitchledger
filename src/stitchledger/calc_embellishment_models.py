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
from stitchledger.errors import out_of_range

C = grouped("production")


@C("applique_area_cm2 garment_area_cm2 fabric_cost_per_m2:m")
def applique_fabric_cost(values: Values) -> CalcResult:
    """Appliqué fabric cost per garment from motif area share.

    Motif area over garment area with fabric price states
    appliqué material cost; labour excluded and named, so the
    figure is not mistaken for total decoration cost.
    """
    applique_area = values.positive("applique_area_cm2")
    garment_area = values.positive("garment_area_cm2")
    fabric_rate = values.positive_int("fabric_cost_per_m2")
    if applique_area > garment_area:
        raise out_of_range(
            "applique_area_cm2 cannot exceed garment_area_cm2", field="applique_area_cm2"
        )
    cost_cents = ceil(applique_area / 10000 * fabric_rate)
    return "applique_large" if applique_area / garment_area > Decimal(
        "0.25"
    ) else "applique_standard", {
        "cost_cents_per_garment": cost_cents,
        "area_share_pct": v.quantize(applique_area * 100 / garment_area),
        "applique_area_cm2": v.quantize(applique_area),
    }


C.models(
    "embroidery-machine-output|heads:i stitches_per_minute:i stitches_per_garment:i "
    "efficiency_bp:bp|head_count:positive_int:heads,speed:positive_int:stitches_per_minute,"
    "stitches_each:positive_int:stitches_per_garment,efficiency:bp_frac:efficiency_bp|"
    "garments_hour=Decimal(head_count * speed * 60) * efficiency / stitches_each|output_slow "
    "output_held garments_hour < 20|garments_per_hour=v.quantize(garments_hour);"
    "minutes_per_garment=v.quantize(Decimal(60) / garments_hour, '0.0001');"
    "garments_per_shift=v.quantize(garments_hour * 8)|Embroidery garments per hour from heads, "
    "speed and stitch count.~Heads times stitches per minute over stitches per garment, at "
    "stated efficiency, is decorated output, against order quantity it states machine days "
    "before the motif is sold.",
    "screen-setup-amortisation|setup_cost:m garments:i colours:i|"
    "setup_cents:positive_int:setup_cost,garment_count:positive_int:garments,"
    "colour_count:positive_int:colours|total_cents=setup_cents * colour_count|setup_heavy "
    "setup_spread total_cents / garment_count > 50|total_setup_cents=total_cents;"
    "cents_per_garment=v.quantize(Decimal(total_cents) / garment_count);"
    "cents_per_colour_garment=v.quantize(Decimal(setup_cents) / garment_count)|Screen setup "
    "cost per garment over the print run, per colour.~Screens are fixed cost, spread over "
    "garments and colours it states the run length below which printing loses to transfer or "
    "embroidery on the same motif.",
    "print-colour-count-cost|colours:i ink_cost_per_colour:m garments:i|"
    "colour_count:positive_int:colours,ink_cents:positive_int:ink_cost_per_colour,"
    "garment_count:positive_int:garments|per_garment=colour_count * ink_cents|colours_dear "
    "colours_standard colour_count > 6|cents_per_garment=per_garment;run_ink_cents=per_garment "
    "* garment_count;colours=colour_count|Ink cost of a multi-colour print per garment and "
    "run.~Each colour adds ink, screen and registration time, ink cost per garment at stated "
    "colours states what simplifying the artwork saves before the buyer approves it.",
    "heat-press-cycle-output|presses:i cycle_seconds garments:i|"
    "press_count:positive_int:presses,cycle_seconds:positive:cycle_seconds,"
    "garment_count:positive_int:garments|per_hour=Decimal(press_count * 3600) / cycle_seconds|"
    "press_slow press_held per_hour < 60|garments_per_hour=v.quantize(per_hour);"
    "elapsed_hours=v.quantize(Decimal(garment_count) / per_hour);"
    "seconds_per_garment=v.quantize(cycle_seconds / press_count)|Heat-press output per hour "
    "and elapsed time for a run.~Presses over cycle seconds is decorated output, elapsed hours "
    "for the run states whether transfer work fits the shift or queues behind sewing.",
    "sequin-application-rate|sequins_per_garment:i rate_per_minute:i garments:i|"
    "sequins_each:positive_int:sequins_per_garment,rate:positive_int:rate_per_minute,"
    "garment_count:positive_int:garments|minutes_each=Decimal(sequins_each) / rate|"
    "sequins_slow sequins_held minutes_each > 10|minutes_per_garment=v.quantize(minutes_each);"
    "run_hours=v.quantize(minutes_each * garment_count / 60);total_sequins=sequins_each * "
    "garment_count|Sequin application minutes per garment and run hours.~Sequins per garment "
    "over application rate is decoration time, run hours state whether sequin work is a motif "
    "or a second production line hiding in the style.",
    "garment-dye-variation|shade_variation_bp:bp tolerance_bp:bp garments:i|"
    "variation_share:bp_frac:shade_variation_bp,tolerance_share:bp_frac:tolerance_bp,"
    "garment_count:positive_int:garments|excess_share=max(variation_share - tolerance_share, "
    "Decimal(0))|variation_over variation_held variation_share > tolerance_share|"
    "variation_pct=v.quantize(variation_share * 100);excess_pct=v.quantize(excess_share * 100);"
    "garments_at_risk=ceil(Decimal(garment_count) * excess_share)|Garment-dye shade variation "
    "against tolerance, pieces at risk.~Piece dyeing varies shade garment to garment, "
    "variation over tolerance with run size states expected seconds before the dye batch "
    "commits the whole order.",
    "embroidery-thread-cones|thread_metres_per_garment garments:i cone_metres|"
    "metres_each:positive:thread_metres_per_garment,garment_count:positive_int:garments,"
    "cone_metres:positive:cone_metres|total_metres=metres_each * garment_count|thread_heavy "
    "thread_standard metres_each > 100|total_metres=v.quantize(total_metres);"
    "cones_required=ceil(total_metres / cone_metres);"
    "metres_per_garment=v.quantize(metres_each)|Embroidery thread cones required for a "
    "decorated run.~Thread per garment times run size over cone length is cones to order, "
    "stated with metres it stops the embroidery room stopping mid-order for a colour nobody "
    "stocked.",
    "screen-ink-consumption|ink_kg coverage_bp:bp garments:i|ink_kg:positive:ink_kg,"
    "coverage_share:bp_frac:coverage_bp,garment_count:positive_int:garments|grams_each=ink_kg "
    "* 1000 / garment_count|ink_heavy ink_standard coverage_share > Decimal('0.5')|"
    "grams_per_garment=v.quantize(grams_each, '0.0001');coverage_pct=v.quantize(coverage_share "
    "* 100);ink_kg=v.quantize(ink_kg)|Screen ink consumed per garment at stated coverage "
    "share.~Ink mass over garments, adjusted by coverage, is ink cost driver per piece, heavy "
    "coverage stated plainly is what makes discharge prints price differently from spot prints.",
    "transfer-vs-print-cost|transfer_cost:m press_cost:m garments:i|"
    "transfer_cents:positive_int:transfer_cost,press_cents:positive_int:press_cost,"
    "garment_count:positive_int:garments|per_garment=transfer_cents + press_cents|"
    "transfer_dear transfer_standard per_garment > 100|cents_per_garment=per_garment;"
    "run_cost_cents=per_garment * garment_count;garments=garment_count|Heat-transfer total "
    "cost against screen print for a run.~Transfer unit cost plus pressing against print run "
    "cost states the crossover quantity where screens win, below it transfers are cheaper "
    "however the artwork looks.",
    "beadwork-labour-time|beads_per_garment:i minutes_per_bead garments:i|"
    "beads_each:positive_int:beads_per_garment,minutes_each:positive:minutes_per_bead,"
    "garment_count:positive_int:garments|minutes_garment=Decimal(beads_each) * minutes_each|"
    "beadwork_slow beadwork_held minutes_garment > 30|"
    "minutes_per_garment=v.quantize(minutes_garment);run_hours=v.quantize(minutes_garment * "
    "garment_count / 60);total_beads=beads_each * garment_count|Beadwork minutes per garment "
    "and run labour hours.~Hand beadwork is labour sold as decoration, minutes per garment and "
    "run hours state whether the style is couture pricing or a loss dressed as craft.",
    "print-fade-projection|wash_cycles:i fade_bp_per_cycle:bp tolerance_bp:bp|"
    "cycle_count:positive_int:wash_cycles,fade_share:bp_frac:fade_bp_per_cycle,"
    "tolerance_share:bp_frac:tolerance_bp|total_fade=fade_share * cycle_count|fade_over "
    "fade_held total_fade > tolerance_share|total_fade_pct=v.quantize(total_fade * 100);"
    "tolerance_pct=v.quantize(tolerance_share * 100);cycles_to_tolerance=ceil(tolerance_share "
    "/ fade_share) if fade_share else 0|Projected print fade over wash cycles against "
    "tolerance.~Fade per cycle accumulated over stated washes states whether the print still "
    "looks sold after a season, beyond tolerance is a returns problem priced in advance.",
)

EMBELLISHMENT_MODEL_CALCS: tuple[Calc, ...] = C.calcs
