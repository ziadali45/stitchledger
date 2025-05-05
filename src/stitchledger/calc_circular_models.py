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


@C("repair_price:m repair_cost:m garments:i")
def repair_service_margin(values: Values) -> CalcResult:
    """Margin on a repair service against its bench cost.

    Repair keeps garments in use and is sold as a service; margin
    per repair at the stated volume states whether the bench pays
    for itself or is a marketing cost with a till attached.
    """
    repair_price = values.positive_int("repair_price")
    repair_cost = values.positive_int("repair_cost")
    garment_count = values.positive_int("garments")
    margin_each = repair_price - repair_cost
    return "repair_loss" if margin_each < 0 else "repair_pays", {
        "margin_cents_per_repair": margin_each,
        "margin_pct": v.quantize(Decimal(margin_each) * 100 / repair_price),
        "total_margin_cents": margin_each * garment_count,
    }


@C("resale_price:m takeback_credit:m refurb_cost:m")
def resale_takeback_value(values: Values) -> CalcResult:
    """Net value of a taken-back garment resold after refurbishment.

    Take-back pays a credit, refurbishes and resells; net value
    states whether circularity is a revenue line or a disposal
    cost dressed as one.
    """
    resale_cents = values.positive_int("resale_price")
    credit_cents = values.integer("takeback_credit")
    refurb_cents = values.integer("refurb_cost")
    net_value = resale_cents - credit_cents - refurb_cents
    return "takeback_loss" if net_value < 0 else "takeback_pays", {
        "net_value_cents": net_value,
        "recovery_pct_of_resale": v.quantize(Decimal(net_value) * 100 / resale_cents),
        "costs_cents": credit_cents + refurb_cents,
    }


@C("rental_days:i available_days:i rental_fee:m")
def rental_utilisation(values: Values) -> CalcResult:
    """Rental garment utilisation and revenue per available day.

    A rental garment earns only on days it is out; utilisation and
    revenue per available day state whether the pool size or the
    fee is the lever that makes rental pay.
    """
    rental_days = values.positive_int("rental_days")
    available_days = values.positive_int("available_days")
    fee_cents = values.positive_int("rental_fee")
    if rental_days > available_days:
        raise out_of_range("rental_days cannot exceed available_days", field="rental_days")
    utilisation = Decimal(rental_days) / available_days
    return "pool_idle" if utilisation < Decimal("0.4") else "pool_working", {
        "utilisation_pct": v.quantize(utilisation * 100),
        "revenue_cents": rental_days * fee_cents,
        "revenue_per_available_day_cents": v.quantize(
            Decimal(rental_days * fee_cents) / available_days
        ),
    }


@C("chemical_kg hazard_score inventory_kg")
def chemical_hazard_index(values: Values) -> CalcResult:
    """Hazard-weighted chemical inventory exposure index.

    Chemical risk is mass times hazard, not mass alone; the index
    over total inventory ranks which store room the audit should
    open first and what substitution would remove.
    """
    chemical_kg = values.positive("chemical_kg")
    hazard_score = values.positive("hazard_score")
    inventory_kg = values.positive("inventory_kg")
    if chemical_kg > inventory_kg:
        raise out_of_range("chemical_kg cannot exceed inventory_kg", field="chemical_kg")
    hazard_index = chemical_kg * hazard_score / inventory_kg
    return "hazard_concentrated" if hazard_index > 5 else "hazard_dilute", {
        "hazard_index": v.quantize(hazard_index, "0.0001"),
        "chemical_share_pct": v.quantize(chemical_kg * 100 / inventory_kg),
        "hazard_weighted_kg": v.quantize(chemical_kg * hazard_score),
    }


@C("freight_kg distance_km emission_g_per_tonne_km")
def scope3_freight_cost(values: Values) -> CalcResult:
    """Scope-3 freight emissions from mass, distance and factor.

    Freight emissions are tonne-kilometres times the mode factor;
    kilograms of CO2e per shipment is the figure the carbon account
    and the mode-shift decision both consume.
    """
    freight_kg = values.positive("freight_kg")
    distance_km = values.positive("distance_km")
    emission_factor = values.positive("emission_g_per_tonne_km")
    tonne_km = freight_kg / 1000 * distance_km
    emissions_kg = tonne_km * emission_factor / 1000
    return "freight_carbon_heavy" if emissions_kg > 1000 else "freight_carbon_light", {
        "tonne_km": v.quantize(tonne_km),
        "emissions_kg_co2e": v.quantize(emissions_kg),
        "emissions_g_per_kg_freight": v.quantize(emissions_kg * 1000 / freight_kg),
    }


@C("waste_kg landfill_fee_per_kg:m diversion_bp:bp")
def textile_landfill_cost(values: Values) -> CalcResult:
    """Landfill cost for textile waste net of the diverted share.

    Cutting waste diverted to recycling avoids the landfill fee;
    net cost at the stated diversion rate prices the waste contract
    against the sorting labour that raises diversion.
    """
    waste_kg = values.positive("waste_kg")
    fee_cents = values.positive_int("landfill_fee_per_kg")
    diversion_share = values.bp_frac("diversion_bp")
    landfilled = waste_kg * (1 - diversion_share)
    return "landfill_heavy" if diversion_share < Decimal("0.5") else "diversion_strong", {
        "landfilled_kg": v.quantize(landfilled),
        "landfill_cost_cents": ceil(landfilled * fee_cents),
        "fee_avoided_cents": ceil(waste_kg * diversion_share * fee_cents),
    }


CIRCULAR_MODEL_CALCS: tuple[Calc, ...] = C.calcs
