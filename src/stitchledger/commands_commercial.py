"""Commercial command rows: penalty, samples, incentives, margin, quality cost."""

from __future__ import annotations

from stitchledger.command_types import Arg, Command, req
from stitchledger.commands_common import KEY, command_table, finance_read_rows
from stitchledger.domain_amendments import amendment_impact, apply_amendment, approve_amendment
from stitchledger.domain_buyer_econ import buyer_risk_board, credit_headroom
from stitchledger.domain_buyer_lifetime import buyer_profitability
from stitchledger.domain_certification import certification_board, renew_certification
from stitchledger.domain_incentives import (
    approve_payout,
    calculate_payouts,
    pay_payout,
    payout_summary,
    scheme_simulation,
)
from stitchledger.domain_margin import margin_bridge, order_margin
from stitchledger.domain_outsourcing import (
    process_yield_board,
    subcontract_exposure_board,
    vendor_scorecard_board,
)
from stitchledger.domain_payment_behaviour import buyer_payment_profile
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
    return command_table(
        ("finance", "penalty accrue", accrue_penalties),
        ("finance_read", "penalty exposure", penalty_exposure, {"unless": "clear"}),
        ("approve", "penalty-accrual waive", waive_accrual),
        ("finance", "debit-note settle", settle_debit_note),
    )


def sample_commands() -> list[Command]:
    return command_table(
        (
            "quality",
            "sample decide",
            decide_sample,
            {
                "args": (
                    KEY,
                    Arg("decision", required=True, choices=("approved", "rejected", "revise")),
                    req("decided_by"),
                    req("decision_date"),
                )
            },
        ),
        ("write", "sample resubmit", resubmit_sample),
        ("quality", "fit-comment verify", verify_comment),
        ("query", "sample gate", approval_gate, {"table": "styles", "unless": "approved"}),
        ("query", "sample ageing", sample_ageing, {"unless": "clear"}),
    )


def incentive_commands() -> list[Command]:
    return command_table(
        ("finance", "incentive calculate", calculate_payouts, {"table": "incentive_schemes"}),
        ("finance_read", "incentive summary", payout_summary, {"unless": "summarised"}),
        ("finance_read", "incentive simulate", scheme_simulation, {"table": "incentive_schemes"}),
        ("approve", "incentive-payout approve", approve_payout),
        ("finance", "incentive-payout pay", pay_payout),
    )


def margin_commands() -> list[Command]:
    return finance_read_rows(
        ("purchase-order margin", order_margin, {"unless": "healthy"}),
        ("buyer profitability", buyer_profitability, {"unless": "healthy"}),
        ("finance buyer-risk-board", buyer_risk_board, {"unless": "calm"}),
        (
            "buyer payment-profile",
            buyer_payment_profile,
            (
                "severe_overdue",
                "overdue_present",
                "payment_poor",
                "payment_critical",
                "payment_no_history",
            ),
        ),
        ("buyer credit-headroom", credit_headroom, ("over_limit", "proposed_exceeds")),
        ("purchase-order margin-bridge", margin_bridge, {"unless": "already_at_target"}),
    )


def quality_econ_commands() -> list[Command]:
    return command_table(
        ("quality_read", "quality cost", cost_of_quality, {"unless": "within_budget"}),
        ("quality_read", "quality defect-cost", defect_cost, {"unless": "costed"}),
        ("quality_read", "purchase-order audit-readiness", audit_readiness, {"unless": "ready"}),
    )


def amendment_commands() -> list[Command]:
    return command_table(
        ("approve", "order-amendment approve", approve_amendment),
        ("write", "order-amendment apply", apply_amendment),
        ("query", "purchase-order amendments", amendment_impact, {"unless": "no_open_amendments"}),
    )


def subcontract_commands() -> list[Command]:
    return command_table(
        ("write", "subcontract-order receive", receive_subcontract),
        ("write", "subcontract-order close", close_subcontract),
        ("query", "subcontract board", subcontract_board, {"unless": "on_track"}),
        (
            "finance_read",
            "subcontract vendor-scorecard",
            vendor_scorecard_board,
            ("probation_present",),
        ),
        (
            "finance_read",
            "subcontract exposure",
            subcontract_exposure_board,
            ("overdue_exposure", "concentrated_exposure"),
        ),
        (
            "finance_read",
            "subcontract process-yield",
            process_yield_board,
            ("high_reject_present",),
        ),
    )


def certification_commands() -> list[Command]:
    return command_table(
        ("quality", "operator-certification renew", renew_certification),
        ("quality_read", "certification board", certification_board, {"unless": "covered"}),
    )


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
