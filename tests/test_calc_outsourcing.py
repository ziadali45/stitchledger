"""Exact outcomes for outsourcing calculators."""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

OUTSOURCING_CASES = (
    calc_table(
        "make-or-buy-volume",
        (
            "fixed_setup_cents",
            "inhouse_variable_cents_per_piece",
            "vendor_rate_cents_per_piece",
            "transport_cents_per_piece",
            "reject_bp",
            "handling_cents_per_reject",
            "planned_pieces",
        ),
        [
            (
                ("100000", "70", "80", "5", "1000", "20", "10000"),
                {
                    "vendor_cents_per_accepted": "87.78",
                    "margin_cents_per_piece": "17.78",
                    "breakeven_pieces": 5625,
                    "inhouse_total_cents": 800000,
                    "vendor_total_cents": "877778",
                    "saving_cents": "77778",
                    "verdict": "inhouse_cheaper",
                },
            ),
            (
                ("10000", "90", "80", None, None, None, "1000"),
                {
                    "vendor_cents_per_accepted": "80.00",
                    "margin_cents_per_piece": "-10.00",
                    "breakeven_pieces": None,
                    "inhouse_total_cents": 100000,
                    "vendor_total_cents": "80000",
                    "verdict": "vendor_cheaper",
                },
            ),
            (
                ("0", "80", "80", None, None, None, "100"),
                {"breakeven_pieces": None, "saving_cents": "0", "verdict": "equal_cost"},
            ),
        ],
    )
    + calc_table(
        "capacity-reservation-cost",
        (
            "reserved_pieces_per_day",
            "days",
            "reservation_fee_cents_per_piece",
            "utilisation_bp",
            "spot_premium_cents_per_piece",
        ),
        [
            (
                ("1000", "20", "10", "7500", "20"),
                {
                    "reserved_pieces": 20000,
                    "used_pieces": "15000",
                    "idle_pieces": "5000",
                    "reservation_cost_cents": 200000,
                    "spot_premium_cost_cents": "300000",
                    "saving_cents": "100000",
                    "effective_fee_cents_per_used_piece": "13.33",
                    "breakeven_utilisation_pct": "50.00",
                    "verdict": "reservation_pays",
                },
            ),
            (
                ("1000", "20", "10", "2500", "20"),
                {"used_pieces": "5000", "saving_cents": "-100000", "verdict": "spot_cheaper"},
            ),
            (
                ("1000", "20", "10", "5000", "20"),
                {
                    "saving_cents": "0",
                    "effective_fee_cents_per_used_piece": "20.00",
                    "verdict": "break_even",
                },
            ),
        ],
    )
    + calc_table(
        "expedite-premium",
        (
            "pieces",
            "base_rate_cents_per_piece",
            "premium_bp",
            "days_saved",
            "late_penalty_cents_per_day",
            "avoided_chargeback_cents",
        ),
        [
            (
                ("5000", "80", "2500", "5", "30000", None),
                {
                    "base_cost_cents": 400000,
                    "premium_cents": "100000",
                    "penalty_avoided_cents": 150000,
                    "net_benefit_cents": "50000",
                    "premium_cents_per_day_saved": "20000",
                    "verdict": "expedite",
                },
            ),
            (
                ("5000", "80", "5000", "5", "30000", None),
                {
                    "premium_cents": "200000",
                    "net_benefit_cents": "-50000",
                    "verdict": "not_worth_it",
                },
            ),
            (
                ("5000", "80", "2500", "5", "10000", "60000"),
                {"benefit_cents": "110000", "net_benefit_cents": "10000", "verdict": "expedite"},
            ),
        ],
    )
    + calc_table(
        "reject-chargeback",
        (
            "rejected_pieces",
            "garment_value_cents_per_piece",
            "vendor_rate_cents_per_piece",
            "chargeback_bp",
            "cap_cents",
        ),
        [
            (
                ("50", "600", "80", "5000", "10000"),
                {
                    "gross_value_loss_cents": 30000,
                    "chargeback_cents_per_piece": "300.00",
                    "uncapped_chargeback_cents": "15000",
                    "recoverable_cents": "10000",
                    "cap_applied": True,
                    "net_value_loss_cents": "20000",
                    "unpaid_vendor_rate_cents": 4000,
                    "verdict": "capped",
                },
            ),
            (
                ("50", "600", "80", "5000", None),
                {
                    "recoverable_cents": "15000",
                    "cap_applied": False,
                    "net_value_loss_cents": "15000",
                    "verdict": "recoverable",
                },
            ),
            (
                ("50", "600", "80", "0", None),
                {
                    "recoverable_cents": "0",
                    "net_value_loss_cents": "30000",
                    "verdict": "no_chargeback",
                },
            ),
        ],
    )
    + calc_table(
        "retention-financing-cost",
        ("payable_cents", "retention_bp", "retention_days", "annual_rate_bp"),
        [
            (
                ("1000000", "1000", "60", "1200"),
                {
                    "retained_cents": "100000",
                    "released_now_cents": "900000",
                    "financing_cost_cents": "1973",
                    "effective_cost_pct_of_payable": "0.20",
                    "verdict": "retention_cheap",
                },
            ),
            (
                ("1000000", "5000", "180", "2000"),
                {
                    "retained_cents": "500000",
                    "financing_cost_cents": "49315",
                    "effective_cost_pct_of_payable": "4.93",
                    "verdict": "retention_costly",
                },
            ),
            (
                ("1000000", "0", "60", "1200"),
                {"retained_cents": "0", "financing_cost_cents": "0", "verdict": "no_retention"},
            ),
        ],
    )
    + calc_table(
        "dual-sourcing-split",
        (
            "total_pieces",
            "primary_capacity",
            "secondary_capacity",
            "primary_rate_cents",
            "secondary_rate_cents",
            "min_secondary_bp",
        ),
        [
            (
                ("10000", "8000", "5000", "80", "95", "2000"),
                {
                    "primary_pieces": 8000,
                    "secondary_pieces": 2000,
                    "secondary_share_pct": "20.00",
                    "total_cost_cents": 830000,
                    "blended_cents_per_piece": "83.00",
                    "qualification_premium_cents": 30000,
                    "verdict": "dual_sourced",
                },
            ),
            (
                ("10000", "20000", "5000", "80", "95", "3000"),
                {
                    "primary_pieces": 7000,
                    "secondary_pieces": 3000,
                    "blended_cents_per_piece": "84.50",
                    "qualification_premium_cents": 45000,
                    "verdict": "dual_sourced",
                },
            ),
            (
                ("10000", "6000", "5000", "80", "95", None),
                {
                    "primary_pieces": 6000,
                    "secondary_pieces": 4000,
                    "secondary_share_pct": "40.00",
                    "blended_cents_per_piece": "86.00",
                    "verdict": "dual_sourced",
                },
            ),
            (
                ("5000", "8000", "5000", "80", "95", None),
                {
                    "secondary_pieces": 0,
                    "qualification_premium_cents": 0,
                    "verdict": "single_sourced",
                },
            ),
        ],
    )
)


@calc_cases(OUTSOURCING_CASES, "finance")
def test_outsourcing_calculator_exact_outcomes() -> None:
    pass


OUTSOURCING_REFUSALS = [
    (
        "make-or-buy-volume",
        {
            "fixed_setup_cents": "100000",
            "inhouse_variable_cents_per_piece": "70",
            "vendor_rate_cents_per_piece": "80",
            "reject_bp": "10000",
            "planned_pieces": "1000",
        },
        "bad_reject_rate",
    ),
    (
        "capacity-reservation-cost",
        {
            "reserved_pieces_per_day": "1000",
            "days": "20",
            "reservation_fee_cents_per_piece": "10",
            "utilisation_bp": "7500",
            "spot_premium_cents_per_piece": "0",
        },
    ),
    (
        "expedite-premium",
        {
            "pieces": "5000",
            "base_rate_cents_per_piece": "80",
            "premium_bp": "2500",
            "days_saved": "0",
            "late_penalty_cents_per_day": "30000",
        },
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "6000",
            "secondary_capacity": "3000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
        },
        "insufficient_capacity",
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "20000",
            "secondary_capacity": "1000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "95",
            "min_secondary_bp": "2000",
        },
        "min_share_unavailable",
    ),
    (
        "dual-sourcing-split",
        {
            "total_pieces": "10000",
            "primary_capacity": "8000",
            "secondary_capacity": "5000",
            "primary_rate_cents": "80",
            "secondary_rate_cents": "70",
        },
        "bad_rates",
    ),
]


@calc_refusals(OUTSOURCING_REFUSALS)
def test_outsourcing_calculator_refusals() -> None:
    pass
