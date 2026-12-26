"""System commands: init, health, metrics, settings, audit, pipeline.

Discovery rows (reports, calculators, search) live in
``commands_core``; backup/bundle rows in ``commands_data``.
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable

from stitchledger import __version__
from stitchledger import validate as v
from stitchledger.command_types import Arg, Command, Context, bound, num, opt, opt_num, req
from stitchledger.commands_common import as_of, int_param
from stitchledger.errors import fail, refuse
from stitchledger.migrations import LATEST_VERSION
from stitchledger.observability import health_check, metrics_text
from stitchledger.pipeline_watches import DQ_KINDS, PIPELINE_KINDS, PIPELINE_WATCHES
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.sql_fragments import declared_sql
from stitchledger.store import now_iso
from stitchledger.store_audit import AUDIT_SELECT, audit_filter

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

# Value validator per tunable setting, keyed by setting name; a
# setting with no row (factory_name) stores its text as stated.
_SETTING_VALIDATORS: dict[str, Callable[[str, str], str]] = {
    "four_point_limit": lambda value, key: str(v.decimal_range(value, key, "0.1", "1000")),
    "aql_default": lambda value, key: v.require_choice(value, key, ("1.0", "1.5", "2.5", "4.0")),
    "overhead_bp_default": lambda value, key: str(v.bp_range(value, key)),
    "penalty_cap_bp": lambda value, key: str(v.bp_range(value, key)),
    "require_pp_approval": lambda value, key: v.require_choice(value, key, ("on", "off")),
    "certificate_warn_days": lambda value, key: str(
        v.require_range(v.parse_int(value, key), key, 1, 365)
    ),
}


# Permission-bound command rows.
admin = bound("admin")
query = bound("read")
write = bound("write", mutation=True)


def _init(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    # Migrate and bootstrap in one transaction: a refused or
    # crashed init leaves no half-migrated database behind.
    with session.transaction():
        actor = v.require_code(values["actor_name"], "actor")
        version = session.migrate()
        existing = session.fetchone(
            "SELECT code, role, status FROM actors WHERE code = ?", (actor,)
        )
        if existing is not None and (existing["role"] != "admin" or existing["status"] != "active"):
            # Init bootstraps an admin; naming an existing non-admin (or
            # suspended admin) must not report success while leaving the
            # factory without the administrator the caller asked for.
            refuse(
                "actor_not_admin",
                f"actor {actor!r} already exists as {existing['role']}"
                f" ({existing['status']}), not an active admin",
                actor=actor,
                role=str(existing["role"]),
                status=str(existing["status"]),
            )
        if existing is None and session.scalar_int("SELECT COUNT(*) AS n FROM actors"):
            # Bootstrap mints the first admin only. On a populated
            # database an unknown actor name must not mint another
            # admin: new admins are created by an existing admin
            # through actor create, under the last-admin rules.
            refuse(
                "bootstrap_closed",
                f"actor {actor!r} is not registered and bootstrap is closed:"
                " the database already has actors",
                actor=actor,
            )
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
            "actor_role": "admin",
            "version": __version__,
        }


def _health(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    session = ctx.db()
    payload = health_check(
        session.table_counts(),
        session.schema_version(),
        LATEST_VERSION,
        __version__,
        session.get_setting("factory_name"),
    )
    # Drift is a negative answer: probes keying on exit code alone
    # must see it without parsing the payload.
    return payload, 0 if payload["status"] == "ok" else 1


def _metrics(ctx: Context, values: dict[str, object]) -> Payload:
    session = ctx.db()
    return {"metrics_text": metrics_text(session.table_counts(), session.schema_version())}


def _known_setting(key: str) -> str:
    """A setting key, refused unless it names a tunable setting."""
    if key not in SETTING_RULES:
        fail(
            "unknown_setting",
            f"setting {key!r} is not tunable; known: {', '.join(SETTING_RULES)}",
            key=key,
        )
    return key


def _settings_get(ctx: Context, values: dict[str, object]) -> Payload:
    key = _known_setting(v.require_code(values["key"], "key"))
    return {"key": key, "value": ctx.db().get_setting(key)}


def _settings_set(ctx: Context, values: dict[str, object]) -> Payload:
    # Validation order is the refusal contract: key shape, value
    # shape, then whether the setting is tunable at all.
    key = v.require_code(values["key"], "key")
    value = v.require_text(values["value"], "value", max_len=500)
    _known_setting(key)
    validator = _SETTING_VALIDATORS.get(key)
    if validator is not None:
        value = validator(value, key)
    ctx.db().set_setting(key, value, actor=ctx.actor)
    return {"key": key, "value": value}


def _audit_list(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    limit = v.require_range(int_param(values, "limit", 50), "limit", 1, 500)
    offset = v.require_range(int_param(values, "offset", 0), "offset", 0, 1_000_000)
    entity_id = (
        None
        if values.get("entity_id") is None
        else v.require_range(v.parse_int(values["entity_id"], "entity_id"), "entity_id", 0, 10**15)
    )
    # Optional text filters: filter name, values key, length bound.
    text_filters = {
        name: v.optional_text(values.get(source), source, max_len=bound)
        for name, source, bound in (
            ("actor", "actor_filter", 100),
            ("entity", "entity", 100),
            ("action", "action", 100),
            ("since", "since", 20),
            ("until", "until", 20),
        )
    }
    where, params = audit_filter(entity_id=entity_id, **text_filters)
    rows = ctx.db().fetchall(
        declared_sql(AUDIT_SELECT, where, " ORDER BY id DESC LIMIT ? OFFSET ?"),
        (*params, limit, offset),
    )
    # Real matching count, not the limited page size.
    total = ctx.db().scalar_int(declared_sql("SELECT COUNT(*) AS n FROM audit_log", where), params)
    payload: Payload = {
        "total": total,
        "returned": len(rows),
        "limit": limit,
        "offset": offset,
        "rows": rows,
    }
    if values.get("verify") is True:
        # Verification always walks the whole chain in id order:
        # a filtered page cannot prove its own links, because each
        # entry chains to a predecessor the filter may have hidden.
        # A broken chain is a negative answer (exit 1), like health
        # drift, with the first broken link stated.
        verification = ctx.db().verify_audit_chain()
        payload["verification"] = verification
        return payload, 0 if verification["valid"] else 1
    return payload, 0


def _pipeline_run(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    session = ctx.db()
    kind = v.require_choice(values["kind"], "kind", PIPELINE_KINDS)
    as_of_date = as_of(values)
    started = now_iso()
    summary_key, sql = PIPELINE_WATCHES[kind]
    # Assertion read and run record share one transaction: the count
    # is a consistent snapshot and a crash cannot leave an executed
    # run with no lineage row (or a row for a count never taken).
    with session.transaction():
        warn_days = session.setting_int("certificate_warn_days", 90)
        params: dict[str, str | int | None] = {
            "as_of": as_of_date.isoformat(),
            "warn_days": warn_days,
        }
        violations = session.scalar_int(sql, params)
        summary: dict[str, object] = {summary_key: violations}
        summary["as_of"] = as_of_date.isoformat()
        failed = kind in DQ_KINDS and summary[summary_key] != 0
        if kind in DQ_KINDS:
            summary["assertion"] = "fail" if failed else "pass"
        run_id = session.insert(
            "pipeline_runs",
            {
                "kind": kind,
                "status": "completed",
                "started_at": started,
                "finished_at": now_iso(),
                "summary": json.dumps(summary, sort_keys=True),
                "actor": ctx.actor,
                "assertion": str(summary.get("assertion", "")),
                "violations": violations if kind in DQ_KINDS else 0,
            },
            actor=ctx.actor,
            action="pipeline.run",
        )
    payload = {"run_id": run_id, "kind": kind, "status": "completed", "summary": summary}
    return payload, 1 if failed else 0


def _pipeline_health(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    """Freshness, failure and flapping verdicts per pipeline kind.

    A kind that ran once long ago is not healthy, and an assertion
    alternating pass/fail is not stable: age is judged against
    ``max_age_days`` as of ``as_of``, flapping counts assertion
    transitions across the last five runs, and the violation trend
    compares the last two runs. Exit 1 names every unhealthy kind;
    the payload states each verdict so a scheduler can act on it.
    """
    session = ctx.db()
    as_of_date = as_of(values)
    max_age = v.require_range(
        v.parse_int(values.get("max_age_days", 7), "max_age_days"), "max_age_days", 0, 3650
    )
    latest = session.fetchall(
        "SELECT kind, finished_at AS last_finished, actor AS last_actor,"
        " assertion AS last_assertion, violations AS last_violations"
        " FROM pipeline_runs WHERE id IN"
        " (SELECT MAX(id) FROM pipeline_runs GROUP BY kind)"
    )
    # Lineage totals per kind in one grouped pass: how often each
    # assertion ran, how often it failed, and the violations it
    # has reported across its whole history, not just the last run.
    totals = session.fetchall(
        "SELECT kind, COUNT(*) AS runs,"
        " SUM(CASE WHEN assertion = 'fail' THEN 1 ELSE 0 END) AS failures,"
        " COALESCE(SUM(violations), 0) AS total_violations"
        " FROM pipeline_runs GROUP BY kind"
    )
    # Last five runs per kind in one windowed pass: assertion
    # transitions (flapping) and the previous violation count
    # (trend) without a query per kind.
    recent = session.fetchall(
        "SELECT kind, assertion, violations FROM ("
        " SELECT kind, assertion, violations,"
        " ROW_NUMBER() OVER (PARTITION BY kind ORDER BY id DESC) AS rn"
        " FROM pipeline_runs) WHERE rn <= 5 ORDER BY kind, rn"
    )
    history: dict[str, list[dict[str, object]]] = {}
    for row in recent:
        history.setdefault(str(row["kind"]), []).append(row)
    seen = {str(r["kind"]): r for r in latest}
    counted = {str(r["kind"]): r for r in totals}
    out = []
    for kind in PIPELINE_KINDS:
        last = seen.get(kind)
        runs = history.get(kind, [])
        assertions = [str(r["assertion"]) for r in runs if r["assertion"]]
        transitions = sum(1 for before, after in itertools.pairwise(assertions) if before != after)
        age_days = None
        if last is not None:
            finished = v.parse_date(str(last["last_finished"])[:10], "last_finished")
            age_days = (as_of_date - finished).days
        if last is None:
            verdict = "never_run"
        elif age_days is not None and age_days > max_age:
            verdict = "stale"
        elif last["last_assertion"] == "fail":
            verdict = "failing"
        elif transitions >= 2:
            verdict = "flapping"
        else:
            verdict = "ok"
        previous = runs[1]["violations"] if len(runs) > 1 else None
        trend = None
        if last is not None and previous is not None:
            delta = int(str(last["last_violations"])) - int(str(previous))
            trend = "rising" if delta > 0 else "falling" if delta < 0 else "flat"
        out.append(
            {
                "kind": kind,
                "state": "completed" if last is not None else "never_run",
                "verdict": verdict,
                "age_days": age_days,
                "transitions": transitions,
                "violation_trend": trend,
                "last_finished": last["last_finished"] if last is not None else None,
                "last_actor": last["last_actor"] if last is not None else None,
                "last_assertion": last["last_assertion"] if last is not None else None,
                "last_violations": last["last_violations"] if last is not None else None,
                "runs": counted[kind]["runs"] if kind in counted else 0,
                "failures": counted[kind]["failures"] if kind in counted else 0,
                "total_violations": counted[kind]["total_violations"] if kind in counted else 0,
            }
        )
    by_verdict = {
        verdict: [r["kind"] for r in out if r["verdict"] == verdict]
        for verdict in ("never_run", "stale", "failing", "flapping")
    }
    payload: Payload = {
        "as_of": as_of_date.isoformat(),
        "max_age_days": max_age,
        "kinds": out,
        **by_verdict,
        "dq_assertions": len(DQ_KINDS),
        "dq_failing": sum(1 for r in out if r["last_assertion"] == "fail"),
        "dq_never_run": sum(1 for kind in by_verdict["never_run"] if kind in DQ_KINDS),
    }
    unhealthy = any(by_verdict.values())
    return payload, 1 if unhealthy else 0


def _version(ctx: Context, values: dict[str, object]) -> Payload:
    return {"version": __version__, "schema_version": LATEST_VERSION}


def system_commands() -> list[Command]:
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
        admin("settings get", _settings_get, (req("key"),), help="read a setting (admin only)"),
        admin(
            "settings set",
            _settings_set,
            (req("key"), req("value")),
            mutation=True,
            help="write a setting (audited)",
        ),
        admin(
            "audit list",
            _audit_list,
            (
                opt("actor_filter"),
                opt("entity"),
                opt("action"),
                opt_num("entity_id"),
                opt("since"),
                opt("until"),
                num("limit", 50),
                num("offset", 0),
                Arg("verify", kind="bool", help="verify the whole hash chain"),
            ),
            help="recent audit trail rows (admin only)",
        ),
        write(
            "pipeline run",
            _pipeline_run,
            (Arg("kind", required=True, choices=PIPELINE_KINDS), opt("as_of")),
            help="run and record a pipeline check",
        ),
        query(
            "pipeline health",
            _pipeline_health,
            (opt("as_of"), num("max_age_days", 7)),
            help="pipeline run freshness, failure and flapping verdicts",
        ),
    ]
