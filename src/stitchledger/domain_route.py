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


def _pct(part: int, whole: int) -> str:
    if whole <= 0:
        return "0.00"
    return str(v.quantize(Decimal(part * 100) / Decimal(whole)))


def _process_totals(session: Session, po_id: int) -> dict[str, dict[str, int]]:
    rows = session.fetchall(
        "SELECT process, status, COALESCE(SUM(quantity), 0) AS quantity,"
        " COALESCE(SUM(defects), 0) AS defects FROM finishing_entries"
        " WHERE po_id = ? GROUP BY process, status",
        (po_id,),
    )
    totals: dict[str, dict[str, int]] = {}
    for row in rows:
        process = totals.setdefault(
            str(row["process"]), {"done": 0, "open": 0, "rework": 0, "defects": 0}
        )
        status = str(row["status"])
        if status in process:
            process[status] += row_int(row, "quantity")
        process["defects"] += row_int(row, "defects")
    return totals


def finishing_route(session: Session, po_id: int) -> dict[str, object]:
    """Route conformance: done quantities must not rise along the route."""
    po = get_record(session, entity("purchase-order"), po_id)
    style = session.fetchone(
        "SELECT code, category FROM styles WHERE id = ?", (row_int(po, "style_id"),)
    )
    category = str(style["category"]) if style else ""
    route = ROUTES.get(category, ("wash", "iron", "fold", "tag", "pack"))
    quantity = row_int(po, "quantity")
    totals = _process_totals(session, po_id)
    steps: list[dict[str, object]] = []
    violations: list[dict[str, object]] = []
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
                "complete_pct": _pct(done, quantity),
                "complete": done >= quantity,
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
        verdict = "out_of_sequence"
    elif complete:
        verdict = "route_complete"
    elif started:
        verdict = "in_progress"
    else:
        verdict = "not_started"
    return {
        "purchase_order": po["code"],
        "style": style["code"] if style else "",
        "category": category,
        "route": list(route),
        "quantity": quantity,
        "steps": steps,
        "violations": violations,
        "off_route_processes": off_route,
        "verdict": verdict,
    }


def finishing_rework(session: Session, po_id: int) -> dict[str, object]:
    """Share of finishing work looping back, per process and overall."""
    po = get_record(session, entity("purchase-order"), po_id)
    totals = _process_totals(session, po_id)
    rows: list[dict[str, object]] = []
    total_work = total_rework = total_defects = 0
    for process in sorted(totals):
        entry = totals[process]
        work = entry["done"] + entry["open"] + entry["rework"]
        total_work += work
        total_rework += entry["rework"]
        total_defects += entry["defects"]
        rows.append(
            {
                "process": process,
                "work_pieces": work,
                "rework_pieces": entry["rework"],
                "rework_rate_pct": _pct(entry["rework"], work),
                "defects": entry["defects"],
            }
        )
    rate = Decimal(total_rework * 100) / Decimal(total_work) if total_work else Decimal(0)
    return {
        "purchase_order": po["code"],
        "work_pieces": total_work,
        "rework_pieces": total_rework,
        "rework_rate_pct": _pct(total_rework, total_work),
        "defects": total_defects,
        "by_process": rows,
        "verdict": "high_rework" if rate > 5 else "normal" if total_work else "no_finishing",
    }
