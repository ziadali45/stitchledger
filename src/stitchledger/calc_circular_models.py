"""Circular-economy arithmetic: water, fibre, waste and take-back.

Buyer sustainability questionnaires ask for numbers the factory
must compute, not assert: water per garment, microfibre shed,
recycled content mass balance, packaging fees and what repair or
resale recovers from a returned garment.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, ceil, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


@C("water_litres garments:i reuse_bp:bp=0")
def water_footprint_garment(values: Values) -> CalcResult:
    """Process water per garment net of the reused share.

    Wet processing dominates a garment's water footprint; reuse
    through recycling cuts fresh intake, and litres per garment is
    the figure buyer scorecards compare between factories.
    """
    water_litres = values.positive("water_litres")
    garment_count = values.positive_int("garments")
    reuse_share = values.bp_frac("reuse_bp")
    fresh_water = water_litres * (1 - reuse_share)
    per_garment = fresh_water / garment_count
    return "water_heavy" if per_garment > 50 else "water_lean", {
        "fresh_water_litres": v.quantize(fresh_water),
        "litres_per_garment": v.quantize(per_garment),
        "reused_litres": v.quantize(water_litres * reuse_share),
    }


@C("fabric_kg shed_mg_per_kg washes:i")
def microfibre_shedding(values: Values) -> CalcResult:
    """Microfibre mass shed over the stated wash count.

    Synthetic cloth sheds fibre every wash; total shed mass from a
    production lot states the filtration duty the effluent plant
    and the product claim both have to answer for.
    """
    fabric_kg = values.positive("fabric_kg")
    shed_rate = values.positive("shed_mg_per_kg")
    wash_count = values.positive_int("washes")
    shed_mg = fabric_kg * shed_rate * wash_count
    return "shedding_high" if shed_rate > 100 else "shedding_low", {
        "shed_mg_total": v.quantize(shed_mg, "1"),
        "shed_grams_total": v.quantize(shed_mg / 1000),
        "shed_mg_per_wash": v.quantize(fabric_kg * shed_rate, "1"),
    }


@C("recycled_kg total_kg claimed_bp:bp")
def recycled_mass_balance(values: Values) -> CalcResult:
    """Recycled content share against the claimed percentage.

    Mass balance is the audit trail for recycled claims: input
    recycled mass over total mass must cover the claim on the
    label, or the claim is greenwash with a certificate attached.
    """
    recycled_kg = values.decimal("recycled_kg")
    total_kg = values.positive("total_kg")
    claimed_share = values.bp_frac("claimed_bp")
    if recycled_kg > total_kg:
        raise out_of_range("recycled_kg cannot exceed total_kg", field="recycled_kg")
    actual_share = recycled_kg / total_kg
    return "claim_unsupported" if actual_share < claimed_share else "claim_covered", {
        "actual_recycled_pct": v.quantize(actual_share * 100),
        "claim_gap_pct": v.quantize((actual_share - claimed_share) * 100),
        "virgin_kg": v.quantize(total_kg - recycled_kg),
    }


@C("organic_premium_bp:bp fabric_cost:m garments:i")
def organic_premium_cost(values: Values) -> CalcResult:
    """Organic cotton premium per garment and across the order.

    Certified fibre carries a price premium the buyer may or may
    not fund; premium per garment against margin states whether
    the organic claim is priced or absorbed.
    """
    premium_rate = values.bp_frac("organic_premium_bp")
    fabric_cents = values.positive_int("fabric_cost")
    garment_count = values.positive_int("garments")
    premium_each = Decimal(fabric_cents) * premium_rate
    return "premium_unfunded" if premium_rate > Decimal("0.2") else "premium_modest", {
        "premium_cents_per_garment": ceil(premium_each),
        "order_premium_cents": ceil(premium_each * garment_count),
        "fabric_with_premium_cents": fabric_cents + ceil(premium_each),
    }


@C("sludge_kg disposal_cost_per_kg:m dry_solids_bp:bp")
def sludge_disposal_cost(values: Values) -> CalcResult:
    """Effluent sludge disposal cost at the stated dry-solids share.

    Sludge is mostly water the factory pays to truck away; dry
    solids share states how much of the disposal bill is water and
    what dewatering would save.
    """
    sludge_kg = values.positive("sludge_kg")
    disposal_cents = values.positive_int("disposal_cost_per_kg")
    solids_share = values.bp_frac("dry_solids_bp")
    dry_kg = sludge_kg * solids_share
    return "mostly_water" if solids_share < Decimal("0.2") else "well_dewatered", {
        "disposal_cost_cents": ceil(sludge_kg * disposal_cents),
        "dry_solids_kg": v.quantize(dry_kg),
        "water_trucked_kg": v.quantize(sludge_kg - dry_kg),
    }


@C("packaging_kg fee_per_kg:m garments:i")
def packaging_epr_fee(values: Values) -> CalcResult:
    """Extended producer responsibility fee for packaging placed.

    Packaging fees are charged by weight placed on the market;
    fee per garment is the compliance cost the packaging choice
    adds before the garment leaves the factory.
    """
    packaging_kg = values.positive("packaging_kg")
    fee_cents = values.positive_int("fee_per_kg")
    garment_count = values.positive_int("garments")
    total_fee = packaging_kg * fee_cents
    return "packaging_heavy" if packaging_kg * 1000 / garment_count > 100 else "packaging_light", {
        "total_fee_cents": ceil(total_fee),
        "fee_cents_per_garment": v.quantize(total_fee / garment_count),
        "packaging_grams_per_garment": v.quantize(packaging_kg * 1000 / garment_count),
    }


CIRCULAR_MODEL_CALCS: tuple[Calc, ...] = C.calcs
