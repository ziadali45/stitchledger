"""Schema-versioned bundle export/import with a JSON Schema contract.

Exports carry a contract stamp (SHA-256 of the canonical tables payload).
Imports validate the contract with jsonschema before applying any row,
refuse privileged-actor rows and caller-supplied audit history, apply each
row under a savepoint with full field validation (row ids are preserved
so foreign keys survive a restore; a clashing or invalid id is a
per-row refusal, never a wholesale failure), and report per-row
refusals as a partial result instead of failing silently or wholesale.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import jsonschema

from stitchledger.errors import StitchError, fail, refuse, refused, unusable
from stitchledger.records import coerce
from stitchledger.spec_types import PRIVILEGED_ROLES
from stitchledger.specs import BY_TABLE, ENTITIES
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
        "tables": {
            "type": "object",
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
        tables[table] = session.fetchall(f"SELECT * FROM {table} ORDER BY id")  # noqa: S608
    return {
        "format": BUNDLE_FORMAT,
        "version": BUNDLE_VERSION,
        "exported_at": now_iso(),
        "tables": tables,
        "stamp": _stamp(tables),
    }


def write_atomic_0600(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".stitchledger-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def export_bundle(session: Session, path: Path, *, actor: str) -> dict[str, object]:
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
    return {
        "path": str(path),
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


def check_bundle(data: dict[str, object]) -> dict[str, object]:
    """Validate contract schema and stamp without applying anything."""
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
    refusals: list[dict[str, object]] = []
    for table, check_bundle_rows in tables.items():
        if table == "audit_log":
            refusals.append(
                {"table": table, "code": "bundle_audit_history", "rows": len(check_bundle_rows)}
            )
        elif table not in BY_TABLE:
            refusals.append(
                {"table": table, "code": "bundle_unknown_table", "rows": len(check_bundle_rows)}
            )
        elif table == "actors":
            for row in check_bundle_rows:
                if isinstance(row, dict) and row.get("role") in PRIVILEGED_ROLES:
                    refusals.append(
                        {"table": table, "code": "bundle_privileged_actor", "key": row.get("code")}
                    )
    return {
        "format": data["format"],
        "version": data["version"],
        "stamp": data["stamp"],
        "tables": {name: len(check_bundle_rows) for name, check_bundle_rows in tables.items()},
        "predicted_refusals": refusals,
        "valid": not refusals,
    }


def import_bundle(session: Session, path: Path, *, actor: str) -> tuple[dict[str, object], int]:
    data = load_bundle(path)
    check = check_bundle(data)
    tables = data["tables"]
    if not isinstance(tables, dict):
        refuse("bundle_contract_mismatch", "bundle tables must be an object")
    applied = 0
    refusals: list[dict[str, object]] = []
    for entity in ENTITIES:
        import_bundle_rows = tables.get(entity.table, [])
        if not isinstance(import_bundle_rows, list):
            refusals.append({"table": entity.table, "code": "bundle_bad_table"})
            continue
        for index, raw_row in enumerate(import_bundle_rows):
            if not isinstance(raw_row, dict):
                refusals.append({"table": entity.table, "index": index, "code": "bundle_bad_row"})
                continue
            if entity.table == "actors" and raw_row.get("role") in PRIVILEGED_ROLES:
                refusals.append(
                    {
                        "table": entity.table,
                        "index": index,
                        "code": "bundle_privileged_actor",
                        "key": raw_row.get("code"),
                    }
                )
                continue
            raw = {
                name: value
                for name, value in raw_row.items()
                if name in entity.field_names and value is not None
            }
            try:
                with session.transaction():
                    values = coerce(session, entity, raw)
                    row_id = raw_row.get("id")
                    if row_id is not None:
                        if isinstance(row_id, bool) or not isinstance(row_id, int) or row_id < 1:
                            refuse("bundle_bad_id", f"row id {row_id!r} is not a positive integer")
                        values = {"id": row_id, **values}
                    if entity.has_created_at:
                        values["created_at"] = str(raw_row.get("created_at") or now_iso())
                    session.insert(entity.table, values, action="bundle.import", audit=False)
                applied += 1
            except StitchError as exc:
                refusals.append(
                    {
                        "table": entity.table,
                        "index": index,
                        "code": exc.code,
                        "message": exc.message,
                    }
                )
    for table in tables:
        if table == "audit_log":
            refusals.append(
                {"table": table, "code": "bundle_audit_history", "rows": len(tables[table])}
            )
        elif table not in BY_TABLE:
            refusals.append(
                {"table": table, "code": "bundle_unknown_table", "rows": len(tables[table])}
            )
    total_rows = applied + len(refusals)
    # Half-up, the one rounding mode: floor division understated
    # a one-in-three refusal rate by a basis point.
    refusal_rate_bp = (
        int((Decimal(len(refusals) * 10000) / total_rows).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))
        if total_rows else 0
    )
    with session.transaction():
        import_id = session.insert(
            "bundle_imports",
            {
                "actor": actor,
                "path": str(path),
                "applied": applied,
                "refused": len(refusals),
                "refusal_rate_bp": refusal_rate_bp,
                "stamp": str(check["stamp"]),
                "created_at": now_iso(),
            },
            actor=actor,
            action="bundle.import",
            audit=False,
        )
        session.audit(
            actor, "bundle.import", "bundle", 0, f"applied={applied} refused={len(refusals)}"
        )
    payload: dict[str, object] = {
        "path": str(path),
        "import_id": import_id,
        "applied": applied,
        "refused": len(refusals),
        "refusal_rate_bp": refusal_rate_bp,
        "refusals": refusals,
        "stamp": check["stamp"],
        "partial": bool(refusals),
    }
    return payload, 1 if refusals else 0
