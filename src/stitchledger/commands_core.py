"""Core commands: init, health, metrics, settings, audit, pipeline,
reports, calculators and search. Backup/bundle rows live in
``commands_data``; entity commands are bound rows in
``commands_entities``; cross-entity operations in ``commands_domain``.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

from stitchledger import __version__
from stitchledger import validate as v
from stitchledger.command_types import Arg, Command, Context, bound, num, opt, req
from stitchledger.commands_data import data_commands
from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import unusable
from stitchledger.insights import list_reports, run_report, search_records
from stitchledger.migrations import LATEST_VERSION
from stitchledger.observability import metrics_text
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.store import now_iso, row_int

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
    "penalty_cap_bp",
    "require_pp_approval",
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
    elif key in ("overhead_bp_default", "penalty_cap_bp"):
        value = str(v.bp_range(value, key))
    elif key == "require_pp_approval":
        value = v.require_choice(value, key, ("on", "off"))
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
        *data_commands(),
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


__all__ = ["core_commands", "utc_today"]
