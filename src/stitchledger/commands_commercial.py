"""Commercial command rows: penalty, samples, incentives, margin, quality cost."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, req
from stitchledger.commands_common import KEY, approve, finance, quality, query, write
from stitchledger.commands_common import domain_row as row
from stitchledger.domain_amendments import amendment_impact, apply_amendment, approve_amendment
from stitchledger.domain_buyer_econ import buyer_payment_profile, buyer_risk_board, credit_headroom
from stitchledger.domain_certification import certification_board, renew_certification
from stitchledger.domain_incentives import (
    approve_payout,
    calculate_payouts,
    pay_payout,
    payout_summary,
    scheme_simulation,
)
from stitchledger.domain_margin import buyer_profitability, margin_bridge, order_margin
from stitchledger.domain_outsourcing import (
    process_yield_board,
    subcontract_exposure_board,
    vendor_scorecard_board,
)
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
        row(finance, "penalty accrue", accrue_penalties, mutation=True),
        row(finance, "penalty exposure", penalty_exposure, unless="clear"),
        row(approve, "penalty-accrual waive", waive_accrual),
        row(finance, "debit-note settle", settle_debit_note, mutation=True),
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
            mutation=True,
        ),
        row(write, "sample resubmit", resubmit_sample),
        row(quality, "fit-comment verify", verify_comment, mutation=True),
        row(query, "sample gate", approval_gate, table="styles", unless="approved"),
        row(query, "sample ageing", sample_ageing, unless="clear"),
    ]


def incentive_commands() -> list[Command]:
    return [
        row(
            finance,
            "incentive calculate",
            calculate_payouts,
            table="incentive_schemes",
            mutation=True,
        ),
        row(finance, "incentive summary", payout_summary, unless="summarised"),
        row(finance, "incentive simulate", scheme_simulation, table="incentive_schemes"),
        row(approve, "incentive-payout approve", approve_payout),
        row(finance, "incentive-payout pay", pay_payout, mutation=True),
    ]


def margin_commands() -> list[Command]:
    return [
        row(finance, "purchase-order margin", order_margin, unless="healthy"),
        row(finance, "buyer profitability", buyer_profitability, unless="healthy"),
        row(finance, "finance buyer-risk-board", buyer_risk_board, unless="calm"),
        row(
            finance,
            "buyer payment-profile",
            buyer_payment_profile,
            negative=("severe_overdue", "overdue_present"),
        ),
        row(
            finance,
            "buyer credit-headroom",
            credit_headroom,
            negative=("over_limit", "proposed_exceeds"),
        ),
        row(finance, "purchase-order margin-bridge", margin_bridge, unless="already_at_target"),
    ]


def quality_econ_commands() -> list[Command]:
    return [
        row(quality, "quality cost", cost_of_quality, unless="within_budget"),
        row(quality, "quality defect-cost", defect_cost, unless="costed"),
        row(quality, "purchase-order audit-readiness", audit_readiness, unless="ready"),
    ]


def amendment_commands() -> list[Command]:
    return [
        row(approve, "order-amendment approve", approve_amendment),
        row(write, "order-amendment apply", apply_amendment),
        row(
            query,
            "purchase-order amendments",
            amendment_impact,
            unless="no_open_amendments",
            mutation=False,
        ),
    ]


def subcontract_commands() -> list[Command]:
    return [
        row(write, "subcontract-order receive", receive_subcontract),
        row(write, "subcontract-order close", close_subcontract),
        row(query, "subcontract board", subcontract_board, unless="on_track", mutation=False),
        row(
            finance,
            "subcontract vendor-scorecard",
            vendor_scorecard_board,
            negative=("probation_present",),
            mutation=False,
        ),
        row(
            finance,
            "subcontract exposure",
            subcontract_exposure_board,
            negative=("overdue_exposure", "concentrated_exposure"),
            mutation=False,
        ),
        row(
            finance,
            "subcontract process-yield",
            process_yield_board,
            negative=("high_reject_present",),
            mutation=False,
        ),
    ]


def certification_commands() -> list[Command]:
    return [
        row(quality, "operator-certification renew", renew_certification, mutation=True),
        row(quality, "certification board", certification_board, unless="covered", mutation=False),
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
