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
from stitchledger.atomic_files import refuse_live_database_path, write_atomic_0600
from stitchledger.insights import run_report
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.spec_types import ROLE_PERMISSIONS
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import Session
from stitchledger.store_audit import audit_filter

AUDIT_COLUMNS = (
    "id",
    "created_at",
    "actor",
    "action",
    "entity",
    "entity_id",
    "detail",
    "prev_hash",
    "entry_hash",
)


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
    session: Session,
    *,
    path: object,
    entity_filter: object = "",
    limit: int = 500,
    actor_filter: object = "",
    action: object = "",
    entity_id: int | None = None,
    since: object = "",
    until: object = "",
    offset: int = 0,
    actor: str,
) -> Payload:
    """Write audit rows as CSV, oldest first for reading order.

    The filter set is the audit-list set (actor, entity, action,
    entity id, since/until) plus limit/offset paging over the
    newest-first order, through the one shared ``audit_filter``
    fragment, and the hash columns ride along so an exported
    segment can be chain-checked outside the database. Legacy
    pre-chain rows export with empty hashes, exactly as stored.
    """
    cap = v.require_range(v.parse_int(limit, "limit"), "limit", 1, 5000)
    page_offset = v.require_range(v.parse_int(offset, "offset"), "offset", 0, 1_000_000)
    entity_name = v.optional_text(entity_filter, "entity_filter", max_len=100)
    actor_name = v.optional_text(actor_filter, "actor_filter", max_len=100)
    action_name = v.optional_text(action, "action", max_len=100)
    since_text = v.optional_text(since, "since", max_len=20)
    until_text = v.optional_text(until, "until", max_len=20)
    entity_ref = (
        None
        if entity_id is None
        else v.require_range(v.parse_int(entity_id, "entity_id"), "entity_id", 0, 10**15)
    )
    where, params = audit_filter(
        actor=actor_name,
        entity=entity_name,
        action=action_name,
        entity_id=entity_ref,
        since=since_text,
        until=until_text,
    )
    fetched = session.fetchall(
        declared_sql(
            "SELECT id, created_at, actor, action, entity, entity_id, detail,"
            " prev_hash, entry_hash FROM audit_log",
            where,
            " ORDER BY id DESC LIMIT ? OFFSET ?",
        ),
        (*params, cap, page_offset),
    )
    total = session.scalar_int(
        declared_sql("SELECT COUNT(*) AS n FROM audit_log", where),
        params,
    )
    export_audit_rows: list[Payload] = [dict(row) for row in reversed(fetched)]
    # The export's own audit detail states the filters actually
    # used, appending only the ones set so an unfiltered export
    # keeps its historical detail shape.
    detail_parts = [f"rows={len(export_audit_rows)}", f"entity={entity_name or 'all'}"]
    for label, value in (
        ("actor", actor_name),
        ("action", action_name),
        ("entity_id", entity_ref),
        ("since", since_text),
        ("until", until_text),
        ("offset", page_offset or ""),
    ):
        if value != "" and value is not None:
            detail_parts.append(f"{label}={value}")
    target = _write_export(session, path,
        _csv_text(export_audit_rows, list(AUDIT_COLUMNS)),
        action="audit.export",
        detail=" ".join(detail_parts), actor=actor,
    )
    return {"path": str(target),
        "rows": len(export_audit_rows),
        "total": total,
        "columns": list(AUDIT_COLUMNS),
        "entity_filter": entity_name,
        "actor_filter": actor_name,
        "action": action_name,
        "entity_id": entity_ref,
        "since": since_text,
        "until": until_text,
        "offset": page_offset,
        "bytes": target.stat().st_size,
    }
