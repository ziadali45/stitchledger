"""Commercial command rows: penalty, samples, incentives, margin, quality cost."""

from __future__ import annotations

from stitchledger.cli import Arg, Command, req
from stitchledger.commands_common import AS_OF, KEY, approve, finance, quality, query, write
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_amendments import amendment_impact, apply_amendment, approve_amendment
from stitchledger.domain_certification import certification_board, renew_certification
from stitchledger.domain_incentives import (
    approve_payout,
    calculate_payouts,
    pay_payout,
    payout_summary,
    scheme_simulation,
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
from stitchledger.domain_subcontract import (
    close_subcontract,
    receive_subcontract,
    subcontract_board,
)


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


def amendment_commands() -> list[Command]:
    return [
        row(
            approve, "order-amendment approve", approve_amendment, (KEY,), table="order_amendments"
        ),
        row(
            write, "order-amendment apply", apply_amendment, (KEY, AS_OF), table="order_amendments"
        ),
        row(
            query,
            "purchase-order amendments",
            amendment_impact,
            (KEY,),
            table="purchase_orders",
            unless="no_open_amendments",
            mutation=False,
        ),
    ]


def subcontract_commands() -> list[Command]:
    return [
        row(
            write,
            "subcontract-order receive",
            receive_subcontract,
            (
                KEY,
                Arg("received", kind="int", required=True),
                Arg("rejected", kind="int", default="0"),
            ),
            table="subcontract_orders",
        ),
        row(
            write, "subcontract-order close", close_subcontract, (KEY,), table="subcontract_orders"
        ),
        row(
            query,
            "subcontract board",
            subcontract_board,
            (AS_OF,),
            unless="on_track",
            mutation=False,
        ),
    ]


def certification_commands() -> list[Command]:
    return [
        row(
            quality,
            "operator-certification renew",
            renew_certification,
            (KEY, req("issued_date"), req("expiry_date")),
            table="operator_certifications",
            mutation=True,
        ),
        row(
            quality,
            "certification board",
            certification_board,
            (AS_OF,),
            unless="covered",
            mutation=False,
        ),
    ]


def commercial_commands() -> list[Command]:
    return (
        penalty_commands()
        + sample_commands()
        + incentive_commands()
        + margin_commands()
        + quality_econ_commands()
        + amendment_commands()
        + subcontract_commands()
        + certification_commands()
    )
