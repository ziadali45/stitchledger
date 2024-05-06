"""Analytics commands: quality, trim-allocation and reorder rows."""

from __future__ import annotations

from stitchledger.cli import Command, num, opt, req
from stitchledger.commands_common import AS_OF, KEY, adapt, finance, quality, query, write
from stitchledger.domain_assurance import buyer_compliance, cash_forecast, certificate_expiry
from stitchledger.domain_export import export_audit_csv, export_report_csv
from stitchledger.domain_people import cover_plan, line_output, operator_roster
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_route import finishing_rework, finishing_route
from stitchledger.domain_trim import order_trim_position, trim_queue, trim_reorder
from stitchledger.domain_wip import wip_board, wip_value


def analytics_commands() -> list[Command]:
    return [
        quality(
            "quality rework-summary",
            adapt(
                rework_summary,
                date_field="as_of",
                negative=lambda r: r["verdict"] == "aged_backlog",
            ),
            (AS_OF,),
            help="open rework aged into buckets with scrap share",
        ),
        quality(
            "quality first-pass",
            adapt(first_pass, fields=("kind",)),
            (opt("kind"),),
            help="accepted-lot yield and defects per hundred by kind",
        ),
        quality(
            "purchase-order defect-profile",
            adapt(
                defect_profile,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "critical_present",
            ),
            (KEY,),
            help="order defects by category and severity, top codes",
        ),
        query(
            "fabric trim-queue",
            adapt(trim_queue, fields=("item_code",), negative=lambda r: r["verdict"] == "shortage"),
            (req("item_code"),),
            help="allocate trim stock to open orders by ship date",
        ),
        query(
            "purchase-order trim-position",
            adapt(
                order_trim_position,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "shortage",
            ),
            (KEY,),
            help="order position in each trim allocation queue",
        ),
        query(
            "fabric trim-reorder",
            adapt(trim_reorder, negative=lambda r: r["verdict"] == "reorder_needed"),
            help="trim items to reorder against open demand, priced",
        ),
        query(
            "sewing-line output",
            adapt(
                line_output,
                table="sewing_lines",
                fields=("from_date", "to_date", "defect_limit_bp"),
                negative=lambda r: r["verdict"] == "defects_over_limit",
            ),
            (KEY, req("from_date"), req("to_date"), num("defect_limit_bp", 500)),
            help="daily produced and defect rate over a date range",
        ),
        query(
            "sewing-line roster",
            adapt(
                operator_roster, table="sewing_lines", negative=lambda r: r["verdict"] != "staffed"
            ),
            (KEY,),
            help="declared headcount versus active roster by grade",
        ),
        query(
            "sewing-line cover-plan",
            adapt(
                cover_plan,
                table="sewing_lines",
                fields=("absent",),
                negative=lambda r: r["verdict"] == "line_down",
            ),
            (KEY, num("absent")),
            help="overtime needed to hold output when operators absent",
        ),
        write(
            "report export",
            adapt(
                export_report_csv, fields=("name", "path", "limit"), date_field="as_of", actor=True
            ),
            (req("name"), req("path"), AS_OF, num("limit", 50)),
            help="write a report's rows to a 0600 CSV file (audited)",
        ),
        write(
            "audit export",
            adapt(export_audit_csv, fields=("path", "limit", "entity_filter"), actor=True),
            (req("path"), opt("entity_filter"), num("limit", 500)),
            help="write recent audit rows to a 0600 CSV file (audited)",
        ),
        query(
            "purchase-order finishing-route",
            adapt(
                finishing_route,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "out_of_sequence",
            ),
            (KEY,),
            help="finishing route conformance by style category",
        ),
        query(
            "purchase-order finishing-rework",
            adapt(
                finishing_rework,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "high_rework",
            ),
            (KEY,),
            help="finishing rework loop rate by process",
        ),
        query(
            "certificate expiry",
            adapt(
                certificate_expiry,
                fields=("warn_days",),
                date_field="as_of",
                negative=lambda r: r["verdict"] != "all_valid",
            ),
            (AS_OF, num("warn_days", 90)),
            help="certificates by days to expiry with warning state",
        ),
        query(
            "buyer compliance",
            adapt(
                buyer_compliance,
                table="buyers",
                date_field="as_of",
                negative=lambda r: r["verdict"] == "blocked",
            ),
            (KEY, AS_OF),
            help="buyer audit readiness: findings, CAPA, certificates",
        ),
        finance(
            "finance cash-forecast",
            adapt(
                cash_forecast,
                fields=("weeks",),
                date_field="as_of",
                negative=lambda r: r["verdict"] == "overdue_receivables",
            ),
            (AS_OF, num("weeks", 8)),
            help="invoice balances and LC milestones due per week",
        ),
        query(
            "purchase-order wip-value",
            adapt(
                wip_value,
                table="purchase_orders",
                negative=lambda r: r["verdict"] == "rework_present",
            ),
            (KEY,),
            help="bundle pieces and earned WIP value by stage",
        ),
        query(
            "planning wip-board",
            adapt(wip_board, fields=("limit",)),
            (num("limit", 50),),
            help="open orders with bundle pieces by stage",
        ),
    ]
