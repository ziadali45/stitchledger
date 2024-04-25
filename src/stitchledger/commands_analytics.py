"""Analytics commands: rework, yield and defect-profile rows."""

from __future__ import annotations

from stitchledger.cli import Command, opt
from stitchledger.commands_common import AS_OF, KEY, adapt, quality
from stitchledger.domain_rework import defect_profile, first_pass, rework_summary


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
    ]
