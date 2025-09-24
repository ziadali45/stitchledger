"""Operator efficiency spread board: skill dispersion inside each line.

Skill coverage counts grades present; spread measures how far the
slowest operator sits from the line mean, which is where balancing
loses pieces. Lines whose spread is wide need coaching or
rebalancing, not more headcount.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def operator_spread_board(session: Session, *, as_of: date) -> BoardResult:
    """Efficiency mean, range and spread share by sewing line.

    Inactive operators no longer load the line and stay out; a
    range over thirty points of efficiency is named dispersed
    rather than averaged away in the line figure.
    """
    spread_rows = session.fetchall(
        "SELECT sl.code AS line, COUNT(*) AS operators,"
        " MIN(lo.efficiency_bp) AS min_bp, MAX(lo.efficiency_bp) AS max_bp,"
        " CAST(AVG(lo.efficiency_bp) AS INTEGER) AS mean_bp,"
        " SUM(CASE WHEN lo.efficiency_bp < 6000 THEN 1 ELSE 0 END) AS below_sixty"
        " FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE lo.status = 'active' AND sl.status = 'active'"
        " GROUP BY sl.code ORDER BY line",
        (),
    )
    spread_entries: list[Payload] = []
    dispersed = 0
    for spread_row in spread_rows:
        min_bp = row_int(spread_row, "min_bp")
        max_bp = row_int(spread_row, "max_bp")
        mean_bp = row_int(spread_row, "mean_bp")
        range_bp = max_bp - min_bp
        state = "dispersed" if range_bp > 3000 else "tight"
        dispersed += state == "dispersed"
        spread_entries.append(
            {
                "line": row_text(spread_row, "line"),
                "operators": row_int(spread_row, "operators"),
                "min_efficiency_bp": min_bp,
                "max_efficiency_bp": max_bp,
                "mean_efficiency_bp": mean_bp,
                "range_bp": range_bp,
                "spread_pct_of_mean": v.quantize(Decimal(range_bp) * 100 / mean_bp)
                if mean_bp
                else None,
                "below_sixty": row_int(spread_row, "below_sixty"),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        spread_entries,
        "spread_dispersed" if dispersed else "spread_tight",
        lines=len(spread_entries),
        dispersed_lines=dispersed,
    )
