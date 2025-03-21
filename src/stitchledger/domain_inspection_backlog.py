"""Inspection backlog board: open inspections waiting on a verdict.

Inspector workload counts who holds inspections; the backlog counts
what is waiting, by kind, and how long the oldest open inspection
has sat without a result while its order moves toward shipment.
"""

from __future__ import annotations

from datetime import date

from stitchledger.render import BoardResult, Payload
from stitchledger.store import Session, row_int, row_text


def inspection_backlog_board(session: Session, *, as_of: date) -> BoardResult:
    """Open inspections by kind with pending results and oldest age.

    Closed inspections are history; an open inspection with a
    pending result is work the quality room still owes, and one
    open for over a week is named stale rather than merely open.
    """
    backlog_rows = session.fetchall(
        "SELECT kind, COUNT(*) AS open_inspections,"
        " SUM(CASE WHEN result = 'pending' THEN 1 ELSE 0 END) AS pending_results,"
        " SUM(lot_size) AS lot_pieces,"
        " MAX(CAST(julianday(?) - julianday(date(created_at)) AS INTEGER)) AS oldest_days,"
        " SUM(CASE WHEN julianday(?) - julianday(date(created_at)) > 7"
        "     THEN 1 ELSE 0 END) AS stale_inspections"
        " FROM inspections WHERE status = 'open'"
        " GROUP BY kind ORDER BY stale_inspections DESC, kind",
        (as_of.isoformat(), as_of.isoformat()),
    )
    backlog_entries: list[Payload] = []
    total_open = 0
    total_stale = 0
    for backlog_row in backlog_rows:
        open_count = row_int(backlog_row, "open_inspections")
        stale_count = row_int(backlog_row, "stale_inspections")
        total_open += open_count
        total_stale += stale_count
        backlog_entries.append(
            {
                "kind": row_text(backlog_row, "kind"),
                "open_inspections": open_count,
                "pending_results": row_int(backlog_row, "pending_results"),
                "lot_pieces": row_int(backlog_row, "lot_pieces"),
                "oldest_days": row_int(backlog_row, "oldest_days"),
                "stale_inspections": stale_count,
                "state": "stale" if stale_count else "moving",
            }
        )
    return (
        as_of,
        backlog_entries,
        ("backlog_stale" if total_stale else "backlog_moving"),
        {
            "kinds": len(backlog_entries),
            "open_inspections": total_open,
            "stale_inspections": total_stale,
        },
    )
