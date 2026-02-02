"""System commands: init, health, metrics, settings, audit, pipeline.

Discovery rows (reports, calculators, search) live in
``commands_core``; backup/bundle rows in ``commands_data``.
"""

from __future__ import annotations

import json
from datetime import date

from stitchledger import __version__
from stitchledger import validate as v
from stitchledger.command_types import Arg, Command, Context, bound, num, opt, req
from stitchledger.errors import fail
from stitchledger.migrations import LATEST_VERSION
from stitchledger.observability import health_check, metrics_text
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
    # Data-quality assertions: a non-zero count is a failed assertion,
    # recorded in the run summary and answered with exit 1.
    "dq_matrix": (
        "orders_matrix_mismatch",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE EXISTS (SELECT 1 FROM po_lines pl WHERE pl.po_id = po.id)"
        " AND (SELECT SUM(pl.quantity) FROM po_lines pl WHERE pl.po_id = po.id)"
        "     != po.quantity",
    ),
    "dq_cartons": (
        "orders_overpacked",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE (SELECT COALESCE(SUM(c.quantity), 0) FROM cartons c"
        "        WHERE c.po_id = po.id) > po.quantity",
    ),
    "dq_production": (
        "entries_defects_over_produced",
        "SELECT COUNT(*) AS n FROM production_entries WHERE defects > produced",
    ),
    "dq_ship_window": (
        "orders_ship_before_order",
        "SELECT COUNT(*) AS n FROM purchase_orders WHERE ship_date < order_date",
    ),
    "dq_shipment_quantity": (
        "orders_overshipped",
        "SELECT COUNT(*) AS n FROM purchase_orders po"
        " WHERE (SELECT COALESCE(SUM(s.quantity), 0) FROM shipments s"
        "        WHERE s.po_id = po.id AND s.status != 'cancelled') > po.quantity",
    ),
    "dq_carton_double_shipped": (
        "cartons_in_two_shipments",
        "SELECT COUNT(*) AS n FROM (SELECT carton_id FROM shipment_cartons"
        " GROUP BY carton_id HAVING COUNT(DISTINCT shipment_id) > 1)",
    ),
    "dq_lc_share": (
        "orders_lc_over_subscribed",
        "SELECT COUNT(*) AS n FROM (SELECT po_id FROM lc_milestones"
        " WHERE status != 'cancelled' GROUP BY po_id HAVING SUM(pct_bp) > 10000)",
    ),
    "dq_booking_window": (
        "bookings_eta_or_cutoff_inverted",
        "SELECT COUNT(*) AS n FROM shipment_bookings WHERE eta < etd OR cutoff_date > etd",
    ),
    "dq_penalty_week": (
        "penalties_days_beyond_week",
        "SELECT COUNT(*) AS n FROM penalty_accruals WHERE days_late > week_no * 7",
    ),
    "dq_roll_inspected": (
        "rolls_inspected_beyond_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE inspected_m COLLATE DEC > length_m",
    ),
    "dq_reservation_roll": (
        "rolls_reserved_beyond_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls fr WHERE"
        " (SELECT dec_sum(r.metres) FROM reservations r WHERE r.roll_id = fr.id"
        "  AND r.status IN ('held', 'issued')) COLLATE DEC > fr.length_m",
    ),
    "dq_remnant_roll": (
        "remnants_beyond_roll_length",
        "SELECT COUNT(*) AS n FROM remnants rm JOIN fabric_rolls fr ON fr.id = rm.roll_id"
        " WHERE rm.metres COLLATE DEC > fr.length_m",
    ),
    "dq_bundle_cutplan": (
        "cut_plans_bundled_beyond_plan",
        "SELECT COUNT(*) AS n FROM cut_plans cp WHERE"
        " (SELECT COALESCE(SUM(b.quantity), 0) FROM bundles b"
        "  WHERE b.cut_plan_id = cp.id) > cp.planned_qty",
    ),
    "dq_cutplan_order": (
        "cut_plans_beyond_order_quantity",
        "SELECT COUNT(*) AS n FROM cut_plans cp"
        " JOIN purchase_orders po ON po.id = cp.po_id"
        " WHERE cp.planned_qty > po.quantity",
    ),
    "dq_finishing_defects": (
        "finishing_defects_beyond_quantity",
        "SELECT COUNT(*) AS n FROM finishing_entries WHERE defects > quantity",
    ),
    "dq_invoice_overpaid": (
        "invoices_paid_beyond_amount",
        "SELECT COUNT(*) AS n FROM invoices WHERE paid_cents > amount_cents",
    ),
    "dq_debit_overpaid": (
        "debit_notes_paid_beyond_amount",
        "SELECT COUNT(*) AS n FROM debit_notes WHERE paid_cents > amount_cents",
    ),
    "dq_inspection_sample": (
        "inspections_sample_beyond_lot",
        "SELECT COUNT(*) AS n FROM inspections WHERE sample_size > lot_size",
    ),
    "dq_defect_total": (
        "inspections_defect_total_mismatch",
        "SELECT COUNT(*) AS n FROM inspections i WHERE i.defects_found > 0"
        " AND (SELECT COALESCE(SUM(d.count), 0) FROM defect_records d"
        "      WHERE d.inspection_id = i.id) != i.defects_found",
    ),
    "dq_rework_bundle": (
        "rework_beyond_bundle_quantity",
        "SELECT COUNT(*) AS n FROM rework_orders r JOIN bundles b ON b.id = r.bundle_id"
        " WHERE r.quantity > b.quantity",
    ),
    "dq_subcontract_received": (
        "subcontract_received_beyond_sent",
        "SELECT COUNT(*) AS n FROM subcontract_orders WHERE received_qty + rejected_qty > quantity",
    ),
    "dq_certificate_window": (
        "certificates_expiry_not_after_issue",
        "SELECT COUNT(*) AS n FROM certificates WHERE expiry_date <= issued_date",
    ),
    "dq_capa_evidence": (
        "capa_verified_without_evidence",
        "SELECT COUNT(*) AS n FROM capa_actions WHERE status = 'verified' AND evidence = ''",
    ),
    "dq_sample_window": (
        "samples_due_before_sent",
        "SELECT COUNT(*) AS n FROM samples WHERE due_date < sent_date",
    ),
    "dq_tna_done": (
        "tna_done_without_date",
        "SELECT COUNT(*) AS n FROM tna_tasks WHERE status = 'done' AND done_date = ''",
    ),
    "dq_operator_efficiency": (
        "operators_efficiency_beyond_full",
        "SELECT COUNT(*) AS n FROM line_operators"
        " WHERE status = 'active' AND efficiency_bp > 10000",
    ),
    "dq_incentive_cap": (
        "incentive_payouts_beyond_cap",
        "SELECT COUNT(*) AS n FROM incentive_payouts p"
        " JOIN incentive_schemes s ON s.id = p.scheme_id"
        " WHERE s.cap_cents_per_operator > 0"
        " AND p.amount_cents > s.cap_cents_per_operator",
    ),
    "dq_bom_consumption": (
        "bom_lines_nonpositive_consumption",
        "SELECT COUNT(*) AS n FROM bom_lines WHERE consumption COLLATE DEC <= '0'",
    ),
    "dq_operation_smv": (
        "operations_nonpositive_smv",
        "SELECT COUNT(*) AS n FROM operations WHERE smv_minutes COLLATE DEC <= '0'",
    ),
    "dq_roll_length": (
        "rolls_nonpositive_length",
        "SELECT COUNT(*) AS n FROM fabric_rolls WHERE length_m COLLATE DEC <= '0'",
    ),
    "dq_trim_negative": (
        "trim_stock_negative_quantity",
        "SELECT COUNT(*) AS n FROM trim_stock WHERE quantity < 0",
    ),
    "dq_carton_weight": (
        "packed_cartons_without_weight",
        "SELECT COUNT(*) AS n FROM cartons"
        " WHERE status = 'packed' AND gross_weight_kg COLLATE DEC <= '0'",
    ),
    "dq_invoice_dates": (
        "invoices_due_before_issued",
        "SELECT COUNT(*) AS n FROM invoices WHERE due_date < issued_date",
    ),
    "dq_sample_decision": (
        "samples_decided_before_sent",
        "SELECT COUNT(*) AS n FROM samples WHERE decision_date != '' AND decision_date < sent_date",
    ),
    "dq_maintenance_window": (
        "maintenance_completed_before_scheduled",
        "SELECT COUNT(*) AS n FROM maintenance_jobs"
        " WHERE completed_date != '' AND completed_date < scheduled_date",
    ),
    "dq_meter_cost": (
        "meter_readings_negative_cost",
        "SELECT COUNT(*) AS n FROM meter_readings WHERE cost_cents < 0",
    ),
    "dq_label_serial": (
        "label_batches_nonpositive_count",
        "SELECT COUNT(*) AS n FROM label_batches WHERE label_count <= 0",
    ),
    "dq_wash_result": (
        "wash_batches_done_without_result",
        "SELECT COUNT(*) AS n FROM wash_batches WHERE status = 'done' AND result = ''",
    ),
    "dq_amendment_change": (
        "amendments_applied_without_change",
        "SELECT COUNT(*) AS n FROM order_amendments WHERE status = 'applied'"
        " AND new_quantity IS NULL AND new_price_cents IS NULL"
        " AND new_ship_date IS NULL",
    ),
    "dq_aql_numbers": (
        "inspections_reject_not_above_accept",
        "SELECT COUNT(*) AS n FROM inspections WHERE reject_no <= accept_no",
    ),
    "dq_cutplan_efficiency": (
        "cut_plans_efficiency_beyond_full",
        "SELECT COUNT(*) AS n FROM cut_plans WHERE efficiency_bp > 10000",
    ),
    "dq_line_capacity": (
        "sewing_lines_nonpositive_capacity",
        "SELECT COUNT(*) AS n FROM sewing_lines"
        " WHERE status = 'active' AND (operators <= 0 OR shift_minutes <= 0)",
    ),
    "dq_production_operators": (
        "production_entries_without_operators",
        "SELECT COUNT(*) AS n FROM production_entries"
        " WHERE produced > 0 AND operators_present <= 0",
    ),
    "dq_rework_window": (
        "rework_closed_before_opened",
        "SELECT COUNT(*) AS n FROM rework_orders"
        " WHERE closed_date != '' AND closed_date < opened_date",
    ),
    "dq_subcontract_window": (
        "subcontract_due_before_sent",
        "SELECT COUNT(*) AS n FROM subcontract_orders WHERE due_date < sent_date",
    ),
    "dq_operator_cert_window": (
        "operator_certs_expiry_not_after_issue",
        "SELECT COUNT(*) AS n FROM operator_certifications WHERE expiry_date <= issued_date",
    ),
    "dq_freight_terms": (
        "freight_quotes_nonpositive_terms",
        "SELECT COUNT(*) AS n FROM freight_quotes"
        " WHERE rate_cents_per_cbm <= 0 OR transit_days <= 0",
    ),
    "dq_wash_recipe_dose": (
        "wash_recipes_nonpositive_dose",
        "SELECT COUNT(*) AS n FROM wash_recipes WHERE dose_g_per_litre COLLATE DEC <= '0'",
    ),
    "dq_grade_tolerance": (
        "grade_rules_negative_tolerance",
        "SELECT COUNT(*) AS n FROM grade_rules WHERE tolerance COLLATE DEC < '0'",
    ),
    "dq_bundle_quantity": (
        "bundles_nonpositive_quantity",
        "SELECT COUNT(*) AS n FROM bundles WHERE quantity <= 0",
    ),
    "dq_cost_actual_negative": (
        "cost_actuals_negative_amount",
        "SELECT COUNT(*) AS n FROM cost_actuals WHERE amount_cents < 0",
    ),
    "dq_penalty_waiver": (
        "penalties_waived_without_reason",
        "SELECT COUNT(*) AS n FROM penalty_accruals WHERE status = 'waived' AND waiver_reason = ''",
    ),
}
DQ_KINDS = frozenset(kind for kind in PIPELINE_WATCHES if kind.startswith("dq_"))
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
    return health_check(
        session.table_counts(),
        session.schema_version(),
        LATEST_VERSION,
        __version__,
        session.get_setting("factory_name"),
    )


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
        fail(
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


def _pipeline_run(ctx: Context, values: dict[str, object]) -> tuple[Payload, int]:
    session = ctx.db()
    kind = v.require_choice(values["kind"], "kind", PIPELINE_KINDS)
    as_of = v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")
    started = now_iso()
    summary_key, sql = PIPELINE_WATCHES[kind]
    warn_days = session.get_setting("certificate_warn_days", "90")
    run = session.fetchone(sql, {"as_of": as_of.isoformat(), "warn_days": int(warn_days or "90")})
    violations = row_int(run, "n") if run else 0
    summary: dict[str, object] = {summary_key: violations}
    summary["as_of"] = as_of.isoformat()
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
    session = ctx.db()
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
    seen = {str(r["kind"]): r for r in latest}
    counted = {str(r["kind"]): r for r in totals}
    out = [
        {
            "kind": kind,
            "state": "completed" if kind in seen else "never_run",
            "last_finished": seen[kind]["last_finished"] if kind in seen else None,
            "last_actor": seen[kind]["last_actor"] if kind in seen else None,
            "last_assertion": seen[kind]["last_assertion"] if kind in seen else None,
            "last_violations": seen[kind]["last_violations"] if kind in seen else None,
            "runs": counted[kind]["runs"] if kind in counted else 0,
            "failures": counted[kind]["failures"] if kind in counted else 0,
            "total_violations": counted[kind]["total_violations"] if kind in counted else 0,
        }
        for kind in PIPELINE_KINDS
    ]
    never = [r["kind"] for r in out if r["state"] == "never_run"]
    payload: Payload = {
        "kinds": out,
        "never_run": never,
        "dq_assertions": len(DQ_KINDS),
        "dq_failing": sum(1 for r in out if r["last_assertion"] == "fail"),
        "dq_never_run": sum(1 for kind in never if kind in DQ_KINDS),
    }
    return payload, 1 if never else 0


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
    ]
