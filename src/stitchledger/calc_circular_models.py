"""Circular-economy arithmetic: water, fibre, waste and take-back.

Buyer sustainability questionnaires ask for numbers the factory
must compute, not assert: water per garment, microfibre shed,
recycled content mass balance, packaging fees and what repair or
resale recovers from a returned garment.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.engine import Calc, CalcResult, Values, grouped
from stitchledger.errors import out_of_range

C = grouped("planning")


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


C.models(
    "water-footprint-garment|water_litres garments:i reuse_bp:bp=0|"
    "water_litres:positive:water_litres,garment_count:positive_int:garments,"
    "reuse_share:bp_frac:reuse_bp|fresh_water=water_litres * (1 - reuse_share);"
    "per_garment=fresh_water / garment_count|water_heavy water_lean per_garment > 50|"
    "fresh_water_litres=v.quantize(fresh_water);litres_per_garment=v.quantize(per_garment);"
    "reused_litres=v.quantize(water_litres * reuse_share)|Process water per garment net of the "
    "reused share.~Wet processing dominates a garment's water footprint, reuse through "
    "recycling cuts fresh intake, and litres per garment is the figure buyer scorecards "
    "compare between factories.",
    "microfibre-shedding|fabric_kg shed_mg_per_kg washes:i|fabric_kg:positive:fabric_kg,"
    "shed_rate:positive:shed_mg_per_kg,wash_count:positive_int:washes|shed_mg=fabric_kg * "
    "shed_rate * wash_count|shedding_high shedding_low shed_rate > 100|"
    "shed_mg_total=v.quantize(shed_mg, '1');shed_grams_total=v.quantize(shed_mg / 1000);"
    "shed_mg_per_wash=v.quantize(fabric_kg * shed_rate, '1')|Microfibre mass shed over the "
    "stated wash count.~Synthetic cloth sheds fibre every wash, total shed mass from a "
    "production lot states the filtration duty the effluent plant and the product claim both "
    "have to answer for.",
    "organic-premium-cost|organic_premium_bp:bp fabric_cost:m garments:i|"
    "premium_rate:bp_frac:organic_premium_bp,fabric_cents:positive_int:fabric_cost,"
    "garment_count:positive_int:garments|premium_each=Decimal(fabric_cents) * premium_rate|"
    "premium_unfunded premium_modest premium_rate > Decimal('0.2')|"
    "premium_cents_per_garment=ceil(premium_each);order_premium_cents=ceil(premium_each * "
    "garment_count);fabric_with_premium_cents=fabric_cents + ceil(premium_each)|Organic cotton "
    "premium per garment and across the order.~Certified fibre carries a price premium the "
    "buyer may or may not fund, premium per garment against margin states whether the organic "
    "claim is priced or absorbed.",
    "sludge-disposal-cost|sludge_kg disposal_cost_per_kg:m dry_solids_bp:bp|"
    "sludge_kg:positive:sludge_kg,disposal_cents:positive_int:disposal_cost_per_kg,"
    "solids_share:bp_frac:dry_solids_bp|dry_kg=sludge_kg * solids_share|mostly_water "
    "well_dewatered solids_share < Decimal('0.2')|disposal_cost_cents=ceil(sludge_kg * "
    "disposal_cents);dry_solids_kg=v.quantize(dry_kg);water_trucked_kg=v.quantize(sludge_kg - "
    "dry_kg)|Effluent sludge disposal cost at the stated dry-solids share.~Sludge is mostly "
    "water the factory pays to truck away, dry solids share states how much of the disposal "
    "bill is water and what dewatering would save.",
    "packaging-epr-fee|packaging_kg fee_per_kg:m garments:i|packaging_kg:positive:packaging_kg,"
    "fee_cents:positive_int:fee_per_kg,garment_count:positive_int:garments|"
    "total_fee=packaging_kg * fee_cents|packaging_heavy packaging_light packaging_kg * 1000 / "
    "garment_count > 100|total_fee_cents=ceil(total_fee);"
    "fee_cents_per_garment=v.quantize(total_fee / garment_count);"
    "packaging_grams_per_garment=v.quantize(packaging_kg * 1000 / garment_count)|Extended "
    "producer responsibility fee for packaging placed.~Packaging fees are charged by weight "
    "placed on the market, fee per garment is the compliance cost the packaging choice adds "
    "before the garment leaves the factory.",
    "repair-service-margin|repair_price:m repair_cost:m garments:i|"
    "repair_price:positive_int:repair_price,repair_cost:positive_int:repair_cost,"
    "garment_count:positive_int:garments|margin_each=repair_price - repair_cost|repair_loss "
    "repair_pays margin_each < 0|margin_cents_per_repair=margin_each;"
    "margin_pct=v.quantize(Decimal(margin_each) * 100 / repair_price);"
    "total_margin_cents=margin_each * garment_count|Margin on a repair service against its "
    "bench cost.~Repair keeps garments in use and is sold as a service, margin per repair at "
    "the stated volume states whether the bench pays for itself or is a marketing cost with a "
    "till attached.",
    "resale-takeback-value|resale_price:m takeback_credit:m refurb_cost:m|"
    "resale_cents:positive_int:resale_price,credit_cents:integer:takeback_credit,"
    "refurb_cents:integer:refurb_cost|net_value=resale_cents - credit_cents - refurb_cents|"
    "takeback_loss takeback_pays net_value < 0|net_value_cents=net_value;"
    "recovery_pct_of_resale=v.quantize(Decimal(net_value) * 100 / resale_cents);"
    "costs_cents=credit_cents + refurb_cents|Net value of a taken-back garment resold after "
    "refurbishment.~Take-back pays a credit, refurbishes and resells, net value states whether "
    "circularity is a revenue line or a disposal cost dressed as one.",
    "scope3-freight-cost|freight_kg distance_km emission_g_per_tonne_km|"
    "freight_kg:positive:freight_kg,distance_km:positive:distance_km,"
    "emission_factor:positive:emission_g_per_tonne_km|tonne_km=freight_kg / 1000 * distance_km;"
    "emissions_kg=tonne_km * emission_factor / 1000|freight_carbon_heavy freight_carbon_light "
    "emissions_kg > 1000|tonne_km=v.quantize(tonne_km);"
    "emissions_kg_co2e=v.quantize(emissions_kg);"
    "emissions_g_per_kg_freight=v.quantize(emissions_kg * 1000 / freight_kg)|Scope-3 freight "
    "emissions from mass, distance and factor.~Freight emissions are tonne-kilometres times "
    "the mode factor, kilograms of CO2e per shipment is the figure the carbon account and the "
    "mode-shift decision both consume.",
    "textile-landfill-cost|waste_kg landfill_fee_per_kg:m diversion_bp:bp|"
    "waste_kg:positive:waste_kg,fee_cents:positive_int:landfill_fee_per_kg,"
    "diversion_share:bp_frac:diversion_bp|landfilled=waste_kg * (1 - diversion_share)|"
    "landfill_heavy diversion_strong diversion_share < Decimal('0.5')|"
    "landfilled_kg=v.quantize(landfilled);landfill_cost_cents=ceil(landfilled * fee_cents);"
    "fee_avoided_cents=ceil(waste_kg * diversion_share * fee_cents)|Landfill cost for textile "
    "waste net of the diverted share.~Cutting waste diverted to recycling avoids the landfill "
    "fee, net cost at the stated diversion rate prices the waste contract against the sorting "
    "labour that raises diversion.",
)

CIRCULAR_MODEL_CALCS: tuple[Calc, ...] = C.calcs
