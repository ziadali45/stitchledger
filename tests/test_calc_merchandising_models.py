"""Exact outcomes for merchandising calculators.

Pins derive from the stated bases: planned purchases are sales cost
plus ending less beginning inventory, projections cap at units
received, marked prices round half-up to ticket cents, promotional
required lift equates promoted and base margin, and licence payable
is the greater of earned royalty and guarantee.
"""

from __future__ import annotations

from tests.conftest import calc_cases, calc_refusals, calc_table

MERCHANDISING_CASES = (
    calc_table(
        "open-to-buy",
        (
            "beginning_inventory_cents",
            "ending_inventory_cents",
            "sales_plan_cents",
            "on_order_cents",
        ),
        [
            (
                ("2000000", "2500000", "10000000", "4000000"),
                {
                    "sales_cost_cents": 5000000,
                    "planned_purchases_cents": 5500000,
                    "open_to_buy_cents": 1500000,
                    "committed_pct": "72.73",
                    "verdict": "open",
                },
            ),
            (
                ("2000000", "2500000", "10000000", "6000000"),
                {"open_to_buy_cents": -500000, "committed_pct": "109.09", "verdict": "overbought"},
            ),
        ],
    )
    + calc_table(
        "sell-through-forecast",
        ("received", "sold", "weeks_elapsed", "weeks_total"),
        [
            (
                ("1000", "600", "6", "10"),
                {
                    "sell_through_pct": "60.00",
                    "weekly_rate_units": "100.00",
                    "projected_sold_units": "1000.00",
                    "projected_sell_through_pct": "100.00",
                    "weeks_to_clear": "4.00",
                    "verdict": "on_track",
                },
            ),
            (
                ("1000", "200", "6", "10"),
                {
                    "projected_sold_units": "333.33",
                    "projected_leftover_units": "666.67",
                    "weeks_to_clear": "24.00",
                    "verdict": "markdown_risk",
                },
            ),
        ],
    )
    + calc_table(
        "markdown-margin",
        ("cost_cents", "original_price_cents", "markdown_bp", "units"),
        [
            (
                ("800", "2000", "3000", "500"),
                {
                    "marked_price_cents": 1400,
                    "margin_per_unit_cents": 600,
                    "margin_pct": "42.86",
                    "total_margin_cents": 300000,
                    "verdict": "healthy",
                },
            ),
            (
                ("800", "2000", "7000", "500"),
                {"marked_price_cents": 600, "margin_per_unit_cents": -200, "verdict": "below_cost"},
            ),
        ],
    )
    + calc_table(
        "assortment-width-depth",
        (
            "styles",
            "colourways_per_style",
            "sizes_per_colourway",
            "units_per_sku",
            "unit_cost_cents",
        ),
        [
            (
                ("20", "4", "6", "100", "900"),
                {
                    "skus": 480,
                    "total_units": 48000,
                    "units_per_style": 2400,
                    "inventory_cents": 43200000,
                    "verdict": "balanced",
                },
            ),
            (
                ("20", "4", "6", "25", "900"),
                {"total_units": 12000, "depth_vs_minimum_pct": "50.00", "verdict": "fragmented"},
            ),
        ],
    )
    + calc_table(
        "ratio-pack-allocation",
        ("ratio", "packs", "unit_cost_cents"),
        [
            (
                ("1,2,3,2,1", "200", "900"),
                {
                    "units_per_pack": 9,
                    "units_by_size": [200, 400, 600, 400, 200],
                    "total_units": 1800,
                    "smallest_size_share_pct": "11.11",
                    "verdict": "balanced",
                },
            ),
            (
                ("1,2,17", "100", "900"),
                {"total_units": 2000, "smallest_size_share_pct": "5.00", "verdict": "tail_heavy"},
            ),
        ],
    )
    + calc_table(
        "colourway-minimum",
        ("fabric_minimum_m", "consumption_m", "order_quantity", "colourways"),
        [
            (
                ("300", "1.8", "1000", "4"),
                {
                    "units_per_colourway": 250,
                    "fabric_per_colourway_m": "463.500",
                    "shortfall_m": "0.000",
                    "verdict": "colourway_viable",
                },
            ),
            (
                ("300", "1.8", "400", "4"),
                {
                    "units_per_colourway": 100,
                    "fabric_per_colourway_m": "185.400",
                    "shortfall_m": "114.600",
                    "extra_units_per_colourway": 62,
                    "verdict": "below_fabric_minimum",
                },
            ),
        ],
    )
    + calc_table(
        "sample-cost-recovery",
        ("samples", "sample_cost_cents", "order_quantity"),
        [
            (
                ("12", "15000", "5000"),
                {
                    "total_sample_cents": 180000,
                    "uplift_per_garment_cents": "36.00",
                    "verdict": "recoverable",
                },
            ),
            (
                ("12", "15000", "1000"),
                {"uplift_per_garment_cents": "180.00", "verdict": "sample_heavy"},
            ),
        ],
    )
    + calc_table(
        "development-amortisation",
        ("development_cents", "expected_units", "styles", "contribution_cents"),
        [
            (
                ("500000", "20000", "10", "200"),
                {
                    "development_per_unit_cents": "25.00",
                    "break_even_units": 2500,
                    "coverage_pct": "800.00",
                    "verdict": "covered",
                },
            ),
            (
                ("500000", "1000", "10", "200"),
                {"shortfall_units": 1500, "coverage_pct": "40.00", "verdict": "shortfall"},
            ),
        ],
    )
    + calc_table(
        "tech-pack-change-cost",
        (
            "changes",
            "hours_per_change",
            "rate_cents_per_hour",
            "delay_days",
            "daily_overhead_cents",
            "order_value_cents",
        ),
        [
            (
                ("3", "6", "2500", "2", "40000", "2000000"),
                {
                    "labour_cents": 45000,
                    "delay_cents": 80000,
                    "total_change_cents": 125000,
                    "share_of_order_pct": "6.25",
                    "verdict": "material_change",
                },
            )
        ],
    )
    + calc_table(
        "price-point-ladder",
        ("cost_cents", "target_margin_bp", "price_step_cents", "max_price_cents"),
        [
            (
                ("1150", "4000", "100", None),
                {
                    "exact_price_cents": "1916.67",
                    "ladder_price_cents": 2000,
                    "uplift_cents": "83.33",
                    "realised_margin_pct": "42.50",
                    "verdict": "ladder_healthy",
                },
            ),
            (
                ("1150", "4000", "100", "1900"),
                {"ladder_price_cents": 2000, "verdict": "above_price_ceiling"},
            ),
        ],
    )
    + calc_table(
        "promotional-lift-margin",
        ("price_cents", "cost_cents", "discount_bp", "base_units", "lift_bp"),
        [
            (
                ("2000", "900", "2000", "1000", "8000"),
                {
                    "promo_price_cents": "1600.00",
                    "promo_units": "1800.00",
                    "base_margin_cents": 1100000,
                    "promo_margin_cents": "1260000.00",
                    "required_lift_pct": "57.14",
                    "verdict": "promo_profitable",
                },
            ),
            (
                ("2000", "900", "2000", "1000", "5000"),
                {
                    "promo_margin_cents": "1050000.00",
                    "incremental_margin_cents": "-50000.00",
                    "required_lift_pct": "57.14",
                    "verdict": "promo_dilutive",
                },
            ),
            (
                ("2000", "900", "6000", "1000", "5000"),
                {"promo_price_cents": "800.00", "required_lift_pct": None, "verdict": "below_cost"},
            ),
        ],
    )
    + calc_table(
        "return-rate-margin",
        ("units", "price_cents", "cost_cents", "return_bp", "return_handling_cents", "resale_bp"),
        [
            (
                ("1000", "2000", "900", "2000", "300", None),
                {
                    "returned_units": "200.00",
                    "kept_revenue_cents": "1600000.00",
                    "resale_recovery_cents": "200000.00",
                    "net_margin_cents": "840000.00",
                    "effective_margin_pct": "42.00",
                    "verdict": "healthy",
                },
            ),
            (
                ("1000", "2000", "1500", "4000", "300", "0"),
                {
                    "net_margin_cents": "-420000.00",
                    "effective_margin_pct": "-21.00",
                    "verdict": "returns_erode",
                },
            ),
        ],
    )
    + calc_table(
        "channel-margin-compare",
        (
            "price_cents",
            "cost_cents",
            "wholesale_discount_bp",
            "direct_fees_bp",
            "fulfilment_cents",
        ),
        [
            (
                ("4000", "1200", "5000", "1500", "600"),
                {
                    "wholesale_margin_cents": "800.00",
                    "direct_margin_cents": "1600.00",
                    "break_even_fulfilment_cents": "1400.00",
                    "verdict": "direct_better",
                },
            ),
            (
                ("4000", "1200", "5000", "1500", "2000"),
                {"direct_margin_cents": "200.00", "verdict": "wholesale_better"},
            ),
        ],
    )
    + calc_table(
        "licence-royalty-cost",
        ("units", "price_cents", "royalty_bp", "minimum_guarantee_cents", "advance_cents"),
        [
            (
                ("5000", "3000", "800", "2000000", "500000"),
                {
                    "earned_royalty_cents": "1200000.00",
                    "payable_cents": "2000000.00",
                    "guarantee_shortfall_cents": "800000.00",
                    "net_after_advance_cents": "1500000.00",
                    "royalty_per_unit_cents": "400.00",
                    "verdict": "guarantee_binds",
                },
            ),
            (
                ("20000", "3000", "800", "2000000", "500000"),
                {
                    "earned_royalty_cents": "4800000.00",
                    "net_after_advance_cents": "4300000.00",
                    "verdict": "royalty_earns_out",
                },
            ),
        ],
    )
)


@calc_cases(MERCHANDISING_CASES, group="finance")
def test_merchandising_calculator_exact_outcomes() -> None:
    """Case table above carries the assertions."""


MERCHANDISING_REFUSALS = [
    (
        "open-to-buy",
        {
            "beginning_inventory_cents": "0",
            "ending_inventory_cents": "0",
            "sales_plan_cents": "1000",
            "on_order_cents": "0",
            "margin_bp": "10000",
        },
    ),
    (
        "sell-through-forecast",
        {"received": "100", "sold": "101", "weeks_elapsed": "2", "weeks_total": "10"},
    ),
    ("ratio-pack-allocation", {"ratio": "1,0,2", "packs": "10", "unit_cost_cents": "900"}),
    (
        "colourway-minimum",
        {
            "fabric_minimum_m": "300",
            "consumption_m": "0",
            "order_quantity": "100",
            "colourways": "2",
        },
    ),
    ("price-point-ladder", {"cost_cents": "1000", "target_margin_bp": "10000"}),
    (
        "return-rate-margin",
        {
            "units": "100",
            "price_cents": "2000",
            "cost_cents": "900",
            "return_bp": "11000",
            "return_handling_cents": "300",
        },
    ),
]


@calc_refusals(MERCHANDISING_REFUSALS)
def test_merchandising_calculator_refusals() -> None:
    """Refusal table above carries the assertions."""
