"""Inspection backlog board: open inspections waiting on a verdict.

Inspector workload counts who holds inspections; the backlog counts
what is waiting, by kind, and how long the oldest open inspection
has sat without a result while its order moves toward shipment.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def inspection_backlog_board(session: Session, *, as_of: date) -> BoardResult:
    """Open inspections by kind with pending results and oldest age.

    Closed inspections are history; an open inspection with a
    pending result is work the quality room still owes, and one
    open for over a week is named stale rather than merely open.
    """
    return declared_board(
        session,
        as_of,
        "SELECT kind, COUNT(*) AS open_inspections,"
        " SUM(CASE WHEN result = 'pending' THEN 1 ELSE 0 END) AS pending_results,"
        " SUM(lot_size) AS lot_pieces,"
        " MAX(CAST(julianday(?) - julianday(date(created_at)) AS INTEGER)) AS oldest_days,"
        " SUM(CASE WHEN julianday(?) - julianday(date(created_at)) > 7"
        "     THEN 1 ELSE 0 END) AS stale_inspections"
        " FROM inspections WHERE status = 'open'"
        " GROUP BY kind ORDER BY stale_inspections DESC, kind",
        (as_of.isoformat(), as_of.isoformat()),
        "kind=kind; open_inspections=open_inspections;"
        " pending_results=pending_results; lot_pieces=lot_pieces;"
        " oldest_days=oldest_days; stale_inspections=stale_inspections;"
        " state='stale' if stale_inspections else 'moving'",
        "'backlog_stale' if total('stale_inspections') else 'backlog_moving'",
        "kinds=len(entries); open_inspections=total('open_inspections');"
        " stale_inspections=total('stale_inspections')",
    )
