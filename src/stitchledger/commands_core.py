"""Core commands: init, health, metrics, settings, audit, backup, bundle,
pipeline, reports and calculators. Domain entity commands are bound rows
in ``commands_entities``; cross-entity operations in ``commands_domain``.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from stitchledger import __version__
from stitchledger import validate as v
from stitchledger.bundle import (
    check_bundle,
    contract_schema,
    export_bundle,
    import_bundle,
    load_bundle,
    write_atomic_0600,
)
from stitchledger.cli import Arg, Command, Context, bound, num, opt, req
from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import refused, unusable
from stitchledger.insights import list_reports, run_report, search_records
from stitchledger.migrations import LATEST_VERSION
from stitchledger.observability import metrics_text
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.store import Session, now_iso, row_int

# Declared pipeline watches: kind -> (summary key, count SQL with :as_of).
PIPELINE_WATCHES: dict[str, tuple[str, str]] = {
    "due_work": (
        "overdue_tna_tasks",
        "SELECT COUNT(*) AS n FROM tna_tasks"
        " WHERE status IN ('pending','blocked') AND planned_date < :as_of",
    ),
    "certificate_watch": (
        "certificates_expiring",
        "SELECT COUNT(*) AS n FROM certificates"
        " WHERE status IN ('valid','expiring')"
        " AND julianday(expiry_date) - julianday(:as_of) <= :warn_days",
    ),
    "fabric_position": (
        "rolls_awaiting_inspection",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE status = 'received'",
    ),
    "capa_watch": (
        "capa_actions_overdue",
        "SELECT COUNT(*) AS n FROM capa_actions"
        " WHERE status NOT IN ('done','verified') AND due_date < :as_of",
    ),
    "lc_watch": (
        "lc_milestones_overdue",
        "SELECT COUNT(*) AS n FROM lc_milestones"
        " WHERE status IN ('pending','due','overdue') AND due_date < :as_of",
    ),
    "fabric_test_watch": (
        "fabric_tests_open",
        "SELECT COUNT(*) AS n FROM fabric_tests WHERE status = 'open'",
    ),
    "finishing_watch": (
        "finishing_entries_open",
        "SELECT COUNT(*) AS n FROM finishing_entries WHERE status IN ('open','rework')",
    ),
}
PIPELINE_KINDS = tuple(PIPELINE_WATCHES)

# Settings the factory may tune; values validate on write so a bad
# threshold never reaches the domain rule that reads it.
SETTING_RULES = (
    "factory_name",
    "four_point_limit",
    "aql_default",
    "overhead_bp_default",
    "certificate_warn_days",
)


# Permission-bound command rows.
admin = bound("admin")
query = bound("read")
write = bound("write", mutation=True)


def _init(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    actor = v.require_code(values["actor_name"], "actor")
    version = session.migrate()
    existing = session.fetchone("SELECT code, role FROM actors WHERE code = ?", (actor,))
    created = False
    if existing is None:
        session.insert(
            "actors",
            {
                "code": actor,
                "name": v.require_text(values.get("name") or actor, "name"),
                "role": "admin",
                "status": "active",
                "created_at": now_iso(),
            },
            actor=actor,
            action="actor.bootstrap",
        )
        created = True
    if values.get("factory_name"):
        require_actor(session, actor, "admin")
        session.set_setting(
            "factory_name", v.require_text(values["factory_name"], "factory_name"), actor=actor
        )
    return {
        "database": str(ctx.settings.db_path),
        "schema_version": version,
        "actor": actor,
        "actor_created": created,
        "version": __version__,
    }


def _health(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    counts = session.table_counts()
    return {
        "status": "ok",
        "version": __version__,
        "schema_version": session.schema_version(),
        "latest_schema": LATEST_VERSION,
        "factory_name": session.get_setting("factory_name"),
        "records": sum(counts.values()),
        "tables": counts,
    }


def _metrics(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    return {"metrics_text": metrics_text(session.table_counts(), session.schema_version())}


def _settings_get(ctx: Context, values: dict[str, object]) -> Payload:
    key = v.require_code(values["key"], "key")
    return {"key": key, "value": ctx.db().get_setting(key)}


def _settings_set(ctx: Context, values: dict[str, object]) -> Payload:
    key = v.require_code(values["key"], "key")
    value = v.require_text(values["value"], "value", max_len=500)
    if key not in SETTING_RULES:
        raise unusable(
            "unknown_setting",
            f"setting {key!r} is not tunable; known: {', '.join(SETTING_RULES)}",
            key=key,
        )
    if key == "four_point_limit":
        value = str(v.decimal_range(value, key, "0.1", "1000"))
    elif key == "aql_default":
        value = v.require_choice(value, key, ("1.0", "1.5", "2.5", "4.0"))
    elif key == "overhead_bp_default":
        value = str(v.bp_range(value, key))
    elif key == "certificate_warn_days":
        value = str(v.require_range(v.parse_int(value, key), key, 1, 365))
    ctx.db().set_setting(key, value, actor=ctx.actor)
    return {"key": key, "value": value}


def _audit_list(ctx: Context, values: dict[str, object]) -> Payload:
    limit = v.require_range(
        v.parse_int(50 if values.get("limit") is None else values["limit"], "limit"),
        "limit",
        1,
        500,
    )
    actor = str(values.get("actor_filter") or "")
    entity = str(values.get("entity") or "")
    rows = ctx.db().fetchall(
        "SELECT id, actor, action, entity, entity_id, detail, created_at FROM audit_log"
        " WHERE (? = '' OR actor = ?) AND (? = '' OR entity = ?)"
        " ORDER BY id DESC LIMIT ?",
        (actor, actor, entity, entity, limit),
    )
    return {"total": len(rows), "rows": rows}


def _backup_create(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    target = Path(v.require_text(values["path"], "path", max_len=500))
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    if tmp.exists():
        tmp.unlink()
    session.backup_to(tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)
    os.chmod(target, 0o600)
    with session.transaction():
        session.audit(ctx.actor, "backup.create", "backup", 0, str(target))
    return {
        "path": str(target),
        "bytes": target.stat().st_size,
        "schema_version": session.schema_version(),
    }


def _backup_restore(ctx: Context, values: dict[str, object]) -> Payload:
    source = Path(v.require_text(values["path"], "path", max_len=500))
    if not source.exists():
        raise unusable("backup_missing", f"backup {source} does not exist")
    probe = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        integrity = probe.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise refused("backup_corrupt", "backup failed integrity check")
        row = probe.execute("SELECT MAX(version) FROM schema_meta").fetchone()
        version = int(row[0]) if row and row[0] else 0
    except sqlite3.DatabaseError as exc:
        raise refused("backup_corrupt", f"backup is not a readable database: {exc}") from exc
    finally:
        probe.close()
    if version == 0 or version > LATEST_VERSION:
        raise refused("backup_version", f"backup schema version {version} is not supported")
    session = ctx.db()
    target = ctx.settings.db_path
    session.close()
    ctx.session = None
    tmp = target.with_suffix(target.suffix + ".restore-tmp")
    shutil.copyfile(source, tmp)
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)
    os.chmod(target, 0o600)
    for suffix in ("-wal", "-shm"):
        side = Path(str(target) + suffix)
        if side.exists():
            side.unlink()
    reopened = Session.connect(target)
    ctx.session = reopened
    with reopened.transaction():
        reopened.audit(ctx.actor, "backup.restore", "backup", 0, str(source))
    return {"path": str(source), "database": str(target), "schema_version": version}


def _bundle_export(ctx: Context, values: dict[str, object]) -> Payload:
    return export_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_import(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    return import_bundle(
        ctx.db(), Path(v.require_text(values["path"], "path", max_len=500)), actor=ctx.actor
    )


def _bundle_check(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    result = check_bundle(load_bundle(Path(v.require_text(values["path"], "path", max_len=500))))
    return result, 0 if result["valid"] else 1


def _pipeline_run(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    kind = v.require_choice(values["kind"], "kind", PIPELINE_KINDS)
    as_of = v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")
    started = now_iso()
    summary_key, sql = PIPELINE_WATCHES[kind]
    warn_days = session.get_setting("certificate_warn_days", "90")
    row = session.fetchone(sql, {"as_of": as_of.isoformat(), "warn_days": int(warn_days or "90")})
    summary: dict[str, object] = {summary_key: row_int(row, "n") if row else 0}
    summary["as_of"] = as_of.isoformat()
    run_id = session.insert(
        "pipeline_runs",
        {
            "kind": kind,
            "status": "completed",
            "started_at": started,
            "finished_at": now_iso(),
            "summary": json.dumps(summary, sort_keys=True),
        },
        actor=ctx.actor,
        action="pipeline.run",
    )
    return {"run_id": run_id, "kind": kind, "status": "completed", "summary": summary}


def _pipeline_health(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    session = ctx.db()
    rows = session.fetchall(
        "SELECT kind, MAX(id) AS last_run, MAX(finished_at) AS last_finished"
        " FROM pipeline_runs GROUP BY kind"
    )
    seen = {str(r["kind"]): r for r in rows}
    out = [
        {
            "kind": kind,
            "state": "completed" if kind in seen else "never_run",
            "last_finished": seen[kind]["last_finished"] if kind in seen else None,
        }
        for kind in PIPELINE_KINDS
    ]
    never = [r["kind"] for r in out if r["state"] == "never_run"]
    return {"kinds": out, "never_run": never}, 1 if never else 0


def _report_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_reports()


def _report_run(ctx: Context, values: dict[str, object]) -> Payload:
    as_of = v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")
    return run_report(
        ctx.db(),
        v.require_text(values["name"], "name"),
        as_of=as_of,
        limit=v.parse_int(50 if values.get("limit") is None else values["limit"], "limit"),
    )


def _calc_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_calcs(str(values.get("group") or ""))


def _calc_run(ctx: Context, values: dict[str, object]) -> Payload:
    raw_params = values.get("params") or ""
    params: dict[str, object] = {}
    for pair in str(raw_params).split(","):
        if not pair.strip():
            continue
        if "=" not in pair:
            raise unusable("bad_param", f"parameter {pair!r} must be name=value")
        name, _, raw = pair.partition("=")
        params[name.strip()] = raw.strip()
    return run_calc(v.require_text(values["name"], "name"), params)


def _search(ctx: Context, values: dict[str, object]) -> Payload:
    return search_records(
        ctx.db(),
        v.require_text(values["term"], "term", max_len=100),
        limit=v.parse_int(50 if values.get("limit") is None else values["limit"], "limit"),
    )


def _version(ctx: Context, values: dict[str, object]) -> Payload:
    return {"version": __version__, "schema_version": LATEST_VERSION}


def core_commands() -> list[Command]:
    return [
        admin(
            "init",
            _init,
            (
                Arg("actor_name", required=True, help="bootstrap admin actor code"),
                opt("name"),
                opt("factory_name"),
            ),
            mutation=True,
            needs_actor=False,
            help="create the database and bootstrap admin actor",
        ),
        query("health", _health, needs_actor=False, help="aggregate health check"),
        query("metrics", _metrics, needs_actor=False, help="Prometheus metrics text"),
        query("version", _version, needs_db=False, needs_actor=False, help="show version"),
        query("settings get", _settings_get, (req("key"),), help="read a setting"),
        admin(
            "settings set",
            _settings_set,
            (req("key"), req("value")),
            mutation=True,
            help="write a setting (audited)",
        ),
        query(
            "audit list",
            _audit_list,
            (opt("actor_filter"), opt("entity"), num("limit", 50)),
            help="recent audit trail rows",
        ),
        admin(
            "backup create",
            _backup_create,
            (req("path"),),
            mutation=True,
            help="write a 0600 database backup",
        ),
        admin(
            "backup restore",
            _backup_restore,
            (req("path"),),
            mutation=True,
            help="restore a verified backup",
        ),
        admin(
            "bundle export",
            _bundle_export,
            (req("path"),),
            mutation=True,
            help="export a schema-contract bundle",
        ),
        admin(
            "bundle import",
            _bundle_import,
            (req("path"),),
            mutation=True,
            help="import a bundle with per-row refusals",
        ),
        admin(
            "bundle check",
            _bundle_check,
            (req("path"),),
            help="validate a bundle contract without applying",
        ),
        admin(
            "bundle schema",
            lambda ctx, values: contract_schema(),
            help="print the bundle contract schema",
        ),
        write(
            "pipeline run",
            _pipeline_run,
            (Arg("kind", required=True, choices=PIPELINE_KINDS), opt("as_of")),
            help="run and record a pipeline check",
        ),
        query("pipeline health", _pipeline_health, help="pipeline run freshness"),
        query("report list", _report_list, help="list insight reports"),
        query(
            "report run",
            _report_run,
            (req("name"), opt("as_of"), num("limit", 50)),
            help="run an insight report",
        ),
        query(
            "calc list",
            _calc_list,
            (opt("group"),),
            needs_db=False,
            needs_actor=False,
            help="list calculators",
        ),
        query(
            "calc run",
            _calc_run,
            (req("name"), opt("params")),
            needs_db=False,
            needs_actor=False,
            help="run a calculator: --params a=1,b=2",
        ),
        query(
            "search",
            _search,
            (req("term"), num("limit", 50)),
            help="find records by code or name across entities",
        ),
    ]


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


__all__ = ["core_commands", "utc_today", "write_atomic_0600"]
