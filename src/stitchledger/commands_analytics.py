"""Analytics commands: quality, trim-allocation and reorder rows."""

from __future__ import annotations

from stitchledger.cli import Command, opt, req
from stitchledger.commands_common import AS_OF, KEY, adapt, quality, query
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary
from stitchledger.domain_trim import order_trim_position, trim_queue, trim_reorder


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
    ]
