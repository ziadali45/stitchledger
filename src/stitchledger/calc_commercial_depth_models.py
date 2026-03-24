"""Commercial-depth arithmetic: LC, freight, margin, terms and FX.

Export margin is decided as much in the bank and freight documents
as on the sewing line: confirmation and usance charges, discrepancy
delays, surcharge stacking, milestone cash gaps and unhedged
currency shares each state their inputs so the quoted price can
defend them line by line. All arithmetic is exact Decimal; money
answers in whole cents, rates in basis points or exact percent.
"""

from __future__ import annotations

from stitchledger.engine import model_rows

LC_FREIGHT_MODEL_CALCS = model_rows("finance",
    "lc-confirmation-fee|lc_amount:m confirm_bp:bp validity_days:i minimum_fee:m=0|"
    "lc_cents:positive_int:lc_amount,confirm_rate:bp_frac:confirm_bp,"
    "validity_days:positive_int:validity_days,minimum_cents:integer:minimum_fee|"
    "quarters=(validity_days + 89) // 90;"
    "quarterly=Decimal(lc_cents) * confirm_rate;"
    "fee=max(quarterly * quarters, Decimal(minimum_cents))|"
    "confirmation_dear confirmation_standard confirm_rate > Decimal('0.01')|"
    "quarters_charged=quarters;quarterly_fee_cents=ceil(quarterly);"
    "confirmation_fee_cents=ceil(fee);"
    "effective_bp=v.quantize(fee * 10000 / lc_cents, '1')|"
    "Confirmation fee for a letter of credit by validity quarter.~"
    "Confirming banks charge per quarter or part quarter, so a 91-day "
    "validity costs two quarters; the minimum fee binds on small credits.",
    "lc-amendment-cost|amendments:i fee_each:m lc_amount:m increase_bp:bp=0|"
    "amendment_count:integer:amendments,fee_cents:integer:fee_each,"
    "lc_cents:positive_int:lc_amount,increase_rate:bp_frac:increase_bp|"
    "flat=Decimal(amendment_count * fee_cents);"
    "increase_charge=Decimal(lc_cents) * increase_rate;"
    "total=flat + increase_charge|amendments_material amendments_routine "
    "total > lc_cents / 100|flat_fees_cents=ceil(flat);"
    "increase_charge_cents=ceil(increase_charge);total_amendment_cents=ceil(total);"
    "cost_bp=v.quantize(total * 10000 / lc_cents, '1')|"
    "Amendment fees plus the charge on any LC amount increase.~"
    "Each amendment is a flat bank fee, and an amount increase is "
    "charged like new issuance on the increased share.",
    "lc-usance-discount|face_value:m usance_days:i discount_bp:bp acceptance_fee:m=0|"
    "face_cents:positive_int:face_value,usance_days:positive_int:usance_days,"
    "discount_rate:bp_frac:discount_bp,acceptance_cents:integer:acceptance_fee|"
    "discount=Decimal(face_cents) * discount_rate * usance_days / 360;"
    "net=Decimal(face_cents) - discount - acceptance_cents|"
    "usance_dear usance_standard discount_rate > Decimal('0.08')|"
    "discount_cents=ceil(discount);acceptance_fee_cents=acceptance_cents;"
    "net_proceeds_cents=floor(net);"
    "effective_annual_pct=v.quantize(discount * 36000 / (face_cents * usance_days))|"
    "Discounting a usance LC acceptance over a 360-day bank year.~"
    "Usance drafts discount on the bank year, not the calendar year; "
    "the acceptance fee comes off proceeds before the exporter is paid.",
    "lc-discrepancy-waiver-cost|invoice_value:m waiver_fee:m delay_days:i capital_bp:bp|"
    "invoice_cents:positive_int:invoice_value,waiver_cents:integer:waiver_fee,"
    "delay_days:positive_int:delay_days,capital_rate:bp_frac:capital_bp|"
    "delay_cost=Decimal(invoice_cents) * capital_rate * delay_days / 365;"
    "total=delay_cost + waiver_cents|waiver_material waiver_routine delay_days > 14|"
    "waiver_fee_cents=waiver_cents;delay_cost_cents=ceil(delay_cost);"
    "total_discrepancy_cents=ceil(total);"
    "cost_pct=pct(total, Decimal(invoice_cents))|"
    "Waiver fee plus capital cost of discrepant-document delay.~"
    "A discrepancy costs the bank waiver fee and the days the "
    "proceeds sit unpaid while the buyer decides to waive.",
    "lc-partial-shipment-cover|lc_amount:m shipped_value:m tolerance_bp:bp=500|"
    "lc_cents:positive_int:lc_amount,shipped_cents:integer:shipped_value,"
    "tolerance_rate:bp_frac:tolerance_bp|"
    "ceiling=Decimal(lc_cents) * (1 + tolerance_rate);"
    "headroom=ceiling - shipped_cents|cover_exceeded cover_within headroom < 0|"
    "drawing_ceiling_cents=floor(ceiling);headroom_cents=floor(headroom);"
    "utilisation_pct=pct(Decimal(shipped_cents), Decimal(lc_cents));"
    "remaining_lc_cents=max(lc_cents - shipped_cents, 0)|"
    "Shipped value against the LC amount plus its tolerance.~"
    "Partial shipments draw against one ceiling: the credit amount "
    "plus tolerance, and headroom states what may still ship.",
    "freight-consolidation-saving|shipments:i rate_each:m consolidated_rate:m handling:m|"
    "shipment_count:positive_int:shipments,rate_cents:positive_int:rate_each,"
    "consolidated_cents:positive_int:consolidated_rate,handling_cents:integer:handling|"
    "separate=Decimal(shipment_count * rate_cents);"
    "consolidated=Decimal(consolidated_cents + handling_cents);"
    "saving=separate - consolidated|consolidate ship_separate saving > 0|"
    "separate_freight_cents=ceil(separate);consolidated_cents=ceil(consolidated);"
    "saving_cents=floor(saving);saving_pct=pct(saving, separate)|"
    "Consolidating split shipments into one booking net of handling.~"
    "Separate bookings each pay the lane rate; consolidation pays "
    "one rate plus warehouse handling, and the saving must clear both.",
    "freight-insurance-premium|cargo_value:m premium_bp:bp deductible_bp:bp claim_prob_bp:bp|"
    "cargo_cents:positive_int:cargo_value,premium_rate:bp_frac:premium_bp,"
    "deductible_rate:bp_frac:deductible_bp,claim_rate:bp_frac:claim_prob_bp|"
    "premium=Decimal(cargo_cents) * premium_rate;"
    "deductible=Decimal(cargo_cents) * deductible_rate;"
    "expected_uncovered=deductible * claim_rate|"
    "cover_dear cover_standard premium_rate > Decimal('0.005')|"
    "premium_cents=ceil(premium);deductible_cents=ceil(deductible);"
    "expected_uncovered_cents=ceil(expected_uncovered);"
    "total_cover_cost_cents=ceil(premium + expected_uncovered)|"
    "Marine premium plus expected deductible exposure.~"
    "The premium is only part of cover cost: the deductible times "
    "claim probability is the loss the factory still expects to keep.",
    "freight-currency-adjustment|base_freight:m caf_bp:bp baf_bp:bp=0|"
    "base_cents:positive_int:base_freight,caf_rate:bp_frac:caf_bp,baf_rate:bp_frac:baf_bp|"
    "surcharge=Decimal(base_cents) * (caf_rate + baf_rate);"
    "adjusted=Decimal(base_cents) + surcharge|"
    "surcharges_heavy surcharges_light caf_rate + baf_rate > Decimal('0.15')|"
    "base_freight_cents=base_cents;surcharge_cents=ceil(surcharge);"
    "adjusted_freight_cents=ceil(adjusted);"
    "surcharge_pct=pct(surcharge, Decimal(base_cents))|"
    "Currency and bunker adjustment factors stacked on base freight.~"
    "CAF and BAF apply to the base rate together, so quoting base "
    "freight alone understates the invoice by their combined share.",
    "freight-rate-escalation|rate:m escalation_bp:bp months:i cap_bp:bp=0|"
    "rate_cents:positive_int:rate,escalation_rate:bp_frac:escalation_bp,"
    "month_count:positive_int:months,cap_rate:bp_frac:cap_bp|"
    "compounded=Decimal(rate_cents) * (1 + escalation_rate) ** month_count;"
    "capped=Decimal(rate_cents) * (1 + cap_rate);"
    "escalated=min(compounded, capped) if cap_rate else compounded|"
    "escalation_capped escalation_open cap_rate > 0 and compounded > capped|"
    "escalated_rate_cents=ceil(escalated);increase_cents=ceil(escalated - rate_cents);"
    "increase_pct=pct(escalated - rate_cents, Decimal(rate_cents))|"
    "Monthly freight escalation compounded to a contract cap.~"
    "Lane rates escalate monthly and compound; a negotiated cap "
    "states the most the factory can be charged over the term.",
)
