"""Schema-versioned bundle export/import with a JSON Schema contract.

Exports carry a contract stamp (SHA-256 of the canonical tables payload).
Imports validate the contract with jsonschema before applying any row,
refuse privileged-actor rows and caller-supplied audit history, apply each
row under a savepoint with full field validation (row ids are preserved
so foreign keys survive a restore; a clashing or invalid id is a
per-row refusal, never a wholesale failure), and report per-row
refusals as a partial result instead of failing silently or wholesale.
Check is a true simulation of that same apply path staged inside one
transaction that always rolls back: its predicted per-row outcome is
the import outcome, with the data-quality violation delta the staged
rows would have caused, and nothing is written.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Callable
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import jsonschema

from stitchledger.errors import StitchError, fail, refuse, refused, unusable
from stitchledger.pipeline_watches import DQ_KINDS, PIPELINE_WATCHES
from stitchledger.records import coerce
from stitchledger.spec_types import PRIVILEGED_ROLES, Entity
from stitchledger.specs import BY_TABLE, ENTITIES
from stitchledger.sql_fragments import table_sql
from stitchledger.store import Session, now_iso

BUNDLE_FORMAT = "stitchledger.bundle"
BUNDLE_VERSION = 1
EXPORT_TABLES: tuple[str, ...] = tuple(entity.table for entity in ENTITIES)

CONTRACT_SCHEMA: dict[str, object] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Stitchledger bundle contract",
    "type": "object",
    "required": ["format", "version", "exported_at", "tables", "stamp"],
    "additionalProperties": False,
    "properties": {
        "format": {"const": BUNDLE_FORMAT},
        "version": {"const": BUNDLE_VERSION},
        "exported_at": {"type": "string", "minLength": 1},
        "stamp": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "tables": { "type": "object",
            "additionalProperties": {"type": "array", "items": {"type": "object"}},
        },
    },
}


def _stamp(tables: dict[str, object]) -> str:
    canonical = json.dumps(tables, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def contract_schema() -> dict[str, object]:
    return {"schema": CONTRACT_SCHEMA, "format": BUNDLE_FORMAT, "version": BUNDLE_VERSION}


def build_bundle(session: Session) -> dict[str, object]:
    tables: dict[str, object] = {}
    for table in EXPORT_TABLES:
        tables[table] = session.fetchall(table_sql("SELECT * FROM {table} ORDER BY id", table))
    return {"format": BUNDLE_FORMAT, "version": BUNDLE_VERSION,
        "exported_at": now_iso(),
        "tables": tables,
        "stamp": _stamp(tables),
    }


def refuse_live_database_path(session: Session, path: Path, what: str) -> None:
    """Refuse a file output aimed at the live database or its sidecars.

    A backup, bundle or CSV written over the database file (or its
    ``-wal``/``-shm``) destroys the ledger it was meant to copy.
    Paths compare resolved, so a symlink or ``..`` spelling of the
    database is caught; an existing hard link is caught by inode.
    """
    live = session.path.resolve()
    target = path.resolve()
    sidecars = {Path(str(live) + suffix) for suffix in ("-wal", "-shm")}
    if target == live or target in sidecars:
        fail("output_is_database",
            f"{what} path {path} is the live database or its wal/shm sidecar",
            path=str(path),
        )
    if path.exists() and live.exists() and os.path.samefile(path, live):
        fail("output_is_database", f"{what} path {path} is a hard link to the live database",
            path=str(path),
        )


def atomic_private_file(
    path: Path, produce: Callable[[Path], None], *, fsync: bool = False
) -> None:
    """Write ``path`` atomically at 0600; ``produce`` fills the temp file.

    The one home for every private file the tool emits — bundle and
    CSV exports, database backups, the restore swap. The temp file
    is created in the destination directory at 0600 before any
    content exists, so no copy of the ledger ever sits at
    default-umask permissions, and ``os.replace`` swaps it in whole:
    a reader never sees a half-written file, and a failed write
    leaves the previous file untouched. ``produce`` receives the
    temp path because the producers genuinely differ (in-memory
    text or bytes, a streaming copy, SQLite's backup API writing
    the file itself) while creation mode, replace, post-replace
    chmod and temp cleanup do not. ``fsync`` is declared per
    caller: database-bearing files flush before the swap so a
    crash cannot install a hollow database, while text exports are
    reproducible from the ledger and skip it. Refusing the live
    database and auditing stay with callers — restore legitimately
    targets the live database, and each caller audits its own
    action after the write lands.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".stitchledger-")
    tmp = Path(tmp_name)
    replaced = False
    try:
        # mkstemp already creates 0600; fchmod states the invariant
        # rather than relying on that detail, before produce writes
        # a single byte. Producers reopen the temp path, which
        # truncates it in place and keeps the mode.
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
        produce(tmp)
        if fsync:
            flush_fd = os.open(tmp, os.O_RDONLY)
            try:
                os.fsync(flush_fd)
            finally:
                os.close(flush_fd)
        os.replace(tmp, path)
        replaced = True
        # Restated after the swap so no producer can widen the
        # destination mode, whatever it did to the temp file.
        os.chmod(path, 0o600)
    finally:
        # The temp file never outlives the write, success or failure:
        # a stranded .stitchledger-* copy is a second, unaudited
        # copy of whatever was being written.
        if not replaced and tmp.exists():
            tmp.unlink()


def write_atomic_0600(path: Path, text: str) -> None:
    """Text variant: UTF-8 content already in memory (bundle, CSV)."""

    def produce(tmp: Path) -> None:
        tmp.write_text(text, encoding="utf-8")

    atomic_private_file(path, produce)


def write_atomic_bytes_0600(path: Path, data: bytes) -> None:
    """Bytes variant: binary content already in memory."""

    def produce(tmp: Path) -> None:
        tmp.write_bytes(data)

    atomic_private_file(path, produce)


def copy_atomic_0600(
    source: Path,
    path: Path,
    *,
    copier: Callable[[Path, Path], object] = shutil.copyfile,
    fsync: bool = False,
) -> None:
    """Copy variant: stream ``source`` in without loading it whole.

    The copier truncates the pre-created 0600 temp in place, so the
    copy is private from its first byte and the source's mode is
    never inherited. ``copier`` is declared by the caller so the
    one place a database file is copied byte-for-byte names its
    mechanism at the call site.
    """

    def produce(tmp: Path) -> None:
        copier(source, tmp)

    atomic_private_file(path, produce, fsync=fsync)


def export_bundle(session: Session, path: Path, *, actor: str) -> dict[str, object]:
    refuse_live_database_path(session, path, "bundle export")
    # One read snapshot across every table: without the transaction
    # a concurrent commit between tables exports a factory that
    # never existed (an order without its lines, a roll without
    # its reservation). The file write stays outside the lock.
    with session.transaction():
        bundle = build_bundle(session)
    write_atomic_0600(path, json.dumps(bundle, indent=2, sort_keys=True, default=str) + "\n")
    tables = bundle["tables"]
    if not isinstance(tables, dict):
        fail("bundle_shape", "bundle tables must be an object")
    counts = {
        name: len(export_bundle_rows) if isinstance(export_bundle_rows, list) else 0
        for name, export_bundle_rows in tables.items()
    }
    with session.transaction():
        session.audit(actor, "bundle.export", "bundle", 0, str(path))
    return {"path": str(path),
        "format": BUNDLE_FORMAT,
        "version": BUNDLE_VERSION,
        "stamp": bundle["stamp"],
        "rows": sum(counts.values()),
        "tables": counts,
    }


def load_bundle(path: Path) -> dict[str, object]:
    if not path.exists():
        fail("bundle_missing", f"bundle {path} does not exist", path=str(path))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise unusable("bundle_unreadable", f"bundle is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        fail("bundle_contract_mismatch", "bundle root must be an object")
    return data


def _validate_contract(data: dict[str, object]) -> dict[str, object]:
    """Contract schema and stamp; the tables payload, or a refusal."""
    try:
        jsonschema.validate(data, CONTRACT_SCHEMA)
    except jsonschema.ValidationError as exc:
        raise refused(
            "bundle_contract_mismatch", f"bundle fails contract schema: {exc.message}"
        ) from exc
    tables = data["tables"]
    if not isinstance(tables, dict):
        refuse("bundle_contract_mismatch", "bundle tables must be an object")
    if _stamp(tables) != data["stamp"]:
        refuse("bundle_contract_mismatch", "bundle stamp does not match tables payload")
    return tables


def _created_at(entity: Entity, raw_row: dict[str, object]) -> str:
    """The row's creation stamp, validated as an ISO datetime.

    Export writes ``YYYY-MM-DDTHH:MM:SSZ``; import accepts any ISO
    datetime with an offset and normalises it to that UTC shape. A
    missing stamp is stamped at import (hand-built bundles), but a
    present null, non-text or unparseable stamp refuses the row
    instead of landing verbatim in the ledger.
    """
    if "created_at" not in raw_row:
        return now_iso()
    value = raw_row["created_at"]
    if not isinstance(value, str) or "T" not in value:
        refuse("bundle_bad_created_at",
            f"{entity.name} created_at {value!r} is not an ISO datetime",
            field="created_at",
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        refuse("bundle_bad_created_at",
            f"{entity.name} created_at {value!r} is not an ISO datetime",
            field="created_at",
        )
    if parsed.tzinfo is None:
        refuse("bundle_bad_created_at", f"{entity.name} created_at {value!r} carries no UTC offset",
            field="created_at",
        )
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_fields(entity: Entity, raw_row: dict[str, object]) -> dict[str, object]:
    """Declared fields of one bundle row, refusing silent drops.

    An unknown key or a null value is a per-row refusal, never a
    quietly skipped field: the sender believes that data landed.
    The one legitimate null is a field whose declared default is
    None (an unset optional reference, an amendment's unused new
    quantity): export writes null for exactly that state, and
    omitting it here restores the same NULL column.
    """
    allowed = set(entity.field_names) | {"id"}
    if entity.has_created_at:
        allowed.add("created_at")
    unknown = sorted(set(raw_row) - allowed)
    if unknown:
        refuse("bundle_unknown_field",
            f"{entity.name} row carries unknown field(s): {', '.join(unknown)}",
            field=unknown[0],
        )
    fields: dict[str, object] = {}
    for name, value in raw_row.items():
        if name in ("id", "created_at"):
            continue
        spec_field = entity.field(name)
        if value is None:
            if spec_field is not None and not spec_field.required and spec_field.default is None:
                continue
            refuse("bundle_null_field",
                f"{entity.name} {name} is null in the bundle row",
                field=name,
            )
        fields[name] = value
    return fields


def _apply_bundle(
    session: Session, tables: dict[str, object]
) -> tuple[int, list[dict[str, object]], list[dict[str, object]]]:
    """Apply every bundle row; the one path import and check share.

    Entities apply in registry (foreign-key) order, never bundle
    order, and each row runs under its own transaction/savepoint:
    coercion and reference resolution read rows staged by earlier
    rows, a duplicate id or code (against the database or an
    earlier bundle row) refuses that row alone, and a refused row
    never blocks the rows after it. Returns the applied count, the
    refusal entries, and the per-row outcome in apply order.
    """
    applied = 0
    refusals: list[dict[str, object]] = []
    outcomes: list[dict[str, object]] = []

    def refused_row(table: str, index: int, entry: dict[str, object]) -> None:
        refusals.append(entry)
        outcomes.append(
            {"table": table, "index": index, "outcome": "refused", "code": entry["code"]}
        )

    for entity in ENTITIES:
        rows = tables.get(entity.table, [])
        if not isinstance(rows, list):
            refusals.append({"table": entity.table, "code": "bundle_bad_table"})
            outcomes.append(
                {"table": entity.table, "outcome": "refused", "code": "bundle_bad_table"}
            )
            continue
        for index, raw_row in enumerate(rows):
            if not isinstance(raw_row, dict):
                refused_row(
                    entity.table,
                    index,
                    {"table": entity.table, "index": index, "code": "bundle_bad_row"},
                )
                continue
            if entity.table == "actors" and raw_row.get("role") in PRIVILEGED_ROLES:
                refused_row(
                    entity.table,
                    index,
                    {
                        "table": entity.table,
                        "index": index,
                        "code": "bundle_privileged_actor",
                        "key": raw_row.get("code"),
                    },
                )
                continue
            try:
                with session.transaction():
                    values = coerce(session, entity, _row_fields(entity, raw_row))
                    if "id" in raw_row:
                        row_id = raw_row["id"]
                        if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id < 1:
                            refuse("bundle_bad_id", f"row id {row_id!r} is not a positive integer")
                        values = {"id": row_id, **values}
                    if entity.has_created_at:
                        values["created_at"] = _created_at(entity, raw_row)
                    session.insert(entity.table, values, action="bundle.import", audit=False)
                applied += 1
                outcomes.append({"table": entity.table, "index": index, "outcome": "applied"})
            except StitchError as exc:
                refused_row(
                    entity.table,
                    index,
                    {
                        "table": entity.table,
                        "index": index,
                        "code": exc.code,
                        "message": exc.message,
                    },
                )
    for table, raw_rows in tables.items():
        if table == "audit_log":
            code = "bundle_audit_history"
        elif table not in BY_TABLE:
            code = "bundle_unknown_table"
        else:
            continue
        count = len(raw_rows) if isinstance(raw_rows, list) else 0
        refusals.append({"table": table, "code": code, "rows": count})
        outcomes.extend(
            {"table": table, "index": index, "outcome": "refused", "code": code}
            for index in range(count)
        )
    return applied, refusals, outcomes


def _refusal_totals(applied: int, refusals: list[dict[str, object]]) -> tuple[int, int]:
    """Refused-row count and refusal rate in basis points.

    Refused rows, not refusal entries: a refused audit-history or
    unknown table is one entry covering every row it carried, and
    counting entries understated both the refused total and rate.
    Half-up, the one rounding mode: floor division understated a
    one-in-three refusal rate by a basis point.
    """
    refused_rows: int = sum(
        rows if isinstance(rows := entry.get("rows"), int) else 1 for entry in refusals
    )
    total_rows = applied + refused_rows
    refusal_rate_bp = (
        int(
            (Decimal(refused_rows * 10000) / total_rows).quantize(
                Decimal(1), rounding=ROUND_HALF_UP
            )
        )
        if total_rows
        else 0
    )
    return refused_rows, refusal_rate_bp


def _dq_violations(session: Session, as_of: date, warn_days: int) -> dict[str, int]:
    """Violation count per data-quality assertion, as pipeline runs see it."""
    params: dict[str, str | int | None] = {"as_of": as_of.isoformat(), "warn_days": warn_days}
    return {
        kind: session.scalar_int(sql, params)
        for kind, (_summary_key, sql) in PIPELINE_WATCHES.items()
        if kind in DQ_KINDS
    }


class _SimulationRollback(Exception):
    """Unwinds the check transaction so the staged rows never land."""


def check_bundle(session: Session, data: dict[str, object]) -> dict[str, object]:
    """Simulate importing ``data`` against ``session``, writing nothing.

    The shared apply path runs staged inside one transaction, so
    coercion, duplicate id/code (in the bundle or the database),
    privileged/audit/unknown refusals and foreign-key order predict
    exactly what import would do row by row; data-quality violation
    counts are taken before and after staging inside that same
    transaction. The transaction then rolls back unconditionally:
    no staged row, audit entry or bundle_imports record survives,
    and the database is unchanged.
    """
    tables = _validate_contract(data)
    as_of = date.today()
    staged: (
        tuple[int, list[dict[str, object]], list[dict[str, object]], dict[str, int], dict[str, int]]
        | None
    ) = None
    try:
        with session.transaction():
            warn_days = session.setting_int("certificate_warn_days", 90)
            before = _dq_violations(session, as_of, warn_days)
            applied, refusals, outcomes = _apply_bundle(session, tables)
            after = _dq_violations(session, as_of, warn_days)
            staged = (applied, refusals, outcomes, before, after)
            raise _SimulationRollback
    except _SimulationRollback:
        pass
    if staged is None:  # pragma: no cover - the rollback carries the result out
        fail("bundle_simulation", "bundle simulation produced no result")
    applied, refusals, outcomes, before, after = staged
    refused_rows, refusal_rate_bp = _refusal_totals(applied, refusals)
    return {
        "format": data["format"],
        "version": data["version"],
        "stamp": data["stamp"],
        "tables": {
            name: len(rows) if isinstance(rows, list) else 0 for name, rows in tables.items()
        },
        "simulated": True,
        "predicted_applied": applied,
        "predicted_refused": refused_rows,
        "predicted_refusal_rate_bp": refusal_rate_bp,
        "predicted_partial": bool(refusals),
        "predicted_refusals": refusals,
        "predicted_rows": outcomes,
        "dq_violations": {
            "as_of": as_of.isoformat(),
            "before": sum(before.values()),
            "after": sum(after.values()),
            "delta": sum(after.values()) - sum(before.values()),
            "by_kind": {
                kind: {
                    "before": before[kind],
                    "after": after[kind],
                    "delta": after[kind] - before[kind],
                }
                for kind in before
                if after[kind] != before[kind]
            },
        },
        "valid": not refusals,
    }


def import_bundle(session: Session, path: Path, *, actor: str) -> tuple[dict[str, object], int]:
    data = load_bundle(path)
    tables = _validate_contract(data)
    # No outer transaction: each row commits on its own (see
    # _apply_bundle), so an import is partial by design and the
    # rows that applied stay applied beside the refusals.
    applied, refusals, _outcomes = _apply_bundle(session, tables)
    refused_rows, refusal_rate_bp = _refusal_totals(applied, refusals)
    with session.transaction():
        import_id = session.insert(
            "bundle_imports",
            {
                "actor": actor,
                "path": str(path),
                "applied": applied,
                "refused": refused_rows,
                "refusal_rate_bp": refusal_rate_bp,
                "stamp": str(data["stamp"]),
                "created_at": now_iso(),
            },
            actor=actor,
            action="bundle.import",
            audit=False,
        )
        session.audit(
            actor, "bundle.import", "bundle", 0, f"applied={applied} refused={refused_rows}"
        )
    payload: dict[str, object] = {
        "path": str(path),
        "import_id": import_id,
        "applied": applied,
        "refused": refused_rows,
        "refusal_rate_bp": refusal_rate_bp,
        "refusals": refusals,
        "stamp": data["stamp"],
        "partial": bool(refusals),
    }
    return payload, 1 if refusals else 0
