"""TNA owner-load board: critical-path work concentrated by owner.

TNA slippage names late tasks; owner load names the person the
critical path depends on -- open, overdue and blocked tasks per
owner across open orders, so one absence does not stall every
shipment quietly.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from stitchledger import validate as v
from stitchledger.render import BoardResult, Payload, board_payload
from stitchledger.store import Session, row_int, row_text


def tna_owner_load_board(session: Session, *, as_of: date) -> BoardResult:
    """Open TNA tasks, overdue and blocked counts by owner.

    Done tasks are history and stay out; an owner holding over
    forty percent of open tasks, or any blocked task, is named
    loaded rather than left as a single point of failure.
    """
    load_rows = session.fetchall(
        "SELECT owner, COUNT(*) AS open_tasks,"
        " COUNT(DISTINCT po_id) AS orders,"
        " SUM(CASE WHEN planned_date < ? AND status IN ('pending', 'blocked')"
        "     THEN 1 ELSE 0 END) AS overdue_tasks,"
        " SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
        " MIN(planned_date) AS next_due"
        " FROM tna_tasks WHERE status IN ('pending', 'blocked')"
        " GROUP BY owner ORDER BY open_tasks DESC, owner",
        (as_of.isoformat(),),
    )
    total_open = sum(row_int(load_row, "open_tasks") for load_row in load_rows)
    load_entries: list[Payload] = []
    loaded = 0
    for load_row in load_rows:
        open_tasks = row_int(load_row, "open_tasks")
        blocked = row_int(load_row, "blocked_tasks")
        share = Decimal(open_tasks) * 100 / total_open if total_open else Decimal(0)
        state = "loaded" if share > 40 or blocked else "balanced"
        loaded += state == "loaded"
        load_entries.append(
            {
                "owner": row_text(load_row, "owner") or "unassigned",
                "open_tasks": open_tasks,
                "orders": row_int(load_row, "orders"),
                "overdue_tasks": row_int(load_row, "overdue_tasks"),
                "blocked_tasks": blocked,
                "share_pct": v.quantize(share),
                "next_due": row_text(load_row, "next_due"),
                "state": state,
            }
        )
    return board_payload(
        as_of,
        load_entries,
        "owners_loaded" if loaded else "owners_balanced",
        owners=len(load_entries),
        open_tasks=total_open,
        loaded_owners=loaded,
    )
