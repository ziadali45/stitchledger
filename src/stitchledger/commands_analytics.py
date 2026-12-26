"""Analytics command rows: quality, trim, people, export, assurance, WIP."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import (
    command_table,
    production_read_rows,
    quality_read_rows,
    query_rows,
)
from stitchledger.domain_aql_pass_rate import aql_pass_rate_board
from stitchledger.domain_assurance import buyer_compliance, cash_forecast
from stitchledger.domain_audit_boards import defect_escape_board, final_audit_readiness
from stitchledger.domain_buyer_collections import buyer_collections_board
from stitchledger.domain_capa_analytics import (
    buyer_audit_profile,
    capa_ageing_board,
    repeat_finding_board,
)
from stitchledger.domain_capa_forecast import capa_closure_forecast
from stitchledger.domain_carbon_plan import utility_cost_or_carbon
from stitchledger.domain_compliance_forecast import certificate_expiry_or_forecast
from stitchledger.domain_coverage import absence_risk_board, skill_coverage_board
from stitchledger.domain_documents import buyer_concentration, shipment_documents
from stitchledger.domain_export import export_audit_csv, export_report_csv
from stitchledger.domain_fabric_waste import cut_efficiency_or_waste
from stitchledger.domain_gsm_variance import gsm_variance_board
from stitchledger.domain_inspection_backlog import inspection_backlog_board
from stitchledger.domain_inventory import committed_value, inventory_value
from stitchledger.domain_line_efficiency import line_efficiency_trend_or_forecast
from stitchledger.domain_mix_boards import size_mix_board, style_mix_board
from stitchledger.domain_operations_boards import (
    carton_cube_board,
    cash_gap_board,
    supplier_roll_quality,
    tna_float_board,
)
from stitchledger.domain_operator_spread import operator_spread_board
from stitchledger.domain_order_risk import order_risk_board
from stitchledger.domain_people import cover_plan, line_output, operator_roster
from stitchledger.domain_planning_boards import (
    amendment_ageing_board,
    certificate_horizon_board,
    certification_gap_board,
    tna_slack_board,
)
from stitchledger.domain_quality_analytics import (
    aql_oc_analysis,
    defect_trend_board,
    inspector_calibration_board,
)
from stitchledger.domain_quality_boards import (
    defect_severity_mix,
    inspector_workload_board,
    rework_ageing_cost,
)
from stitchledger.domain_reservation_expiry import reservation_expiry_or_release
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_rework_economics import rework_economics_board
from stitchledger.domain_rework_repeat import rework_repeat_or_recurrence
from stitchledger.domain_risk_boards import fabric_cover_horizon
from stitchledger.domain_route import finishing_rework, finishing_route
from stitchledger.domain_shipment_invoice import shipment_invoice_gap_board
from stitchledger.domain_stock_boards import (
    bundle_ageing_board,
    sample_ageing_board,
    shade_lot_fragmentation,
    trim_cover_days,
)
from stitchledger.domain_supplier import supplier_board
from stitchledger.domain_supplier_risk import supplier_scorecard_risk
from stitchledger.domain_supply_boards import (
    machine_downtime_pareto,
    maintenance_overdue_board,
    subcontractor_performance_board,
)
from stitchledger.domain_switching import buyer_switching, rectifying_plan, switching_board
from stitchledger.domain_techpack import tech_pack_check
from stitchledger.domain_tna_owner_load import tna_owner_load_or_rebalance
from stitchledger.domain_trade import landed_cost_board
from stitchledger.domain_trade_boards import (
    booking_cutoff_board,
    freight_quote_board,
    lc_milestone_board,
    penalty_exposure_board,
)
from stitchledger.domain_trend_boards import defect_cusum_board
from stitchledger.domain_trim import order_trim_position, trim_queue, trim_reorder
from stitchledger.domain_wip import wip_board, wip_value
from stitchledger.domain_workforce_plan import cross_training_or_workforce
from stitchledger.domain_workshop_boards import (
    fit_comment_board,
    incentive_payout_board,
    label_batch_board,
    wash_batch_board,
)

PO = "purchase_orders"


def analytics_commands() -> list[Command]:
    return command_table(
        quality_read_rows(
            ("quality aql-pass-rate", aql_pass_rate_board, ("aql_failing",)),
            (
                "quality rework-repeat",
                rework_repeat_or_recurrence,
                ("rework_systemic", "recurrence_systemic", "recurrence_watch"),
            ),
            ("quality inspection-backlog", inspection_backlog_board, ("backlog_stale",)),
            ("quality rework-summary", rework_summary, ("aged_backlog",)),
            ("quality first-pass", first_pass),
            ("purchase-order defect-profile", defect_profile, ("critical_present",)),
            ("quality defect-trend", defect_trend_board, ("rising_defects",)),
            ("quality inspector-calibration", inspector_calibration_board, ("calibration_review",)),
            ("quality aql-oc", aql_oc_analysis, ("risk_exceeded",)),
            (
                "quality rework-economics",
                rework_economics_board,
                ("backlog_exceeds_week", "scrap_cheaper"),
            ),
        ),
        query_rows(
            (
                "planning tna-owner-load",
                tna_owner_load_or_rebalance,
                ("owners_loaded", "rebalance_proposed", "rebalance_unresolvable"),
            ),
            ("planning style-mix", style_mix_board, ("style_concentrated",)),
            (
                "fabric reservation-expiry",
                reservation_expiry_or_release,
                ("holds_at_risk", "release_shortfall", "release_candidates_found"),
            ),
            (
                "planning cut-efficiency",
                cut_efficiency_or_waste,
                ("markers_wasteful", "fabric_waste_opportunity", "fabric_waste_unpriced"),
            ),
            ("planning size-mix", size_mix_board, ("mix_concentrated",)),
            ("fabric gsm-variance", gsm_variance_board, ("gsm_wandering",)),
            ("fabric trim-queue", trim_queue, ("shortage",)),
            ("purchase-order trim-position", order_trim_position, ("shortage",)),
            ("fabric trim-reorder", trim_reorder, ("reorder_needed",)),
            ("sewing-line output", line_output, ("defects_over_limit",)),
            ("sewing-line roster", operator_roster, {"unless": "staffed"}),
            ("sewing-line cover-plan", cover_plan, ("line_down",)),
        ),
        production_read_rows(
            ("people efficiency-spread", operator_spread_board, ("spread_dispersed",)),
            (
                "people skill-coverage",
                skill_coverage_board,
                ("single_point_present", "thin_coverage"),
            ),
            (
                "people cross-training",
                cross_training_or_workforce,
                (
                    "roster_cannot_fill",
                    "training_needed",
                    "workforce_plan_closes",
                    "workforce_gap_unclosed",
                ),
            ),
            ("people absence-risk", absence_risk_board, ("absence_risk_present", "watch")),
        ),
        (
            "write",
            "report export",
            export_report_csv,
            {"help": "write a report's rows to a 0600 CSV file (audited)"},
        ),
        (
            "admin",
            "audit export",
            export_audit_csv,
            {"help": "write recent audit rows to a 0600 CSV file (audited, admin only)"},
        ),
        query_rows(
            ("purchase-order finishing-route", finishing_route, ("out_of_sequence",)),
            ("purchase-order finishing-rework", finishing_rework, ("high_rework",)),
            (
                "certificate expiry",
                certificate_expiry_or_forecast,
                (
                    "expired_present",
                    "expiring_soon",
                    "compliance_not_ready",
                    "compliance_watch",
                    "compliance_no_evidence",
                ),
            ),
            ("buyer compliance", buyer_compliance, ("blocked",)),
        ),
        ("finance_read", "finance cash-forecast", cash_forecast, ("overdue_receivables",)),
        query_rows(
            ("purchase-order wip-value", wip_value, ("rework_present",)),
            ("planning wip-board", wip_board),
            (
                "fabric supplier-scorecard",
                supplier_scorecard_risk,
                ("quality_risk", "supplier_risk"),
            ),
            ("fabric supplier-board", supplier_board, ("risk_present",)),
            ("fabric inventory-value", inventory_value, ("unpriced_present",)),
            ("purchase-order committed-value", committed_value, ("unpriced_present",)),
            ("shipment documents", shipment_documents, ("incomplete",)),
            ("planning buyer-concentration", buyer_concentration, ("concentrated",)),
            ("style tech-pack-check", tech_pack_check, ("incomplete",)),
        ),
        quality_read_rows(
            (
                "quality switching-board",
                switching_board,
                ("discontinued_present", "tightened_present"),
            ),
            ("buyer switching", buyer_switching, ("tightened", "discontinued")),
            ("purchase-order rectifying-plan", rectifying_plan, ("screening_heavy",)),
            ("capa ageing-board", capa_ageing_board, ("critical_overdue", "overdue_present")),
            ("capa repeat-findings", repeat_finding_board, ("repeat_present", "watch")),
            (
                "capa closure-forecast",
                capa_closure_forecast,
                ("closure_at_risk", "closure_beyond_capacity"),
            ),
            ("buyer audit-profile", buyer_audit_profile, ("critical_overdue", "overdue_present")),
        ),
        ("query", "planning order-risk", order_risk_board, ("critical_present", "watch_present")),
        ("query", "fabric cover-horizon", fabric_cover_horizon, ("cover_short", "cover_thin")),
        (
            "production_read",
            "sewing-line efficiency-trend",
            line_efficiency_trend_or_forecast,
            (
                "line_falling",
                "efficiency_declining",
                "efficiency_below_target",
                "forecast_implausible",
                "forecast_insufficient_data",
            ),
        ),
        ("quality_read", "quality defect-cusum", defect_cusum_board, ("defect_drift",)),
        ("finance_read", "finance cash-gap", cash_gap_board, ("funding_gap",)),
        (
            "finance_read",
            "finance shipment-invoice-gap",
            shipment_invoice_gap_board,
            ("invoice_gap_present",),
        ),
        (
            "finance_read",
            "finance buyer-collections",
            buyer_collections_board,
            ("collections_overdue",),
        ),
        (
            "query",
            "fabric supplier-quality",
            supplier_roll_quality,
            ("supplier_review", "supplier_watch"),
        ),
        ("query", "planning carton-cube", carton_cube_board, ("carton_review",)),
        ("query", "planning tna-float", tna_float_board, ("float_negative", "float_tight")),
        quality_read_rows(
            ("quality inspector-workload", inspector_workload_board, ("inspector_concentrated",)),
            ("quality severity-mix", defect_severity_mix, ("critical_present",)),
            ("quality rework-ageing-cost", rework_ageing_cost, ("rework_aged",)),
            ("quality audit-readiness", final_audit_readiness, ("audit_not_ready",)),
            (
                "quality defect-escapes",
                defect_escape_board,
                ("escape_risk_present", "uninspected_packed_present", "escape_watch_present"),
            ),
        ),
        ("query", "fabric shade-fragmentation", shade_lot_fragmentation, ("shade_fragmented",)),
        ("query", "fabric trim-cover", trim_cover_days, ("trim_cover_low",)),
        ("production_read", "planning bundle-ageing", bundle_ageing_board, ("bundles_aged",)),
        ("query", "planning sample-ageing", sample_ageing_board, ("samples_overdue",)),
        (
            "production_read",
            "planning machine-downtime",
            machine_downtime_pareto,
            ("downtime_concentrated",),
        ),
        (
            "production_read",
            "planning maintenance-overdue",
            maintenance_overdue_board,
            ("maintenance_backlogged",),
        ),
        (
            "query",
            "planning utility-cost",
            utility_cost_or_carbon,
            ("no_meter_readings", "carbon_no_emissions", "carbon_target_unmet"),
        ),
        (
            "query",
            "planning subcontractor-performance",
            subcontractor_performance_board,
            ("subcontract_overdue",),
        ),
        ("finance_read", "finance freight-quotes", freight_quote_board, ("quotes_stale",)),
        ("finance_read", "finance landed-cost", landed_cost_board, ("trade_off",)),
        ("query", "planning booking-cutoffs", booking_cutoff_board, ("cutoff_missed",)),
        ("finance_read", "finance lc-milestones", lc_milestone_board, ("lc_claims_overdue",)),
        (
            "finance_read",
            "finance penalty-exposure",
            penalty_exposure_board,
            ("penalty_exposure_open",),
        ),
        ("query", "planning tna-slack", tna_slack_board, ("tna_at_risk",)),
        ("query", "planning amendment-ageing", amendment_ageing_board, ("amendments_stale",)),
        (
            "quality_read",
            "quality certificate-horizon",
            certificate_horizon_board,
            ("certificates_expired", "certificates_expiring"),
        ),
        (
            "quality_read",
            "quality certification-gap",
            certification_gap_board,
            ("certification_cliff",),
        ),
        ("production_read", "planning wash-batches", wash_batch_board, ("wash_failures",)),
        ("production_read", "planning label-batches", label_batch_board, ("label_voids_present",)),
        (
            "finance_read",
            "finance incentive-payouts",
            incentive_payout_board,
            ("incentive_zeroes_present",),
        ),
        ("quality_read", "quality fit-comments", fit_comment_board, ("fit_critical_open",)),
    )
