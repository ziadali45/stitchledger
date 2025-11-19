"""Operator efficiency spread board: skill dispersion inside each line.

Skill coverage counts grades present; spread measures how far the
slowest operator sits from the line mean, which is where balancing
loses pieces. Lines whose spread is wide need coaching or
rebalancing, not more headcount.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def operator_spread_board(session: Session, *, as_of: date) -> BoardResult:
    """Efficiency mean, range and spread share by sewing line.

    Inactive operators no longer load the line and stay out; a
    range over thirty points of efficiency is named dispersed
    rather than averaged away in the line figure.
    """
    return declared_board(
        session,
        as_of,
        "SELECT sl.code AS line, COUNT(*) AS operators,"
        " MIN(lo.efficiency_bp) AS min_bp, MAX(lo.efficiency_bp) AS max_bp,"
        " CAST(AVG(lo.efficiency_bp) AS INTEGER) AS mean_bp,"
        " SUM(CASE WHEN lo.efficiency_bp < 6000 THEN 1 ELSE 0 END) AS below_sixty"
        " FROM line_operators lo JOIN sewing_lines sl ON sl.id = lo.line_id"
        " WHERE lo.status = 'active' AND sl.status = 'active'"
        " GROUP BY sl.code ORDER BY line",
        (),
        "line=line;operators=operators;min_efficiency_bp=min_bp;"
        "max_efficiency_bp=max_bp;mean_efficiency_bp=mean_bp;"
        "range_bp=max_bp - min_bp;"
        "spread_pct_of_mean=pct_of(range_bp, mean_bp) if mean_bp else None;"
        "below_sixty=below_sixty;"
        "state='dispersed' if range_bp > 3000 else 'tight'",
        "'spread_dispersed' if n_state('dispersed') else 'spread_tight'",
        "lines=len(entries);dispersed_lines=n_state('dispersed')",
    )
