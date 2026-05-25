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
from stitchledger.bundle import refuse_live_database_path, write_atomic_0600
from stitchledger.insights import run_report
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.spec_types import ROLE_PERMISSIONS
from stitchledger.store import Session

AUDIT_COLUMNS = ("id", "created_at", "actor", "action", "entity", "entity_id", "detail")


def _csv_cell(value: object) -> object:
    """One cell, formula-escaped for spreadsheet readers.

    A text cell starting with ``=``, ``+``, ``-``, ``@``, tab or
    carriage return is a formula to Excel/Sheets, however it was
    meant in the ledger (a buyer named ``=2+5`` is data, not
    arithmetic). Prefixing a single quote keeps it text. Numeric
    cells are untouched: a negative amount is a number, not a
    formula, and quoting it would corrupt the value.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _csv_text(rows: list[Payload], columns: list[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                column: "" if row.get(column) is None else _csv_cell(row.get(column))
                for column in columns
            }
        )
    return buffer.getvalue()


def _columns(rows: list[Payload]) -> list[str]:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    return columns


def _write_export(
    session: Session, path: object, text: str, *, action: str, detail: str, actor: str
) -> Path:
    target = Path(v.require_text(path, "path", max_len=500))
    refuse_live_database_path(session, target, "CSV export")
    write_atomic_0600(target, text)
    with session.transaction():
        session.audit(actor, action, "export", 0, detail)
    return target


def export_report_csv(
    session: Session, *, name: object, path: object, as_of: date, limit: int = 50, actor: str
) -> Payload:
    """Run one declared report and write its rows as CSV."""
    report_name = v.require_text(name, "name", max_len=100)
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 500)
    role = str(require_actor(session, actor, "read")["role"])
    result = run_report(session, report_name, as_of=as_of, limit=cap,
        permissions=ROLE_PERMISSIONS.get(role, frozenset()))
    raw_rows = result["rows"]
    export_report_rows: list[Payload] = (
        [row for row in raw_rows if isinstance(row, dict)] if isinstance(raw_rows, list) else []
    )
    columns = _columns(export_report_rows)
    target = _write_export(session, path,
        _csv_text(export_report_rows, columns),
        action="report.export",
        detail=f"{report_name} rows={len(export_report_rows)}", actor=actor,
    )
    return {"report": report_name,
        "path": str(target),
        "rows": len(export_report_rows),
        "total": result["total"],
        "columns": columns,
        "bytes": target.stat().st_size,
    }


def export_audit_csv(
    session: Session, *, path: object, entity_filter: object = "", limit: int = 500, actor: str
) -> Payload:
    """Write recent audit rows as CSV, oldest first for reading order."""
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 5000)
    entity_name = v.optional_text(entity_filter, "entity_filter", max_len=100)
    fetched = session.fetchall(
        "SELECT id, created_at, actor, action, entity, entity_id, detail"
        " FROM audit_log WHERE (? = '' OR entity = ?)"
        " ORDER BY id DESC LIMIT ?",
        (entity_name, entity_name, cap),
    )
    total = session.scalar_int(
        "SELECT COUNT(*) AS n FROM audit_log WHERE (? = '' OR entity = ?)",
        (entity_name, entity_name),
    )
    export_audit_rows: list[Payload] = [dict(row) for row in reversed(fetched)]
    target = _write_export(session, path,
        _csv_text(export_audit_rows, list(AUDIT_COLUMNS)),
        action="audit.export",
        detail=f"rows={len(export_audit_rows)} entity={entity_name or 'all'}", actor=actor,
    )
    return {"path": str(target),
        "rows": len(export_audit_rows),
        "total": total,
        "columns": list(AUDIT_COLUMNS),
        "entity_filter": entity_name,
        "bytes": target.stat().st_size,
    }
