"""CSV export of insight reports and the audit trail.

Merchandisers and auditors live in spreadsheets, so any declared
report and the audit trail export to CSV through the standard csv
writer — quoting is the library's job, never string joins — written
atomically at 0600 like every other file the tool produces. Exports
are audited: who took which report out of the system is itself part
of the trail. Column order follows first appearance across rows so
heterogeneous report rows keep every field.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

from stitchledger import validate as v
from stitchledger.bundle import write_atomic_0600
from stitchledger.insights import run_report
from stitchledger.store import Session

AUDIT_COLUMNS = ("id", "created_at", "actor", "action", "entity", "entity_id", "detail")


def _csv_text(rows: list[dict[str, object]], columns: list[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {column: "" if row.get(column) is None else row.get(column) for column in columns}
        )
    return buffer.getvalue()


def _columns(rows: list[dict[str, object]]) -> list[str]:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return columns


def _write_export(
    session: Session, path: object, text: str, *, actor: str, action: str, detail: str
) -> Path:
    target = Path(v.require_text(path, "path", max_len=500))
    write_atomic_0600(target, text)
    with session.transaction():
        session.audit(actor, action, "export", 0, detail)
    return target


def export_report_csv(
    session: Session, *, name: object, path: object, as_of: date, limit: object = 50, actor: str
) -> dict[str, object]:
    """Run one declared report and write its rows as CSV."""
    report_name = v.require_text(name, "name", max_len=100)
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 500)
    result = run_report(session, report_name, as_of=as_of, limit=cap)
    raw_rows = result["rows"]
    rows: list[dict[str, object]] = (
        [row for row in raw_rows if isinstance(row, dict)] if isinstance(raw_rows, list) else []
    )
    columns = _columns(rows)
    target = _write_export(
        session,
        path,
        _csv_text(rows, columns),
        actor=actor,
        action="report.export",
        detail=f"{report_name} rows={len(rows)}",
    )
    return {
        "report": report_name,
        "path": str(target),
        "rows": len(rows),
        "columns": columns,
        "bytes": target.stat().st_size,
    }


def export_audit_csv(
    session: Session, *, path: object, limit: object = 500, entity_filter: object = "", actor: str
) -> dict[str, object]:
    """Write recent audit rows as CSV, oldest first for reading order."""
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 5000)
    entity_name = v.optional_text(entity_filter, "entity_filter", max_len=100)
    fetched = session.fetchall(
        "SELECT id, created_at, actor, action, entity, entity_id, detail"
        " FROM audit_log WHERE (? = '' OR entity = ?)"
        " ORDER BY id DESC LIMIT ?",
        (entity_name, entity_name, cap),
    )
    rows: list[dict[str, object]] = [dict(row) for row in reversed(fetched)]
    target = _write_export(
        session,
        path,
        _csv_text(rows, list(AUDIT_COLUMNS)),
        actor=actor,
        action="audit.export",
        detail=f"rows={len(rows)} entity={entity_name or 'all'}",
    )
    return {
        "path": str(target),
        "rows": len(rows),
        "columns": list(AUDIT_COLUMNS),
        "entity_filter": entity_name,
        "bytes": target.stat().st_size,
    }
