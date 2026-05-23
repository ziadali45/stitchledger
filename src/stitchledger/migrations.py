"""Append-only schema migrations with frozen literal DDL.

Shipped statements are never regenerated from entity specs: editing a spec
must not rewrite history. Each migration's statements are hash-pinned in
tests, applied atomically, and contiguity-checked before anything runs.
Decimal quantities are TEXT columns so exact values survive round-trips.
"""

from __future__ import annotations

import sqlite3

from stitchledger.errors import fail

_V1: tuple[str, ...] = (
    """CREATE TABLE schema_meta (version INTEGER PRIMARY KEY)""",
    """CREATE TABLE actors (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        role TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL)""",
    """CREATE TABLE buyers (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        country TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD',
        contact_email TEXT NOT NULL DEFAULT '', payment_terms_days INTEGER NOT NULL DEFAULT 30,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE styles (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        category TEXT NOT NULL, smv_minutes TEXT NOT NULL,
        target_cost_cents INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'development', created_at TEXT NOT NULL)""",
    """CREATE TABLE purchase_orders (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        buyer_id INTEGER NOT NULL REFERENCES buyers(id),
        style_id INTEGER NOT NULL REFERENCES styles(id),
        quantity INTEGER NOT NULL, unit_price_cents INTEGER NOT NULL,
        order_date TEXT NOT NULL, ship_date TEXT NOT NULL,
        penalty_bp_per_week INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'confirmed', created_at TEXT NOT NULL)""",
    """CREATE TABLE po_lines (
        id INTEGER PRIMARY KEY,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        colour TEXT NOT NULL, size TEXT NOT NULL, quantity INTEGER NOT NULL,
        UNIQUE (po_id, colour, size))""",
    """CREATE TABLE bom_lines (
        id INTEGER PRIMARY KEY,
        style_id INTEGER NOT NULL REFERENCES styles(id),
        item_kind TEXT NOT NULL, item_code TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', consumption TEXT NOT NULL,
        unit TEXT NOT NULL, wastage_bp INTEGER NOT NULL DEFAULT 0,
        unit_cost_cents INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE operations (
        id INTEGER PRIMARY KEY,
        style_id INTEGER NOT NULL REFERENCES styles(id),
        seq INTEGER NOT NULL, name TEXT NOT NULL, machine TEXT NOT NULL DEFAULT '',
        smv_minutes TEXT NOT NULL, grade TEXT NOT NULL DEFAULT 'B',
        UNIQUE (style_id, seq))""",
    """CREATE TABLE fabric_rolls (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, fabric_code TEXT NOT NULL,
        colour TEXT NOT NULL, shade_lot TEXT NOT NULL DEFAULT '',
        width_cm INTEGER NOT NULL, gsm INTEGER NOT NULL,
        length_m TEXT NOT NULL, inspected_m TEXT NOT NULL DEFAULT '0',
        points INTEGER NOT NULL DEFAULT 0, supplier TEXT NOT NULL DEFAULT '',
        received_date TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'received', created_at TEXT NOT NULL)""",
    """CREATE TABLE trim_stock (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, item_code TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', quantity INTEGER NOT NULL DEFAULT 0,
        unit TEXT NOT NULL DEFAULT 'piece', unit_cost_cents INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'available', created_at TEXT NOT NULL)""",
    """CREATE TABLE reservations (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        roll_id INTEGER NOT NULL REFERENCES fabric_rolls(id),
        metres TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'held',
        created_by TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE cut_plans (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        marker_length_m TEXT NOT NULL, plies INTEGER NOT NULL,
        efficiency_bp INTEGER NOT NULL, planned_qty INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'planned', created_at TEXT NOT NULL)""",
    """CREATE TABLE bundles (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        cut_plan_id INTEGER NOT NULL REFERENCES cut_plans(id),
        colour TEXT NOT NULL, size TEXT NOT NULL, quantity INTEGER NOT NULL,
        stage TEXT NOT NULL DEFAULT 'cut', status TEXT NOT NULL DEFAULT 'open',
        created_at TEXT NOT NULL)""",
    """CREATE TABLE sewing_lines (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        operators INTEGER NOT NULL, shift_minutes INTEGER NOT NULL DEFAULT 480,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE line_operators (
        id INTEGER PRIMARY KEY,
        line_id INTEGER NOT NULL REFERENCES sewing_lines(id),
        operator_code TEXT NOT NULL, name TEXT NOT NULL,
        skill_grade TEXT NOT NULL DEFAULT 'B',
        efficiency_bp INTEGER NOT NULL DEFAULT 7000,
        status TEXT NOT NULL DEFAULT 'active',
        UNIQUE (line_id, operator_code))""",
    """CREATE TABLE production_entries (
        id INTEGER PRIMARY KEY,
        line_id INTEGER NOT NULL REFERENCES sewing_lines(id),
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        entry_date TEXT NOT NULL, hour INTEGER NOT NULL,
        produced INTEGER NOT NULL, defects INTEGER NOT NULL DEFAULT 0,
        operators_present INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE inspections (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        kind TEXT NOT NULL, lot_size INTEGER NOT NULL,
        sample_size INTEGER NOT NULL, accept_no INTEGER NOT NULL,
        reject_no INTEGER NOT NULL, defects_found INTEGER NOT NULL DEFAULT 0,
        result TEXT NOT NULL DEFAULT 'pending',
        inspector TEXT NOT NULL DEFAULT '', inspected_date TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE TABLE defect_records (
        id INTEGER PRIMARY KEY,
        inspection_id INTEGER NOT NULL REFERENCES inspections(id),
        defect_code TEXT NOT NULL, category TEXT NOT NULL,
        count INTEGER NOT NULL, severity TEXT NOT NULL DEFAULT 'major')""",
    """CREATE TABLE rework_orders (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        bundle_id INTEGER NOT NULL REFERENCES bundles(id),
        defect_code TEXT NOT NULL, quantity INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        opened_date TEXT NOT NULL, closed_date TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL)""",
    """CREATE TABLE cartons (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        colour TEXT NOT NULL, size_mix TEXT NOT NULL,
        quantity INTEGER NOT NULL, gross_weight_kg TEXT NOT NULL DEFAULT '0',
        status TEXT NOT NULL DEFAULT 'packed', created_at TEXT NOT NULL)""",
    """CREATE TABLE shipments (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        ship_date TEXT NOT NULL, method TEXT NOT NULL DEFAULT 'sea',
        quantity INTEGER NOT NULL, tracking_ref TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'booked', created_at TEXT NOT NULL)""",
    """CREATE TABLE invoices (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        buyer_id INTEGER NOT NULL REFERENCES buyers(id),
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        amount_cents INTEGER NOT NULL, issued_date TEXT NOT NULL,
        due_date TEXT NOT NULL, paid_cents INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'issued', created_at TEXT NOT NULL)""",
    """CREATE TABLE certificates (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, kind TEXT NOT NULL,
        issuer TEXT NOT NULL, scope TEXT NOT NULL DEFAULT '',
        issued_date TEXT NOT NULL, expiry_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'valid', created_at TEXT NOT NULL)""",
    """CREATE TABLE tna_tasks (
        id INTEGER PRIMARY KEY,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        name TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '',
        planned_date TEXT NOT NULL, done_date TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending',
        UNIQUE (po_id, name))""",
    """CREATE TABLE audit_findings (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        buyer_id INTEGER REFERENCES buyers(id),
        category TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'minor',
        description TEXT NOT NULL, due_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE TABLE audit_log (
        id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
        entity TEXT NOT NULL, entity_id INTEGER NOT NULL DEFAULT 0,
        detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""",
    """CREATE TABLE idempotency_keys (
        key TEXT PRIMARY KEY, actor TEXT NOT NULL, command TEXT NOT NULL,
        request_hash TEXT NOT NULL, outcome_json TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE pipeline_runs (
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
        started_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '',
        summary TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)""",
    """CREATE INDEX idx_po_buyer ON purchase_orders(buyer_id)""",
    """CREATE INDEX idx_po_style ON purchase_orders(style_id)""",
    """CREATE INDEX idx_bundles_plan ON bundles(cut_plan_id)""",
    """CREATE INDEX idx_prod_line_date ON production_entries(line_id, entry_date)""",
    """CREATE INDEX idx_audit_entity ON audit_log(entity, entity_id)""",
    """CREATE INDEX idx_res_roll ON reservations(roll_id, status)""",
)

_V2: tuple[str, ...] = (
    """CREATE TABLE grade_rules (
        id INTEGER PRIMARY KEY,
        style_id INTEGER NOT NULL REFERENCES styles(id),
        size TEXT NOT NULL, measurement TEXT NOT NULL,
        base_value TEXT NOT NULL, grade_step TEXT NOT NULL,
        tolerance TEXT NOT NULL DEFAULT '0',
        UNIQUE (style_id, size, measurement))""",
    """CREATE TABLE fabric_tests (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        roll_id INTEGER NOT NULL REFERENCES fabric_rolls(id),
        kind TEXT NOT NULL, result_value TEXT NOT NULL,
        limit_value TEXT NOT NULL, unit TEXT NOT NULL DEFAULT '%',
        verdict TEXT NOT NULL DEFAULT 'pending',
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE TABLE remnants (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        roll_id INTEGER NOT NULL REFERENCES fabric_rolls(id),
        metres TEXT NOT NULL, colour TEXT NOT NULL DEFAULT '',
        shade_lot TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'available', created_at TEXT NOT NULL)""",
    """CREATE TABLE finishing_entries (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        process TEXT NOT NULL, quantity INTEGER NOT NULL,
        defects INTEGER NOT NULL DEFAULT 0, entry_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE TABLE shipment_cartons (
        id INTEGER PRIMARY KEY,
        shipment_id INTEGER NOT NULL REFERENCES shipments(id),
        carton_id INTEGER NOT NULL REFERENCES cartons(id),
        UNIQUE (shipment_id, carton_id))""",
    """CREATE TABLE lc_milestones (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        name TEXT NOT NULL, pct_bp INTEGER NOT NULL DEFAULT 0,
        amount_cents INTEGER NOT NULL DEFAULT 0, due_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL)""",
    """CREATE TABLE capa_actions (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        finding_id INTEGER NOT NULL REFERENCES audit_findings(id),
        action TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '',
        due_date TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE TABLE cost_actuals (
        id INTEGER PRIMARY KEY,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        category TEXT NOT NULL, amount_cents INTEGER NOT NULL,
        recorded_date TEXT NOT NULL, note TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE chemical_restrictions (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        substance TEXT NOT NULL, limit_value TEXT NOT NULL,
        unit TEXT NOT NULL DEFAULT 'mg/kg', applies_to TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_grade_style ON grade_rules(style_id)""",
    """CREATE INDEX idx_fabric_tests_roll ON fabric_tests(roll_id)""",
    """CREATE INDEX idx_finishing_po ON finishing_entries(po_id)""",
    """CREATE INDEX idx_lc_po ON lc_milestones(po_id)""",
    """CREATE INDEX idx_capa_finding ON capa_actions(finding_id)""",
    """CREATE INDEX idx_cost_po ON cost_actuals(po_id)""",
)

_V3: tuple[str, ...] = (
    """CREATE TABLE shipment_bookings (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        carrier TEXT NOT NULL, method TEXT NOT NULL DEFAULT 'sea',
        vessel TEXT NOT NULL DEFAULT '', etd TEXT NOT NULL, eta TEXT NOT NULL,
        cutoff_date TEXT NOT NULL, container_type TEXT NOT NULL DEFAULT '40hq',
        status TEXT NOT NULL DEFAULT 'booked', created_at TEXT NOT NULL)""",
    """CREATE TABLE freight_quotes (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        carrier TEXT NOT NULL, method TEXT NOT NULL DEFAULT 'sea',
        origin TEXT NOT NULL, destination TEXT NOT NULL,
        rate_cents_per_cbm INTEGER NOT NULL, transit_days INTEGER NOT NULL,
        valid_until TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_bookings_po ON shipment_bookings(po_id)""",
    """CREATE INDEX idx_quotes_lane ON freight_quotes(origin, destination, method)""",
)

_V4: tuple[str, ...] = (
    """CREATE TABLE penalty_accruals (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        week_no INTEGER NOT NULL, days_late INTEGER NOT NULL DEFAULT 0,
        amount_cents INTEGER NOT NULL DEFAULT 0, accrued_date TEXT NOT NULL,
        waiver_reason TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'accrued', created_at TEXT NOT NULL,
        UNIQUE (po_id, week_no))""",
    """CREATE TABLE debit_notes (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        amount_cents INTEGER NOT NULL DEFAULT 0,
        paid_cents INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL DEFAULT 'late delivery penalty',
        issued_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'issued', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_accruals_po ON penalty_accruals(po_id, status)""",
    """CREATE INDEX idx_debit_notes_po ON debit_notes(po_id, status)""",
)

_V5: tuple[str, ...] = (
    """CREATE TABLE samples (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        style_id INTEGER NOT NULL REFERENCES styles(id),
        po_id INTEGER REFERENCES purchase_orders(id),
        kind TEXT NOT NULL DEFAULT 'fit', sent_date TEXT NOT NULL,
        due_date TEXT NOT NULL, round_no INTEGER NOT NULL DEFAULT 1,
        decision_date TEXT NOT NULL DEFAULT '',
        decided_by TEXT NOT NULL DEFAULT '', comments TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'sent', created_at TEXT NOT NULL)""",
    """CREATE TABLE fit_comments (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        sample_id INTEGER NOT NULL REFERENCES samples(id),
        area TEXT NOT NULL, comment TEXT NOT NULL,
        severity TEXT NOT NULL DEFAULT 'major',
        status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_samples_style ON samples(style_id, kind, status)""",
    """CREATE INDEX idx_fit_comments_sample ON fit_comments(sample_id, status)""",
)

_V6: tuple[str, ...] = (
    """CREATE TABLE label_batches (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        kind TEXT NOT NULL DEFAULT 'carton', prefix TEXT NOT NULL,
        start_serial INTEGER NOT NULL, label_count INTEGER NOT NULL,
        void_reason TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'issued', created_at TEXT NOT NULL)""",
    """CREATE TABLE barcode_assignments (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        style_id INTEGER NOT NULL REFERENCES styles(id),
        colour TEXT NOT NULL, size TEXT NOT NULL,
        upc TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL,
        UNIQUE (style_id, colour, size), UNIQUE (upc))""",
    """CREATE INDEX idx_label_batches_prefix ON label_batches(prefix, start_serial)""",
    """CREATE INDEX idx_label_batches_po ON label_batches(po_id, kind, status)""",
)

_V7: tuple[str, ...] = (
    """CREATE TABLE wash_recipes (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        process TEXT NOT NULL DEFAULT 'enzyme', liquor_ratio TEXT NOT NULL,
        temp_c INTEGER NOT NULL, cycle_minutes INTEGER NOT NULL,
        chemical_name TEXT NOT NULL, dose_g_per_litre TEXT NOT NULL,
        target_shrinkage_bp INTEGER NOT NULL DEFAULT 300,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE wash_batches (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        recipe_id INTEGER NOT NULL REFERENCES wash_recipes(id),
        quantity INTEGER NOT NULL, garment_weight_kg TEXT NOT NULL,
        shrinkage_bp INTEGER NOT NULL DEFAULT 0,
        result TEXT NOT NULL DEFAULT '', completed_date TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'planned', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_wash_batches_po ON wash_batches(po_id, status)""",
    """CREATE INDEX idx_wash_batches_recipe ON wash_batches(recipe_id, status)""",
)

_V8: tuple[str, ...] = (
    """CREATE TABLE incentive_schemes (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        threshold_bp INTEGER NOT NULL DEFAULT 8000,
        rate_cents_per_piece INTEGER NOT NULL, dhu_limit TEXT NOT NULL,
        cap_cents_per_operator INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE incentive_payouts (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        scheme_id INTEGER NOT NULL REFERENCES incentive_schemes(id),
        line_id INTEGER NOT NULL REFERENCES sewing_lines(id),
        operator_code TEXT NOT NULL, period TEXT NOT NULL,
        pieces INTEGER NOT NULL DEFAULT 0,
        efficiency_bp INTEGER NOT NULL DEFAULT 0,
        amount_cents INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'calculated', created_at TEXT NOT NULL,
        UNIQUE (scheme_id, line_id, operator_code, period))""",
    """CREATE INDEX idx_payouts_period ON incentive_payouts(period, status)""",
    """CREATE INDEX idx_payouts_line ON incentive_payouts(line_id, period)""",
)

_V9: tuple[str, ...] = (
    """CREATE TABLE order_amendments (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        kind TEXT NOT NULL, new_quantity INTEGER,
        new_price_cents INTEGER, new_ship_date TEXT,
        reason TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'proposed', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_amendments_po ON order_amendments(po_id, status)""",
)

_V10: tuple[str, ...] = (
    """CREATE TABLE machines (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        kind TEXT NOT NULL, line_id INTEGER REFERENCES sewing_lines(id),
        installed_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE maintenance_jobs (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        machine_id INTEGER NOT NULL REFERENCES machines(id),
        kind TEXT NOT NULL, scheduled_date TEXT NOT NULL,
        completed_date TEXT NOT NULL DEFAULT '',
        downtime_minutes INTEGER NOT NULL DEFAULT 0,
        cost_cents INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'scheduled', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_maintenance_machine ON maintenance_jobs(machine_id, status)""",
    """CREATE INDEX idx_maintenance_due ON maintenance_jobs(status, scheduled_date)""",
)

_V11: tuple[str, ...] = (
    """CREATE TABLE utility_meters (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        kind TEXT NOT NULL, unit TEXT NOT NULL,
        rate_cents_per_unit INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL)""",
    """CREATE TABLE meter_readings (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        meter_id INTEGER NOT NULL REFERENCES utility_meters(id),
        reading_date TEXT NOT NULL, value TEXT NOT NULL,
        consumption TEXT NOT NULL DEFAULT '0',
        cost_cents INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'recorded', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_readings_meter ON meter_readings(meter_id, reading_date)""",
)

_V12: tuple[str, ...] = (
    """CREATE TABLE subcontract_orders (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        po_id INTEGER NOT NULL REFERENCES purchase_orders(id),
        vendor TEXT NOT NULL, process TEXT NOT NULL,
        quantity INTEGER NOT NULL, rate_cents_per_piece INTEGER NOT NULL,
        sent_date TEXT NOT NULL, due_date TEXT NOT NULL,
        received_qty INTEGER NOT NULL DEFAULT 0,
        rejected_qty INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'sent', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_subcontract_po ON subcontract_orders(po_id, status)""",
    """CREATE INDEX idx_subcontract_due ON subcontract_orders(status, due_date)""",
)

_V13: tuple[str, ...] = (
    """CREATE TABLE operator_certifications (
        id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
        operator_code TEXT NOT NULL, skill TEXT NOT NULL,
        level TEXT NOT NULL DEFAULT 'basic',
        issued_date TEXT NOT NULL, expiry_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL,
        UNIQUE (operator_code, skill, issued_date))""",
    """CREATE INDEX idx_certs_expiry ON operator_certifications(status, expiry_date)""",
    """CREATE INDEX idx_certs_operator ON operator_certifications(operator_code)""",
)

_V14: tuple[str, ...] = (
    """ALTER TABLE pipeline_runs ADD COLUMN actor TEXT NOT NULL DEFAULT ''""",
    """ALTER TABLE pipeline_runs ADD COLUMN assertion TEXT NOT NULL DEFAULT ''""",
    """ALTER TABLE pipeline_runs ADD COLUMN violations INTEGER NOT NULL DEFAULT 0""",
    """CREATE TABLE bundle_imports (
        id INTEGER PRIMARY KEY, actor TEXT NOT NULL, path TEXT NOT NULL,
        applied INTEGER NOT NULL DEFAULT 0, refused INTEGER NOT NULL DEFAULT 0,
        refusal_rate_bp INTEGER NOT NULL DEFAULT 0,
        stamp TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)""",
    """CREATE INDEX idx_bundle_imports_created ON bundle_imports(created_at)""",
    """CREATE INDEX idx_pipeline_runs_kind ON pipeline_runs(kind, id)""",
)

MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = (
    (1, _V1),
    (2, _V2),
    (3, _V3),
    (4, _V4),
    (5, _V5),
    (6, _V6),
    (7, _V7),
    (8, _V8),
    (9, _V9),
    (10, _V10),
    (11, _V11),
    (12, _V12),
    (13, _V13),
    (14, _V14),
)

TABLES: frozenset[str] = frozenset(
    {
        "actors",
        "buyers",
        "styles",
        "purchase_orders",
        "po_lines",
        "bom_lines",
        "operations",
        "fabric_rolls",
        "trim_stock",
        "reservations",
        "cut_plans",
        "bundles",
        "sewing_lines",
        "line_operators",
        "production_entries",
        "inspections",
        "defect_records",
        "rework_orders",
        "cartons",
        "shipments",
        "invoices",
        "certificates",
        "tna_tasks",
        "audit_findings",
        "grade_rules",
        "fabric_tests",
        "remnants",
        "finishing_entries",
        "shipment_cartons",
        "lc_milestones",
        "capa_actions",
        "cost_actuals",
        "chemical_restrictions",
        "shipment_bookings",
        "freight_quotes",
        "penalty_accruals",
        "debit_notes",
        "samples",
        "fit_comments",
        "label_batches",
        "barcode_assignments",
        "wash_recipes",
        "wash_batches",
        "incentive_schemes",
        "incentive_payouts",
        "order_amendments",
        "machines",
        "maintenance_jobs",
        "utility_meters",
        "meter_readings",
        "subcontract_orders",
        "operator_certifications",
        "audit_log",
        "idempotency_keys",
        "pipeline_runs",
        "bundle_imports",
        "settings",
        "schema_meta",
    }
)

LATEST_VERSION = MIGRATIONS[-1][0]


def current_version(conn: sqlite3.Connection) -> int:
    current_version_row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_meta'"
    ).fetchone()
    if current_version_row is None:
        return 0
    got = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_meta").fetchone()
    return int(got[0]) if got else 0


def check_contiguous() -> None:
    versions = [version for version, _ in MIGRATIONS]
    if versions != list(range(1, len(versions) + 1)):
        fail("migration_gap", f"migration versions are not contiguous: {versions}")


def _apply_pending(conn: sqlite3.Connection) -> int:
    """Apply migrations past the version read on this connection.

    The caller owns the transaction: the version is read inside it,
    so a concurrent migrator that committed first is seen here and
    its migrations are not replayed.
    """
    version = current_version(conn)
    for number, statements in MIGRATIONS:
        if number <= version:
            continue
        for statement in statements:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta(version) VALUES (?)", (number,))
        version = number
    return version


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply pending migrations atomically; return the resulting version.

    The write lock is taken before the version is read: reading
    first let two migrators both see a stale version and replay
    the same DDL. Inside a caller's transaction (init) the pending
    migrations join that transaction instead of nesting a BEGIN.
    """
    check_contiguous()
    if conn.in_transaction:
        return _apply_pending(conn)
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = _apply_pending(conn)
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
    return version
