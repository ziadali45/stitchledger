"""Analytics command rows: quality, trim, people, export, assurance, WIP."""

from __future__ import annotations

from stitchledger.command_types import Command
from stitchledger.commands_common import domain_row as row
from stitchledger.commands_common import finance, quality, query, write
from stitchledger.domain_assurance import buyer_compliance, cash_forecast, certificate_expiry
from stitchledger.domain_documents import buyer_concentration, shipment_documents
from stitchledger.domain_export import export_audit_csv, export_report_csv
from stitchledger.domain_inventory import committed_value, inventory_value
from stitchledger.domain_people import cover_plan, line_output, operator_roster
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_route import finishing_rework, finishing_route
from stitchledger.domain_supplier import supplier_board, supplier_scorecard
from stitchledger.domain_techpack import tech_pack_check
from stitchledger.domain_trim import order_trim_position, trim_queue, trim_reorder
from stitchledger.domain_wip import wip_board, wip_value

PO = "purchase_orders"
LINE = "sewing_lines"


def analytics_commands() -> list[Command]:
    return [
        row(
            quality,
            "quality rework-summary",
            rework_summary,
            negative=("aged_backlog",),
            help="open rework aged into buckets with scrap share",
        ),
        row(quality, "quality first-pass", first_pass),
        row(
            quality,
            "purchase-order defect-profile",
            defect_profile,
            negative=("critical_present",),
            help="order defects by category and severity, top codes",
        ),
        row(
            query,
            "fabric trim-queue",
            trim_queue,
            negative=("shortage",),
            help="allocate trim stock to open orders by ship date",
        ),
        row(
            query,
            "purchase-order trim-position",
            order_trim_position,
            negative=("shortage",),
            help="order position in each trim allocation queue",
        ),
        row(query, "fabric trim-reorder", trim_reorder, negative=("reorder_needed",)),
        row(
            query,
            "sewing-line output",
            line_output,
            negative=("defects_over_limit",),
            help="daily produced and defect rate over a date range",
        ),
        row(
            query,
            "sewing-line roster",
            operator_roster,
            unless="staffed",
            help="declared headcount versus active roster by grade",
        ),
        row(
            query,
            "sewing-line cover-plan",
            cover_plan,
            negative=("line_down",),
            help="overtime needed to hold output when operators absent",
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
            query,
            "purchase-order finishing-route",
            finishing_route,
            negative=("out_of_sequence",),
            help="finishing route conformance by style category",
        ),
        row(
            query,
            "purchase-order finishing-rework",
            finishing_rework,
            negative=("high_rework",),
            help="finishing rework loop rate by process",
        ),
        row(
            query,
            "certificate expiry",
            certificate_expiry,
            unless="all_valid",
            help="certificates by days to expiry with warning state",
        ),
        row(
            query,
            "buyer compliance",
            buyer_compliance,
            negative=("blocked",),
            help="buyer audit readiness: findings, CAPA, certificates",
        ),
        row(
            finance,
            "finance cash-forecast",
            cash_forecast,
            negative=("overdue_receivables",),
            help="invoice balances and LC milestones due per week",
        ),
        row(
            query,
            "purchase-order wip-value",
            wip_value,
            negative=("rework_present",),
            help="bundle pieces and earned WIP value by stage",
        ),
        row(query, "planning wip-board", wip_board),
        row(
            query,
            "fabric supplier-scorecard",
            supplier_scorecard,
            negative=("quality_risk",),
            help="roll rejection, points and lab tests for one supplier",
        ),
        row(query, "fabric supplier-board", supplier_board, negative=("risk_present",)),
        row(
            query,
            "fabric inventory-value",
            inventory_value,
            negative=("unpriced_present",),
            help="fabric, trim and remnant stock valued at BOM cost",
        ),
        row(
            query,
            "purchase-order committed-value",
            committed_value,
            negative=("unpriced_present",),
            help="fabric held or issued against the order, valued",
        ),
        row(
            query,
            "shipment documents",
            shipment_documents,
            negative=("incomplete",),
            help="packing list, final audit, invoice, LC and tracking check",
        ),
        row(
            query,
            "planning buyer-concentration",
            buyer_concentration,
            negative=("concentrated",),
            help="open order value share by buyer with Herfindahl index",
        ),
        row(
            query,
            "style tech-pack-check",
            tech_pack_check,
            negative=("incomplete",),
            help="BOM, bulletin SMV, grading and target-cost completeness",
        ),
    ]
