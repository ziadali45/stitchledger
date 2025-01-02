"""Finishing route conformance by garment category.

Finishing is a sequence, not a pile of independent processes: pieces
cannot be packed before they are washed, or tagged before they are
pressed, without someone skipping a step or double-counting. Each
style category declares its route; this module compares done
quantities along that route for one order and names every place a
later process claims more pieces than an earlier one finished. The
rework view prices how much finishing work loops back per process.
"""

from __future__ import annotations

from decimal import Decimal

from stitchledger import validate as v
from stitchledger.records import get_record
from stitchledger.render import Payload
from stitchledger.specs import entity
from stitchledger.store import Session, row_int

# Declared finishing routes per style category, in sequence order.
ROUTES: dict[str, tuple[str, ...]] = {
    "knit_top": ("wash", "iron", "fold", "tag", "pack"),
    "woven_top": ("wash", "press", "fold", "tag", "pack"),
    "bottom": ("wash", "press", "fold", "tag", "pack"),
    "dress": ("wash", "iron", "press", "tag", "pack"),
    "outerwear": ("press", "fold", "tag", "pack"),
    "underwear": ("wash", "fold", "tag", "pack"),
    "uniform": ("wash", "press", "fold", "tag", "pack"),
}


def _process_totals(session: Session, po_id: int) -> dict[str, dict[str, int]]:
    _process_totals_rows = session.fetchall(
        "SELECT process, status, COALESCE(SUM(quantity), 0) AS quantity,"
        " COALESCE(SUM(defects), 0) AS defects FROM finishing_entries"
        " WHERE po_id = ? GROUP BY process, status",
        (po_id,),
    )
    totals: dict[str, dict[str, int]] = {}
    for row in _process_totals_rows:
        process = totals.setdefault(
            str(row["process"]), {"done": 0, "open": 0, "rework": 0, "defects": 0}
        )
        status = str(row["status"])
        if status in process:
            process[status] += row_int(row, "quantity")
        process["defects"] += row_int(row, "defects")
    return totals


def finishing_route(session: Session, po_id: int) -> Payload:
    """Route conformance: done quantities must not rise along the route."""
    finishing_route_order = get_record(session, entity("purchase-order"), po_id)
    style = session.fetchone(
        "SELECT code, category FROM styles WHERE id = ?",
        (row_int(finishing_route_order, "style_id"),),
    )
    category = str(style["category"]) if style else ""
    route = ROUTES.get(category, ("wash", "iron", "fold", "tag", "pack"))
    finishing_route_quantity = row_int(finishing_route_order, "quantity")
    totals = _process_totals(session, po_id)
    steps: list[Payload] = []
    violations: list[Payload] = []
    previous_process = ""
    previous_done: int | None = None
    for process in route:
        done = totals.get(process, {}).get("done", 0)
        steps.append(
            {
                "process": process,
                "done": done,
                "open": totals.get(process, {}).get("open", 0),
                "rework": totals.get(process, {}).get("rework", 0),
                "defects": totals.get(process, {}).get("defects", 0),
                "complete_pct": v.percent_text(done, finishing_route_quantity),
                "complete": done >= finishing_route_quantity,
            }
        )
        if previous_done is not None and done > previous_done:
            violations.append(
                {
                    "process": process,
                    "done": done,
                    "previous_process": previous_process,
                    "previous_done": previous_done,
                    "excess": done - previous_done,
                }
            )
        previous_process = process
        previous_done = done
    off_route = sorted(set(totals) - set(route))
    started = any(step["done"] or step["open"] or step["rework"] for step in steps)
    complete = all(bool(step["complete"]) for step in steps)
    if violations:
        finishing_route_verdict = "out_of_sequence"
    elif complete:
        finishing_route_verdict = "route_complete"
    elif started:
        finishing_route_verdict = "in_progress"
    else:
        finishing_route_verdict = "not_started"
    return {
        "purchase_order": finishing_route_order["code"],
        "style": style["code"] if style else "",
        "category": category,
        "route": list(route),
        "quantity": finishing_route_quantity,
        "steps": steps,
        "violations": violations,
        "off_route_processes": off_route,
        "verdict": finishing_route_verdict,
    }


def finishing_rework(session: Session, po_id: int) -> Payload:
    """Share of finishing work looping back, per process and overall."""
    finishing_rework_order = get_record(session, entity("purchase-order"), po_id)
    totals = _process_totals(session, po_id)
    finishing_rework_rows: list[Payload] = []
    total_work = total_rework = total_defects = 0
    for process in sorted(totals):
        finishing_rework_entry = totals[process]
        work = (
            finishing_rework_entry["done"]
            + finishing_rework_entry["open"]
            + finishing_rework_entry["rework"]
        )
        total_work += work
        total_rework += finishing_rework_entry["rework"]
        total_defects += finishing_rework_entry["defects"]
        finishing_rework_rows.append(
            {
                "process": process,
                "work_pieces": work,
                "rework_pieces": finishing_rework_entry["rework"],
                "rework_rate_pct": v.percent_text(finishing_rework_entry["rework"], work),
                "defects": finishing_rework_entry["defects"],
            }
        )
    finishing_rework_rate = (
        Decimal(total_rework * 100) / Decimal(total_work) if total_work else Decimal(0)
    )
    return {
        "purchase_order": finishing_rework_order["code"],
        "work_pieces": total_work,
        "rework_pieces": total_rework,
        "rework_rate_pct": v.percent_text(total_rework, total_work),
        "defects": total_defects,
        "by_process": finishing_rework_rows,
        "verdict": "high_rework"
        if finishing_rework_rate > 5
        else "normal"
        if total_work
        else "no_finishing",
    }
