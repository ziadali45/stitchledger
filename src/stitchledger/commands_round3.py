"""Declared domain-command rows for scheduling and later round-3 areas."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, req
from stitchledger.commands_common import (
    AS_OF,
    KEY,
    approve,
    finance,
    production,
    quality,
    query,
    write,
)
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_attendance import attendance_impact, skill_matrix, training_plan
from stitchledger.domain_incentives import (
    approve_payout,
    calculate_payouts,
    pay_payout,
    payout_summary,
    scheme_simulation,
)
from stitchledger.domain_labels import (
    label_payload,
    label_plan,
    print_batch,
    serial_audit,
    validate_upc_command,
    void_batch,
)
from stitchledger.domain_margin import buyer_profitability, margin_bridge, order_margin
from stitchledger.domain_penalty import (
    accrue_penalties,
    penalty_exposure,
    settle_debit_note,
    waive_accrual,
)
from stitchledger.domain_quality_econ import audit_readiness, cost_of_quality, defect_cost
from stitchledger.domain_samples import (
    approval_gate,
    decide_sample,
    resubmit_sample,
    sample_ageing,
    verify_comment,
)
from stitchledger.domain_scheduling import (
    advance_booking,
    consolidation_plan,
    quote_comparison,
    reschedule_booking,
    schedule_board,
)
from stitchledger.domain_stock_ageing import fabric_ageing, remnant_plan, trim_cover
from stitchledger.domain_washing import (
    complete_wash,
    fail_wash,
    recipe_cost,
    shrinkage_trend,
    wash_board,
)


def scheduling_commands() -> list[Command]:
    return [
        row(
            write,
            "shipment-booking advance",
            advance_booking,
            (KEY, Arg("to_status", required=True, choices=("loaded", "sailed", "arrived"))),
            table="shipment_bookings",
            help="advance a booking; loading checks audit release and packing",
        ),
        row(
            write,
            "shipment-booking reschedule",
            reschedule_booking,
            (KEY, req("etd"), req("eta"), req("cutoff_date")),
            table="shipment_bookings",
            help="move an unloaded booking to new cutoff/ETD/ETA dates",
        ),
        row(query, "schedule board", schedule_board, (AS_OF,), unless="clear"),
        row(
            finance,
            "freight-quote compare",
            quote_comparison,
            (KEY, req("cbm"), AS_OF),
            table="purchase_orders",
            unless="quoted",
            help="price valid freight quotes for an order volume",
        ),
        row(query, "schedule consolidation", consolidation_plan, (AS_OF,), unless="planned"),
    ]


def penalty_commands() -> list[Command]:
    return [
        row(finance, "penalty accrue", accrue_penalties, (AS_OF,), mutation=True),
        row(finance, "penalty exposure", penalty_exposure, (AS_OF,), unless="clear"),
        row(
            approve,
            "penalty-accrual waive",
            waive_accrual,
            (KEY, req("reason")),
            table="penalty_accruals",
        ),
        row(
            finance,
            "debit-note settle",
            settle_debit_note,
            (KEY, req("amount")),
            table="debit_notes",
            mutation=True,
        ),
    ]


def sample_commands() -> list[Command]:
    return [
        row(
            quality,
            "sample decide",
            decide_sample,
            (
                KEY,
                Arg("decision", required=True, choices=("approved", "rejected", "revise")),
                req("decided_by"),
                req("decision_date"),
            ),
            table="samples",
            mutation=True,
        ),
        row(
            write,
            "sample resubmit",
            resubmit_sample,
            (KEY, req("sent_date"), req("due_date")),
            table="samples",
        ),
        row(
            quality,
            "fit-comment verify",
            verify_comment,
            (KEY,),
            table="fit_comments",
            mutation=True,
        ),
        row(query, "sample gate", approval_gate, (KEY, AS_OF), table="styles", unless="approved"),
        row(query, "sample ageing", sample_ageing, (AS_OF,), unless="clear"),
    ]


def label_commands() -> list[Command]:
    return [
        row(production, "label-batch print", print_batch, (KEY,), table="label_batches"),
        row(
            production, "label-batch void", void_batch, (KEY, req("reason")), table="label_batches"
        ),
        row(
            query,
            "label-batch payload",
            label_payload,
            (KEY, Arg("serial", kind="int", required=True)),
            table="label_batches",
        ),
        row(query, "label audit", serial_audit, (req("prefix"),), unless="contiguous"),
        row(
            query,
            "label plan",
            label_plan,
            (KEY, Arg("pieces_per_carton", kind="int", required=True)),
            table="purchase_orders",
            unless="covered",
        ),
        row(query, "barcode validate", validate_upc_command, (req("upc"),), unless="valid"),
    ]


def washing_commands() -> list[Command]:
    return [
        row(
            production,
            "wash-batch complete",
            complete_wash,
            (KEY, Arg("shrinkage_bp", kind="int", required=True), req("completed_date")),
            table="wash_batches",
            unless="pass",
        ),
        row(production, "wash-batch fail", fail_wash, (KEY, req("reason")), table="wash_batches"),
        row(
            query,
            "wash-recipe cost",
            recipe_cost,
            (
                KEY,
                Arg("quantity", kind="int", required=True),
                req("garment_weight_kg"),
                Arg("chemical_cents_per_kg", kind="int", required=True),
                Arg("water_cents_per_1000l", kind="int", required=True),
                Arg("energy_cents_per_kwh", kind="int", required=True),
            ),
            table="wash_recipes",
        ),
        row(query, "wash board", wash_board, (), unless="clear"),
        row(query, "wash shrinkage", shrinkage_trend, (), unless="within"),
    ]


def incentive_commands() -> list[Command]:
    return [
        row(
            finance,
            "incentive calculate",
            calculate_payouts,
            (KEY, req("line"), req("period")),
            table="incentive_schemes",
            mutation=True,
        ),
        row(finance, "incentive summary", payout_summary, (req("period"),), unless="summarised"),
        row(
            finance,
            "incentive simulate",
            scheme_simulation,
            (KEY, req("line"), req("period"), Arg("rate_multiplier_bp", kind="int", required=True)),
            table="incentive_schemes",
        ),
        row(approve, "incentive-payout approve", approve_payout, (KEY,), table="incentive_payouts"),
        row(
            finance,
            "incentive-payout pay",
            pay_payout,
            (KEY,),
            table="incentive_payouts",
            mutation=True,
        ),
    ]


def margin_commands() -> list[Command]:
    return [
        row(
            finance,
            "purchase-order margin",
            order_margin,
            (KEY,),
            table="purchase_orders",
            unless="healthy",
        ),
        row(
            finance,
            "buyer profitability",
            buyer_profitability,
            (KEY,),
            table="buyers",
            unless="healthy",
        ),
        row(
            finance,
            "purchase-order margin-bridge",
            margin_bridge,
            (KEY, Arg("target_margin_bp", kind="int", required=True)),
            table="purchase_orders",
            unless="already_at_target",
        ),
    ]


def quality_econ_commands() -> list[Command]:
    return [
        row(
            quality,
            "quality cost",
            cost_of_quality,
            (
                AS_OF,
                Arg("rework_cents_per_piece", kind="int", required=True),
                Arg("scrap_cents_per_piece", kind="int", required=True),
                Arg("inspection_cents_per_lot", kind="int", required=True),
            ),
            unless="within_budget",
        ),
        row(
            quality,
            "quality defect-cost",
            defect_cost,
            (Arg("cost_cents_per_defect", kind="int", required=True),),
            unless="costed",
        ),
        row(
            quality,
            "purchase-order audit-readiness",
            audit_readiness,
            (KEY,),
            table="purchase_orders",
            unless="ready",
        ),
    ]


def stock_ageing_commands() -> list[Command]:
    return [
        row(query, "fabric ageing", fabric_ageing, (AS_OF,), unless="current"),
        row(query, "trim cover", trim_cover, (), unless="covered"),
        row(query, "remnant plan", remnant_plan, (req("min_metres"),), unless="usable"),
    ]


def people_commands() -> list[Command]:
    return [
        row(
            production,
            "sewing-line attendance",
            attendance_impact,
            (KEY, req("period")),
            table="sewing_lines",
            unless="normal",
            mutation=False,
        ),
        row(query, "people skill-matrix", skill_matrix, (), unless="covered"),
        row(
            production,
            "people training-plan",
            training_plan,
            (Arg("target_efficiency_bp", kind="int", required=True),),
            unless="at_target",
            mutation=False,
        ),
    ]


def round3_commands() -> list[Command]:
    return (
        scheduling_commands()
        + penalty_commands()
        + sample_commands()
        + label_commands()
        + washing_commands()
        + incentive_commands()
        + margin_commands()
        + quality_econ_commands()
        + stock_ageing_commands()
        + people_commands()
    )
