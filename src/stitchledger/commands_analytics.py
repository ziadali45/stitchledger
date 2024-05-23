"""Analytics command rows: quality, trim, people, export, assurance, WIP."""

from __future__ import annotations

from stitchledger.cli import Command, num, opt, req
from stitchledger.commands_common import AS_OF, KEY, domain_row, finance, quality, query, write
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
        domain_row(
            quality,
            "quality rework-summary",
            rework_summary,
            (AS_OF,),
            date_field="as_of",
            negative=("aged_backlog",),
            help="open rework aged into buckets with scrap share",
        ),
        domain_row(
            quality,
            "quality first-pass",
            first_pass,
            (opt("kind"),),
            fields=("kind",),
            help="accepted-lot yield and defects per hundred by kind",
        ),
        domain_row(
            quality,
            "purchase-order defect-profile",
            defect_profile,
            (KEY,),
            table=PO,
            negative=("critical_present",),
            help="order defects by category and severity, top codes",
        ),
        domain_row(
            query,
            "fabric trim-queue",
            trim_queue,
            (req("item_code"),),
            fields=("item_code",),
            negative=("shortage",),
            help="allocate trim stock to open orders by ship date",
        ),
        domain_row(
            query,
            "purchase-order trim-position",
            order_trim_position,
            (KEY,),
            table=PO,
            negative=("shortage",),
            help="order position in each trim allocation queue",
        ),
        domain_row(
            query,
            "fabric trim-reorder",
            trim_reorder,
            negative=("reorder_needed",),
            help="trim items to reorder against open demand, priced",
        ),
        domain_row(
            query,
            "sewing-line output",
            line_output,
            (KEY, req("from_date"), req("to_date"), num("defect_limit_bp", 500)),
            table=LINE,
            fields=("from_date", "to_date", "defect_limit_bp"),
            negative=("defects_over_limit",),
            help="daily produced and defect rate over a date range",
        ),
        domain_row(
            query,
            "sewing-line roster",
            operator_roster,
            (KEY,),
            table=LINE,
            unless="staffed",
            help="declared headcount versus active roster by grade",
        ),
        domain_row(
            query,
            "sewing-line cover-plan",
            cover_plan,
            (KEY, num("absent")),
            table=LINE,
            fields=("absent",),
            negative=("line_down",),
            help="overtime needed to hold output when operators absent",
        ),
        domain_row(
            write,
            "report export",
            export_report_csv,
            (req("name"), req("path"), AS_OF, num("limit", 50)),
            fields=("name", "path", "limit"),
            date_field="as_of",
            actor=True,
            help="write a report's rows to a 0600 CSV file (audited)",
        ),
        domain_row(
            write,
            "audit export",
            export_audit_csv,
            (req("path"), opt("entity_filter"), num("limit", 500)),
            fields=("path", "limit", "entity_filter"),
            actor=True,
            help="write recent audit rows to a 0600 CSV file (audited)",
        ),
        domain_row(
            query,
            "purchase-order finishing-route",
            finishing_route,
            (KEY,),
            table=PO,
            negative=("out_of_sequence",),
            help="finishing route conformance by style category",
        ),
        domain_row(
            query,
            "purchase-order finishing-rework",
            finishing_rework,
            (KEY,),
            table=PO,
            negative=("high_rework",),
            help="finishing rework loop rate by process",
        ),
        domain_row(
            query,
            "certificate expiry",
            certificate_expiry,
            (AS_OF, num("warn_days", 90)),
            fields=("warn_days",),
            date_field="as_of",
            unless="all_valid",
            help="certificates by days to expiry with warning state",
        ),
        domain_row(
            query,
            "buyer compliance",
            buyer_compliance,
            (KEY, AS_OF),
            table="buyers",
            date_field="as_of",
            negative=("blocked",),
            help="buyer audit readiness: findings, CAPA, certificates",
        ),
        domain_row(
            finance,
            "finance cash-forecast",
            cash_forecast,
            (AS_OF, num("weeks", 8)),
            fields=("weeks",),
            date_field="as_of",
            negative=("overdue_receivables",),
            help="invoice balances and LC milestones due per week",
        ),
        domain_row(
            query,
            "purchase-order wip-value",
            wip_value,
            (KEY,),
            table=PO,
            negative=("rework_present",),
            help="bundle pieces and earned WIP value by stage",
        ),
        domain_row(
            query,
            "planning wip-board",
            wip_board,
            (num("limit", 50),),
            fields=("limit",),
            help="open orders with bundle pieces by stage",
        ),
        domain_row(
            query,
            "fabric supplier-scorecard",
            supplier_scorecard,
            (req("supplier"),),
            fields=("supplier",),
            negative=("quality_risk",),
            help="roll rejection, points and lab tests for one supplier",
        ),
        domain_row(
            query,
            "fabric supplier-board",
            supplier_board,
            negative=("risk_present",),
            help="suppliers ranked by roll rejection rate",
        ),
        domain_row(
            query,
            "fabric inventory-value",
            inventory_value,
            negative=("unpriced_present",),
            help="fabric, trim and remnant stock valued at BOM cost",
        ),
        domain_row(
            query,
            "purchase-order committed-value",
            committed_value,
            (KEY,),
            table=PO,
            negative=("unpriced_present",),
            help="fabric held or issued against the order, valued",
        ),
        domain_row(
            query,
            "shipment documents",
            shipment_documents,
            (KEY,),
            table="shipments",
            negative=("incomplete",),
            help="packing list, final audit, invoice, LC and tracking check",
        ),
        domain_row(
            query,
            "planning buyer-concentration",
            buyer_concentration,
            negative=("concentrated",),
            help="open order value share by buyer with Herfindahl index",
        ),
        domain_row(
            query,
            "style tech-pack-check",
            tech_pack_check,
            (KEY,),
            table="styles",
            negative=("incomplete",),
            help="BOM, bulletin SMV, grading and target-cost completeness",
        ),
    ]
