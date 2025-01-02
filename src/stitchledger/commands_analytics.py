"""Analytics command rows: quality, trim, people, export, assurance, WIP."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import domain_row as row
from stitchledger.commands_common import finance, production, quality, query, write
from stitchledger.domain_assurance import buyer_compliance, cash_forecast, certificate_expiry
from stitchledger.domain_capa_analytics import (
    buyer_audit_profile,
    capa_ageing_board,
    repeat_finding_board,
)
from stitchledger.domain_coverage import (
    absence_risk_board,
    cross_training_plan,
    skill_coverage_board,
)
from stitchledger.domain_documents import buyer_concentration, shipment_documents
from stitchledger.domain_export import export_audit_csv, export_report_csv
from stitchledger.domain_inventory import committed_value, inventory_value
from stitchledger.domain_operations_boards import (
    carton_cube_board,
    cash_gap_board,
    supplier_roll_quality,
    tna_float_board,
)
from stitchledger.domain_people import cover_plan, line_output, operator_roster
from stitchledger.domain_planning_boards import (
    amendment_ageing_board,
    certificate_horizon_board,
    certification_gap_board,
    tna_slack_board,
)
from stitchledger.domain_quality_analytics import (
    defect_trend_board,
    inspector_calibration_board,
    rework_economics_board,
)
from stitchledger.domain_quality_boards import (
    defect_severity_mix,
    final_audit_readiness,
    inspector_workload_board,
    rework_ageing_cost,
)
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_risk_boards import (
    defect_cusum_board,
    fabric_cover_horizon,
    line_efficiency_trend,
    order_risk_scoreboard,
)
from stitchledger.domain_route import finishing_rework, finishing_route
from stitchledger.domain_stock_boards import (
    bundle_ageing_board,
    sample_ageing_board,
    shade_lot_fragmentation,
    trim_cover_days,
)
from stitchledger.domain_supplier import supplier_board, supplier_scorecard
from stitchledger.domain_supply_boards import (
    machine_downtime_pareto,
    maintenance_overdue_board,
    subcontractor_performance_board,
    utility_cost_board,
)
from stitchledger.domain_switching import buyer_switching, rectifying_plan, switching_board
from stitchledger.domain_techpack import tech_pack_check
from stitchledger.domain_trade_boards import (
    booking_cutoff_board,
    freight_quote_board,
    lc_milestone_board,
    penalty_exposure_board,
)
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
        row(quality, "quality rework-summary", rework_summary, negative=("aged_backlog",)),
        row(quality, "quality first-pass", first_pass),
        row(
            quality, "purchase-order defect-profile", defect_profile, negative=("critical_present",)
        ),
        row(quality, "quality defect-trend", defect_trend_board, negative=("rising_defects",)),
        row(
            quality,
            "quality inspector-calibration",
            inspector_calibration_board,
            negative=("calibration_review",),
        ),
        row(
            quality,
            "quality rework-economics",
            rework_economics_board,
            negative=("backlog_exceeds_week", "scrap_cheaper"),
        ),
        row(query, "fabric trim-queue", trim_queue, negative=("shortage",)),
        row(query, "purchase-order trim-position", order_trim_position, negative=("shortage",)),
        row(query, "fabric trim-reorder", trim_reorder, negative=("reorder_needed",)),
        row(query, "sewing-line output", line_output, negative=("defects_over_limit",)),
        row(query, "sewing-line roster", operator_roster, unless="staffed"),
        row(query, "sewing-line cover-plan", cover_plan, negative=("line_down",)),
        row(
            production,
            "people skill-coverage",
            skill_coverage_board,
            negative=("single_point_present", "thin_coverage"),
            mutation=False,
        ),
        row(
            production,
            "people cross-training",
            cross_training_plan,
            negative=("roster_cannot_fill", "training_needed"),
            mutation=False,
        ),
        row(
            production,
            "people absence-risk",
            absence_risk_board,
            negative=("absence_risk_present", "watch"),
            mutation=False,
        ),
        row(
            write,
            "report export",
            export_report_csv,
            help="write a report's rows to a 0600 CSV file (audited)",
        ),
        row(
            write,
            "audit export",
            export_audit_csv,
            help="write recent audit rows to a 0600 CSV file (audited)",
        ),
        row(
            query, "purchase-order finishing-route", finishing_route, negative=("out_of_sequence",)
        ),
        row(query, "purchase-order finishing-rework", finishing_rework, negative=("high_rework",)),
        row(query, "certificate expiry", certificate_expiry, unless="all_valid"),
        row(query, "buyer compliance", buyer_compliance, negative=("blocked",)),
        row(finance, "finance cash-forecast", cash_forecast, negative=("overdue_receivables",)),
        row(query, "purchase-order wip-value", wip_value, negative=("rework_present",)),
        row(query, "planning wip-board", wip_board),
        row(query, "fabric supplier-scorecard", supplier_scorecard, negative=("quality_risk",)),
        row(query, "fabric supplier-board", supplier_board, negative=("risk_present",)),
        row(query, "fabric inventory-value", inventory_value, negative=("unpriced_present",)),
        row(
            query, "purchase-order committed-value", committed_value, negative=("unpriced_present",)
        ),
        row(query, "shipment documents", shipment_documents, negative=("incomplete",)),
        row(query, "planning buyer-concentration", buyer_concentration, negative=("concentrated",)),
        row(query, "style tech-pack-check", tech_pack_check, negative=("incomplete",)),
        row(
            quality,
            "quality switching-board",
            switching_board,
            negative=("discontinued_present", "tightened_present"),
        ),
        row(quality, "buyer switching", buyer_switching, negative=("tightened", "discontinued")),
        row(
            quality,
            "purchase-order rectifying-plan",
            rectifying_plan,
            negative=("screening_heavy",),
        ),
        row(
            quality,
            "capa ageing-board",
            capa_ageing_board,
            negative=("critical_overdue", "overdue_present"),
        ),
        row(
            quality,
            "capa repeat-findings",
            repeat_finding_board,
            negative=("repeat_present", "watch"),
        ),
        row(
            quality,
            "buyer audit-profile",
            buyer_audit_profile,
            negative=("critical_overdue", "overdue_present"),
        ),
        row(
            query,
            "planning order-risk",
            order_risk_scoreboard,
            negative=("critical_present", "watch_present"),
        ),
        row(
            query,
            "fabric cover-horizon",
            fabric_cover_horizon,
            negative=("cover_short", "cover_thin"),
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
            query,
            "fabric supplier-quality",
            supplier_roll_quality,
            negative=("supplier_review", "supplier_watch"),
        ),
        row(query, "planning carton-cube", carton_cube_board, negative=("carton_review",)),
        row(
            query, "planning tna-float", tna_float_board, negative=("float_negative", "float_tight")
        ),
        row(
            quality,
            "quality inspector-workload",
            inspector_workload_board,
            negative=("inspector_concentrated",),
        ),
        row(quality, "quality severity-mix", defect_severity_mix, negative=("critical_present",)),
        row(quality, "quality rework-ageing-cost", rework_ageing_cost, negative=("rework_aged",)),
        row(
            quality, "quality audit-readiness", final_audit_readiness, negative=("audit_not_ready",)
        ),
        row(
            query,
            "fabric shade-fragmentation",
            shade_lot_fragmentation,
            negative=("shade_fragmented",),
        ),
        row(query, "fabric trim-cover", trim_cover_days, negative=("trim_cover_low",)),
        row(
            production,
            "planning bundle-ageing",
            bundle_ageing_board,
            negative=("bundles_aged",),
            mutation=False,
        ),
        row(query, "planning sample-ageing", sample_ageing_board, negative=("samples_overdue",)),
        row(
            production,
            "planning machine-downtime",
            machine_downtime_pareto,
            negative=("downtime_concentrated",),
            mutation=False,
        ),
        row(
            production,
            "planning maintenance-overdue",
            maintenance_overdue_board,
            negative=("maintenance_backlogged",),
            mutation=False,
        ),
        row(query, "planning utility-cost", utility_cost_board, negative=("no_meter_readings",)),
        row(
            query,
            "planning subcontractor-performance",
            subcontractor_performance_board,
            negative=("subcontract_overdue",),
        ),
        row(finance, "finance freight-quotes", freight_quote_board, negative=("quotes_stale",)),
        row(query, "planning booking-cutoffs", booking_cutoff_board, negative=("cutoff_missed",)),
        row(finance, "finance lc-milestones", lc_milestone_board, negative=("lc_claims_overdue",)),
        row(
            finance,
            "finance penalty-exposure",
            penalty_exposure_board,
            negative=("penalty_exposure_open",),
        ),
        row(query, "planning tna-slack", tna_slack_board, negative=("tna_at_risk",)),
        row(
            query,
            "planning amendment-ageing",
            amendment_ageing_board,
            negative=("amendments_stale",),
        ),
        row(
            quality,
            "quality certificate-horizon",
            certificate_horizon_board,
            negative=("certificates_expired", "certificates_expiring"),
        ),
        row(
            quality,
            "quality certification-gap",
            certification_gap_board,
            negative=("certification_cliff",),
        ),
        row(
            production,
            "planning wash-batches",
            wash_batch_board,
            negative=("wash_failures",),
            mutation=False,
        ),
        row(
            production,
            "planning label-batches",
            label_batch_board,
            negative=("label_voids_present",),
            mutation=False,
        ),
        row(
            finance,
            "finance incentive-payouts",
            incentive_payout_board,
            negative=("incentive_zeroes_present",),
        ),
        row(quality, "quality fit-comments", fit_comment_board, negative=("fit_critical_open",)),
    ]
