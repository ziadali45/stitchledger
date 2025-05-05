"""Analytics command rows: quality, trim, people, export, assurance, WIP."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import domain_row as row
from stitchledger.commands_common import (
    finance,
    finance_rows,
    production,
    production_rows,
    quality,
    quality_rows,
    query,
    query_rows,
    write_rows,
)
from stitchledger.domain_aql_pass_rate import aql_pass_rate_board
from stitchledger.domain_assurance import buyer_compliance, cash_forecast, certificate_expiry
from stitchledger.domain_audit_boards import defect_escape_board, final_audit_readiness
from stitchledger.domain_buyer_collections import buyer_collections_board
from stitchledger.domain_capa_analytics import (
    buyer_audit_profile,
    capa_ageing_board,
    repeat_finding_board,
)
from stitchledger.domain_capa_forecast import capa_closure_forecast
from stitchledger.domain_coverage import (
    absence_risk_board,
    cross_training_plan,
    skill_coverage_board,
)
from stitchledger.domain_cut_efficiency import cut_efficiency_board
from stitchledger.domain_documents import buyer_concentration, shipment_documents
from stitchledger.domain_export import export_audit_csv, export_report_csv
from stitchledger.domain_gsm_variance import gsm_variance_board
from stitchledger.domain_inspection_backlog import inspection_backlog_board
from stitchledger.domain_inventory import committed_value, inventory_value
from stitchledger.domain_operations_boards import (
    carton_cube_board,
    cash_gap_board,
    supplier_roll_quality,
    tna_float_board,
)
from stitchledger.domain_operator_spread import operator_spread_board
from stitchledger.domain_people import cover_plan, line_output, operator_roster
from stitchledger.domain_planning_boards import (
    amendment_ageing_board,
    certificate_horizon_board,
    certification_gap_board,
    tna_slack_board,
)
from stitchledger.domain_quality_analytics import defect_trend_board, inspector_calibration_board
from stitchledger.domain_quality_boards import (
    defect_severity_mix,
    inspector_workload_board,
    rework_ageing_cost,
)
from stitchledger.domain_reservation_expiry import reservation_expiry_board
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_rework_economics import rework_economics_board
from stitchledger.domain_rework_repeat import rework_repeat_board
from stitchledger.domain_risk_boards import fabric_cover_horizon, order_risk_scoreboard
from stitchledger.domain_route import finishing_rework, finishing_route
from stitchledger.domain_shipment_invoice import shipment_invoice_gap_board
from stitchledger.domain_size_mix import size_mix_board
from stitchledger.domain_stock_boards import (
    bundle_ageing_board,
    sample_ageing_board,
    shade_lot_fragmentation,
    trim_cover_days,
)
from stitchledger.domain_style_mix import style_mix_board
from stitchledger.domain_supplier import supplier_board, supplier_scorecard
from stitchledger.domain_supply_boards import (
    machine_downtime_pareto,
    maintenance_overdue_board,
    subcontractor_performance_board,
    utility_cost_board,
)
from stitchledger.domain_switching import buyer_switching, rectifying_plan, switching_board
from stitchledger.domain_techpack import tech_pack_check
from stitchledger.domain_tna_owner_load import tna_owner_load_board
from stitchledger.domain_trade_boards import (
    booking_cutoff_board,
    freight_quote_board,
    lc_milestone_board,
    penalty_exposure_board,
)
from stitchledger.domain_trend_boards import defect_cusum_board, line_efficiency_trend
from stitchledger.domain_trim import order_trim_position, trim_queue, trim_reorder
from stitchledger.domain_wip import wip_board, wip_value
from stitchledger.domain_workshop_boards import (
    fit_comment_board,
    incentive_payout_board,
    label_batch_board,
    wash_batch_board,
)

PO = "purchase_orders"
LINE = "sewing_lines"


def analytics_commands() -> list[Command]:
    return [
        *quality_rows(
            ("quality aql-pass-rate", aql_pass_rate_board, ("aql_failing",)),
            ("quality rework-repeat", rework_repeat_board, ("rework_systemic",)),
            ("quality inspection-backlog", inspection_backlog_board, ("backlog_stale",)),
            ("quality rework-summary", rework_summary, ("aged_backlog",)),
            ("quality first-pass", first_pass),
            ("purchase-order defect-profile", defect_profile, ("critical_present",)),
            ("quality defect-trend", defect_trend_board, ("rising_defects",)),
            ("quality inspector-calibration", inspector_calibration_board, ("calibration_review",)),
            (
                "quality rework-economics",
                rework_economics_board,
                ("backlog_exceeds_week", "scrap_cheaper"),
            ),
        ),
        *query_rows(
            ("planning tna-owner-load", tna_owner_load_board, ("owners_loaded",)),
            ("planning style-mix", style_mix_board, ("style_concentrated",)),
            ("fabric reservation-expiry", reservation_expiry_board, ("holds_at_risk",)),
            ("planning cut-efficiency", cut_efficiency_board, ("markers_wasteful",)),
            ("planning size-mix", size_mix_board, ("mix_concentrated",)),
            ("fabric gsm-variance", gsm_variance_board, ("gsm_wandering",)),
            ("fabric trim-queue", trim_queue, ("shortage",)),
            ("purchase-order trim-position", order_trim_position, ("shortage",)),
            ("fabric trim-reorder", trim_reorder, ("reorder_needed",)),
            ("sewing-line output", line_output, ("defects_over_limit",)),
            ("sewing-line roster", operator_roster, {"unless": "staffed"}),
            ("sewing-line cover-plan", cover_plan, ("line_down",)),
        ),
        *production_rows(
            (
                "people efficiency-spread",
                operator_spread_board,
                ("spread_dispersed",),
                {"mutation": False},
            ),
            (
                "people skill-coverage",
                skill_coverage_board,
                ("single_point_present", "thin_coverage"),
                {"mutation": False},
            ),
            (
                "people cross-training",
                cross_training_plan,
                ("roster_cannot_fill", "training_needed"),
                {"mutation": False},
            ),
            (
                "people absence-risk",
                absence_risk_board,
                ("absence_risk_present", "watch"),
                {"mutation": False},
            ),
        ),
        *write_rows(
            (
                "report export",
                export_report_csv,
                {"help": "write a report's rows to a 0600 CSV file (audited)"},
            ),
            (
                "audit export",
                export_audit_csv,
                {"help": "write recent audit rows to a 0600 CSV file (audited)"},
            ),
        ),
        *query_rows(
            ("purchase-order finishing-route", finishing_route, ("out_of_sequence",)),
            ("purchase-order finishing-rework", finishing_rework, ("high_rework",)),
            ("certificate expiry", certificate_expiry, {"unless": "all_valid"}),
            ("buyer compliance", buyer_compliance, ("blocked",)),
        ),
        row(finance, "finance cash-forecast", cash_forecast, negative=("overdue_receivables",)),
        *query_rows(
            ("purchase-order wip-value", wip_value, ("rework_present",)),
            ("planning wip-board", wip_board),
            ("fabric supplier-scorecard", supplier_scorecard, ("quality_risk",)),
            ("fabric supplier-board", supplier_board, ("risk_present",)),
            ("fabric inventory-value", inventory_value, ("unpriced_present",)),
            ("purchase-order committed-value", committed_value, ("unpriced_present",)),
            ("shipment documents", shipment_documents, ("incomplete",)),
            ("planning buyer-concentration", buyer_concentration, ("concentrated",)),
            ("style tech-pack-check", tech_pack_check, ("incomplete",)),
        ),
        *quality_rows(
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
        *query_rows(
            ("planning order-risk", order_risk_scoreboard, ("critical_present", "watch_present")),
            ("fabric cover-horizon", fabric_cover_horizon, ("cover_short", "cover_thin")),
        ),
        row(
            production,
            "sewing-line efficiency-trend",
            line_efficiency_trend,
            negative=("line_falling",),
            mutation=False,
        ),
        row(quality, "quality defect-cusum", defect_cusum_board, negative=("defect_drift",)),
        row(finance, "finance cash-gap", cash_gap_board, negative=("funding_gap",)),
        row(
            finance,
            "finance shipment-invoice-gap",
            shipment_invoice_gap_board,
            negative=("invoice_gap_present",),
        ),
        row(
            finance,
            "finance buyer-collections",
            buyer_collections_board,
            negative=("collections_overdue",),
        ),
        *query_rows(
            (
                "fabric supplier-quality",
                supplier_roll_quality,
                ("supplier_review", "supplier_watch"),
            ),
            ("planning carton-cube", carton_cube_board, ("carton_review",)),
            ("planning tna-float", tna_float_board, ("float_negative", "float_tight")),
        ),
        *quality_rows(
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
        *query_rows(
            ("fabric shade-fragmentation", shade_lot_fragmentation, ("shade_fragmented",)),
            ("fabric trim-cover", trim_cover_days, ("trim_cover_low",)),
        ),
        row(
            production,
            "planning bundle-ageing",
            bundle_ageing_board,
            negative=("bundles_aged",),
            mutation=False,
        ),
        row(query, "planning sample-ageing", sample_ageing_board, negative=("samples_overdue",)),
        *production_rows(
            (
                "planning machine-downtime",
                machine_downtime_pareto,
                ("downtime_concentrated",),
                {"mutation": False},
            ),
            (
                "planning maintenance-overdue",
                maintenance_overdue_board,
                ("maintenance_backlogged",),
                {"mutation": False},
            ),
        ),
        *query_rows(
            ("planning utility-cost", utility_cost_board, ("no_meter_readings",)),
            (
                "planning subcontractor-performance",
                subcontractor_performance_board,
                ("subcontract_overdue",),
            ),
        ),
        row(finance, "finance freight-quotes", freight_quote_board, negative=("quotes_stale",)),
        row(query, "planning booking-cutoffs", booking_cutoff_board, negative=("cutoff_missed",)),
        *finance_rows(
            ("finance lc-milestones", lc_milestone_board, ("lc_claims_overdue",)),
            ("finance penalty-exposure", penalty_exposure_board, ("penalty_exposure_open",)),
        ),
        *query_rows(
            ("planning tna-slack", tna_slack_board, ("tna_at_risk",)),
            ("planning amendment-ageing", amendment_ageing_board, ("amendments_stale",)),
        ),
        *quality_rows(
            (
                "quality certificate-horizon",
                certificate_horizon_board,
                ("certificates_expired", "certificates_expiring"),
            ),
            ("quality certification-gap", certification_gap_board, ("certification_cliff",)),
        ),
        *production_rows(
            ("planning wash-batches", wash_batch_board, ("wash_failures",), {"mutation": False}),
            (
                "planning label-batches",
                label_batch_board,
                ("label_voids_present",),
                {"mutation": False},
            ),
        ),
        row(
            finance,
            "finance incentive-payouts",
            incentive_payout_board,
            negative=("incentive_zeroes_present",),
        ),
        row(quality, "quality fit-comments", fit_comment_board, negative=("fit_critical_open",)),
    ]
