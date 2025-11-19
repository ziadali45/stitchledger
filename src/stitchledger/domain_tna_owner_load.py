"""TNA owner-load board: critical-path work concentrated by owner.

TNA slippage names late tasks; owner load names the person the
critical path depends on -- open, overdue and blocked tasks per
owner across open orders, so one absence does not stall every
shipment quietly.
"""

from __future__ import annotations

from datetime import date

from stitchledger.boards import declared_board
from stitchledger.render import BoardResult
from stitchledger.store import Session


def tna_owner_load_board(session: Session, *, as_of: date) -> BoardResult:
    """Open TNA tasks, overdue and blocked counts by owner.

    Done tasks are history and stay out; an owner holding over
    forty percent of open tasks, or any blocked task, is named
    loaded rather than left as a single point of failure.
    """
    return declared_board(
        session,
        as_of,
        "SELECT owner, COUNT(*) AS open_tasks,"
        " COUNT(DISTINCT po_id) AS orders,"
        " SUM(CASE WHEN planned_date < ? AND status IN ('pending', 'blocked')"
        "     THEN 1 ELSE 0 END) AS overdue_tasks,"
        " SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked_tasks,"
        " MIN(planned_date) AS next_due"
        " FROM tna_tasks WHERE status IN ('pending', 'blocked')"
        " GROUP BY owner ORDER BY open_tasks DESC, owner",
        (as_of.isoformat(),),
        "owner=owner or 'unassigned';open_tasks=open_tasks;orders=orders;"
        "overdue_tasks=overdue_tasks;blocked_tasks=blocked_tasks;"
        "share_pct=pct_of(open_tasks, total_open_tasks);next_due=next_due;"
        "state='loaded' if open_tasks * 100 > 40 * total_open_tasks"
        " or blocked_tasks else 'balanced'",
        "'owners_loaded' if n_state('loaded') else 'owners_balanced'",
        "owners=len(entries);open_tasks=total('open_tasks');"
        "loaded_owners=n_state('loaded')",
    )
