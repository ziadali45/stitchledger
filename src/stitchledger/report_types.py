"""Declared insight-report rows and shared SQL fragments.

A report is one declared string, ``"name | description | SELECT ..."``,
parsed and validated here; families are tuples of those strings over
the shared runner in :mod:`stitchledger.insights`. Adding a report is
adding a row, never copying a handler. The SQL is a single SELECT with
named ``:as_of`` / ``:limit`` parameters bound by the runner.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Shared report FROM clauses: one home for the joins report
# families repeat, so a schema rename lands once.
PRODUCTION_LINE_FROM = "FROM production_entries pe JOIN sewing_lines sl ON sl.id = pe.line_id "
STYLE_ORDER_FROM = "FROM styles s JOIN purchase_orders po ON po.style_id = s.id "
ORDER_BUYER_FROM = "FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id "
OPEN_ORDER_FILTER = "WHERE po.status NOT IN ('closed', 'cancelled', 'shipped') "
CONFIRMED_ORDER_FILTER = "WHERE po.status IN ('confirmed','in_production') "
METER_COST_SUM = "SUM(mr.cost_cents) AS cost_cents "
STOCK_VALUE_SUM = "SUM(quantity * unit_cost_cents) AS stock_value_cents "
CERT_NEXT_EXPIRY = "MIN(expiry_date) AS next_expiry FROM certificates "
METER_READING_LEFT_FROM = (
    "FROM utility_meters um LEFT JOIN "
    "meter_readings mr ON mr.meter_id = um.id "
)
METER_KIND_GROUP = "GROUP BY um.kind ORDER BY cost_cents DESC, um.kind"
RESERVATION_ORDER_FROM = "FROM reservations r JOIN purchase_orders po ON po.id = r.po_id "
BUYER_ORDER_COUNT = "b.code AS buyer, COUNT(po.id) AS orders, "
CERT_EXPIRED_SUM = "SUM(CASE WHEN expiry_date < :as_of THEN 1 ELSE 0 END) AS expired "
STYLE_ORDER_LEFT_FROM = "FROM styles s LEFT JOIN purchase_orders po ON po.style_id = s.id "
INVOICE_BUYER_FROM = "FROM invoices i JOIN buyers b ON b.id = i.buyer_id "
TRIM_STOCK_FROM = "FROM trim_stock WHERE status != 'exhausted' "
TRIM_VALUE_SUM = "SUM(quantity * unit_cost_cents) AS value_cents FROM trim_stock "
OUTSTANDING_SUM = "SUM(amount_cents - paid_cents) AS outstanding_cents "
WASH_RECIPE_JOIN = "JOIN wash_recipes wr ON wr.id = wb.recipe_id "
ACCEPTED_SUM = "SUM(CASE WHEN i.result = 'accept' THEN 1 ELSE 0 END) AS accepted, "
MACHINE_JOB_FROM = "FROM machines m JOIN maintenance_jobs mj ON mj.machine_id = m.id "
BUYER_ORDER_FROM = "FROM buyers b JOIN purchase_orders po ON po.buyer_id = b.id "
METER_READING_FROM = "FROM utility_meters um JOIN meter_readings mr ON mr.meter_id = um.id "

ROLL_COUNT_LENGTH = "COUNT(*) AS rolls, dec_round(dec_sum(length_m), 1) AS length_m "
LIVE_ROLL_FROM = "FROM fabric_rolls WHERE status NOT IN ('rejected', 'exhausted') "
INSPECTION_ORDER_FROM = "FROM inspections i JOIN purchase_orders po ON po.id = i.po_id "
NOTE_STATUS_SUM = "status, COUNT(*) AS notes, SUM(amount_cents) AS amount_cents, "
MAINTENANCE_COST_SUM = "SUM(cost_cents) AS cost_cents FROM maintenance_jobs "
DECIDED_SUM = "SUM(CASE WHEN decision_date != '' THEN 1 ELSE 0 END) AS decided "
OVERDUE_SUM = "SUM(CASE WHEN due_date < :as_of THEN 1 ELSE 0 END) AS overdue, "
MACHINE_JOB_COUNT = "m.code AS machine, m.kind, COUNT(mj.id) AS jobs, "
DEFECT_SUM_FROM = "SUM(defects_found) AS defects FROM inspections "
DUE_MONTH_GROUP = "GROUP BY due_month ORDER BY due_month"
STYLE_CATEGORY_COUNT = "s.category, COUNT(DISTINCT s.id) AS styles, COUNT(po.id) AS orders, "
CERT_KIND_COUNT = "kind, COUNT(*) AS certificates, "
FABRIC_TEST_ROLL_FROM = "FROM fabric_tests ft JOIN fabric_rolls fr ON fr.id = ft.roll_id "
DEFECT_INSPECTION_FROM = "FROM defect_records dr JOIN inspections i ON i.id = dr.inspection_id "
RESERVATION_ROLL_FROM = "FROM reservations r JOIN fabric_rolls fr ON fr.id = r.roll_id "
PRODUCED_DEFECTS_SUM = "SUM(pe.produced) AS produced, SUM(pe.defects) AS defects, "
CUTPLAN_ORDER_FROM = "FROM cut_plans cp JOIN purchase_orders po ON po.id = cp.po_id "
BUNDLE_CUTPLAN_FROM = "FROM bundles b JOIN cut_plans cp ON cp.id = b.cut_plan_id "
CARTON_ORDER_FROM = "FROM cartons c JOIN purchase_orders po ON po.id = c.po_id "
FINISHING_ORDER_FROM = "FROM finishing_entries fe JOIN purchase_orders po ON po.id = fe.po_id "
LINE_ROSTER_FROM = "FROM sewing_lines sl LEFT JOIN line_operators lo ON lo.line_id = sl.id "
OLDEST_CREATED_DAYS = (
    "MAX(CAST(julianday(:as_of) - julianday(date(created_at)) AS INTEGER)) AS oldest_days "
)
GROSS_KG_SUM = "dec_round(dec_sum(gross_weight_kg), 1) AS gross_kg "
ORDER_PIECES_VALUE_SUM = (
    "SUM(po.quantity) AS pieces, SUM(po.quantity * po.unit_price_cents) AS value_cents "
)
ORDER_VALUE_SUM = "SUM(po.quantity * po.unit_price_cents) AS value_cents "
ORDER_VALUE_SUM_COMMA = "SUM(po.quantity * po.unit_price_cents) AS value_cents, "
CARTON_STATUS_PIECES = "status, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
MACHINE_MAINTENANCE_LEFT_FROM = (
    "FROM machines m LEFT JOIN maintenance_jobs mj ON mj.machine_id = m.id "
)
INVOICE_OUTSTANDING_SUM_COMMA = "SUM(i.amount_cents - i.paid_cents) AS outstanding_cents, "
METER_COST_READING_FROM = "SUM(mr.cost_cents) AS cost_cents FROM meter_readings mr "
# Spaced twin of CONFIRMED_ORDER_FILTER: report SQL text is stated
# exactly, so the two spellings keep separate homes.
CONFIRMED_ORDER_WHERE = "WHERE po.status IN ('confirmed', 'in_production') "
OWNER_OR_UNASSIGNED = "CASE WHEN owner = '' THEN 'unassigned' ELSE owner END AS owner, "
STYLE_JOIN = "JOIN styles s ON s.id = po.style_id "
SEWING_LINE_JOIN = "JOIN sewing_lines sl ON sl.id = pe.line_id "
WASH_GARMENT_KG_SUM = "dec_round(dec_sum(wb.garment_weight_kg), 1) AS garment_kg, "
CARTON_COLOUR_PIECES = "colour, COUNT(*) AS cartons, SUM(quantity) AS pieces, "
CARTON_COLOUR_GROUP = "FROM cartons GROUP BY colour ORDER BY pieces DESC, colour"
METER_CODE_KIND_READINGS = "um.code AS meter, um.kind, COUNT(mr.id) AS readings, "

# Shared board/domain SQL fragments: one home for the joins,
# filters and subqueries board and domain queries repeat, so a
# schema rename lands once instead of per family.
OPEN_PO_WHERE = " WHERE po.status IN ('confirmed', 'in_production')"
ORDER_FROM = " FROM purchase_orders po"
ORDER_BY_SHIP_DATE = " ORDER BY po.ship_date, po.code"
CAPA_FINDING_FROM = " FROM capa_actions c JOIN audit_findings f ON f.id = c.finding_id"
DEBIT_ORDER_JOIN = " JOIN purchase_orders po ON po.id = dn.po_id"
HELD_RESERVATION_WHERE = " WHERE r.status = 'held'"
OPEN_PO_LINES_WHERE = " WHERE po_id = ? AND status != 'cancelled'"

ORDER_VALUE_SUBQUERY = " COALESCE((SELECT SUM(quantity * unit_price_cents) FROM purchase_orders"
ACCEPTED_CASE = " SUM(CASE WHEN result = 'accept' THEN 1 ELSE 0 END) AS accepted,"
REJECTED_CASE = " SUM(CASE WHEN result = 'reject' THEN 1 ELSE 0 END) AS rejected,"
INSPECTION_COUNT_SUBQUERY = " (SELECT COUNT(*) FROM inspections i WHERE i.po_id = po.id"
OUTSTANDING_SUBQUERY = " COALESCE((SELECT SUM(amount_cents - paid_cents) FROM invoices"
PENALTY_SUBQUERY = " COALESCE((SELECT SUM(pa.amount_cents) FROM penalty_accruals pa"
CAPA_OPEN_WHERE = " WHERE c.status NOT IN ('done', 'verified')"
ACTIVE_LINES_SELECT = "SELECT operators, shift_minutes FROM sewing_lines WHERE status = 'active'"
RESERVATION_ORDER_JOIN = " JOIN purchase_orders po ON po.id = r.po_id"
ORDER_BUYER_JOIN = " JOIN buyers b ON b.id = po.buyer_id"
CARTON_QTY_SELECT = "SELECT COALESCE(SUM(quantity), 0) AS n FROM cartons"
SUBCONTRACT_FROM = " FROM subcontract_orders WHERE status != 'cancelled'"
ORDER_BUYER_FROM_SQL = " FROM purchase_orders po JOIN buyers b ON b.id = po.buyer_id"
MAINTENANCE_MACHINE_FROM = " FROM maintenance_jobs j JOIN machines m ON m.id = j.machine_id"
WASH_RECIPE_FROM = " FROM wash_batches b JOIN wash_recipes r ON r.id = b.recipe_id"


def case_count(condition: str) -> str:
    """Exact conditional count fragment: rows matching ``condition``."""
    return f"SUM(CASE WHEN {condition} THEN 1 ELSE 0 END)"


def case_sum(condition: str, alias: str, *, comma: bool = True) -> str:
    """Conditional count as a named column, comma-stated by default.

    The one spelling for the ``SUM(CASE WHEN ... THEN 1 ELSE 0
    END) AS name`` idiom report rows repeat; ``comma=False`` states
    the last column before FROM, with its trailing space.
    """
    return f"{case_count(condition)} AS {alias}{', ' if comma else ' '}"


def pct(numerator: str, denominator: str, alias: str, *, zero: bool = False) -> str:
    """Exact percent fragment: ``numerator / denominator`` at 2 places.

    The one rounding mode for reported percents and basis points is
    half-up (``dec_round``), matching ``validate.quantize``. Float
    ``ROUND(x * 100.0 / y, 2)`` is banned in report SQL: binary
    floats misround exact halves and render as floats, while this
    fragment divides in Decimal and answers exact text. A zero or
    NULL denominator answers NULL through ``dec_div``, unless the
    report declares ``zero=True`` for its empty-denominator answer.
    """
    exact = f"dec_round(dec_div(({numerator}) * 100, {denominator}), 2)"
    return f"COALESCE({exact}, '0.00') AS {alias} " if zero else f"{exact} AS {alias} "


def bp(numerator: str, denominator: str, alias: str, *, zero: bool = False) -> str:
    """Exact basis-points fragment, half-up at whole bp.

    Integer ``x * 10000 / y`` truncates toward zero in SQLite, so a
    1-in-3 rate reported 3333bp instead of 3333.33 rounded to 3333
    only by luck; this fragment rounds the exact quotient half-up.
    """
    exact = f"dec_round(dec_div(({numerator}) * 10000, {denominator}), 0)"
    return f"COALESCE({exact}, 0) AS {alias} " if zero else f"{exact} AS {alias} "


_NAME = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    sql: str
    # Family read gate, bound by the registry in insights.py; the
    # declared row itself never states it.
    permission: str = "read"


def _parse(declared: str) -> Report:
    parts = declared.split(" | ", 2)
    if len(parts) != 3:
        raise ValueError(f"report row must be 'name | description | SELECT ...': {declared!r}")
    name, description, sql = (part.strip() for part in parts)
    if not _NAME.match(name):
        raise ValueError(f"report name must be kebab-case: {name!r}")
    if not description:
        raise ValueError(f"report {name} has no description")
    if not sql.startswith("SELECT ") or ";" in sql:
        raise ValueError(f"report {name} SQL must be one SELECT statement")
    return Report(name=name, description=description, sql=sql)


def reports(*declared: str) -> tuple[Report, ...]:
    """Parse a family of declared report rows, refusing duplicates."""
    parsed = tuple(_parse(row) for row in declared)
    names = [report.name for report in parsed]
    if len(set(names)) != len(names):
        raise ValueError("duplicate insight report name declared")
    return parsed
