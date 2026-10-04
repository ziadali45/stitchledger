"""Insight reports: declared SQL rows over one shared runner.

Report families live in :mod:`stitchledger.insights_orders`,
:mod:`stitchledger.insights_finance` and
:mod:`stitchledger.insights_stock`; this module owns the registry,
the runner and cross-entity search. Queries aggregate in SQL with
named ``:as_of`` parameter; the runner appends the bound
``LIMIT :limit`` once, so a declared report states its ordering and
never repeats the limit clause. Python only shapes rows.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from stitchledger import validate as v
from stitchledger.errors import fail, out_of_range, refuse
from stitchledger.insights_ageing import AGEING_REPORTS
from stitchledger.insights_commercial_depth import COMMERCIAL_DEPTH_REPORTS
from stitchledger.insights_finance import FINANCE_REPORTS
from stitchledger.insights_finance_deep import FINANCE_DEEP_REPORTS
from stitchledger.insights_floor_flow import FLOOR_FLOW_REPORTS
from stitchledger.insights_lab_compliance import (
    COMPLIANCE_REPORTS,
    LAB_COMPLIANCE_REPORTS,
    LABEL_SAMPLE_REPORTS,
    QUALITY_OPERATION_REPORTS,
)
from stitchledger.insights_operations import OPERATIONS_REPORTS
from stitchledger.insights_operations_deep import OPERATIONS_DEEP_REPORTS
from stitchledger.insights_order_depth import ORDER_DEPTH_REPORTS
from stitchledger.insights_orders import ORDERS_REPORTS
from stitchledger.insights_pipeline import PIPELINE_REPORTS
from stitchledger.insights_planning import PLANNING_REPORTS
from stitchledger.insights_production_deep import PRODUCTION_DEEP_REPORTS
from stitchledger.insights_quality_deep import QUALITY_DEEP_REPORTS
from stitchledger.insights_risk import RISK_REPORTS
from stitchledger.insights_round6 import ROUND6_REPORTS
from stitchledger.insights_round6_more import ROUND6_MORE_REPORTS
from stitchledger.insights_stock import STOCK_REPORTS
from stitchledger.insights_structure import STRUCTURE_REPORTS
from stitchledger.insights_supply import SUPPLY_REPORTS
from stitchledger.insights_timing import TIMING_REPORTS
from stitchledger.insights_velocity import VELOCITY_REPORTS
from stitchledger.insights_workplace import WORKPLACE_REPORTS
from stitchledger.report_types import Report
from stitchledger.specs import ENTITIES
from stitchledger.sql_fragments import declared_sql, table_sql
from stitchledger.store import Session, Value

__all__ = ["REPORTS", "Report", "list_reports", "run_report", "search_records"]

# Report families carry the read gate of the book they report on:
# finance families need finance, quality families quality, stock
# families fabric, floor families production, and the mixed
# order-book families write (they carry invoice and value rows, so
# plain read -- the viewer role -- never runs them). The audit-log
# activity report is admin, like audit list itself.
_FAMILIES: tuple[tuple[str, tuple[Report, ...]], ...] = (
    ("write", ORDERS_REPORTS),
    ("finance", FINANCE_REPORTS),
    ("fabric", STOCK_REPORTS),
    ("write", RISK_REPORTS),
    ("write", OPERATIONS_REPORTS),
    ("write", ROUND6_REPORTS),
    ("write", ROUND6_MORE_REPORTS),
    ("write", TIMING_REPORTS),
    ("write", AGEING_REPORTS),
    ("write", VELOCITY_REPORTS),
    ("write", STRUCTURE_REPORTS),
    ("production", PIPELINE_REPORTS),
    ("production", PRODUCTION_DEEP_REPORTS),
    ("quality", QUALITY_DEEP_REPORTS),
    ("finance", FINANCE_DEEP_REPORTS),
    ("write", OPERATIONS_DEEP_REPORTS),
    ("quality", LAB_COMPLIANCE_REPORTS),
    ("quality", COMPLIANCE_REPORTS),
    ("quality", QUALITY_OPERATION_REPORTS),
    ("quality", LABEL_SAMPLE_REPORTS),
    ("production", FLOOR_FLOW_REPORTS),
    ("finance", COMMERCIAL_DEPTH_REPORTS),
    ("fabric", SUPPLY_REPORTS),
    ("production", PLANNING_REPORTS),
    ("production", WORKPLACE_REPORTS),
    ("write", ORDER_DEPTH_REPORTS),
)

REPORTS: tuple[Report, ...] = tuple(
    replace(report, permission="admin" if report.name == "audit-activity" else permission)
    for permission, family in _FAMILIES
    for report in family
)

BY_NAME: dict[str, Report] = {report.name: report for report in REPORTS}
if len(BY_NAME) != len(REPORTS):  # one home per report name
    raise RuntimeError("duplicate insight report name declared")


def list_reports() -> dict[str, object]:
    list_reports_rows = [
        {"name": report.name, "description": report.description, "permission": report.permission}
        for report in REPORTS
    ]
    return {"total": len(list_reports_rows), "rows": list_reports_rows}


def run_report(
    session: Session,
    name: str,
    *,
    as_of: date,
    limit: int = 50,
    permissions: frozenset[str] | None = None,
) -> dict[str, object]:
    report = BY_NAME.get(name)
    if report is None:
        fail("unknown_report", f"unknown report {name!r}", report=name)
    if permissions is not None and report.permission not in permissions:
        refuse(
            "permission_denied",
            f"report {name!r} needs permission {report.permission!r}",
            report=name,
            permission=report.permission,
        )
    if not 1 <= limit <= 500:
        raise out_of_range("limit must be between 1 and 500", field="limit")
    # One home for the limit clause: declared SQL ends at its ORDER BY
    # (or aggregate), the runner binds the caller's limit here. A
    # report that declares its own LIMIT keeps it untouched.
    sql = report.sql
    if not re.search(r"\bLIMIT\b", sql, re.IGNORECASE):
        sql = f"{sql.rstrip()} LIMIT :limit"
    params: dict[str, Value] = {"as_of": as_of.isoformat(), "limit": limit}
    run_report_rows = session.fetchall(sql, params)
    # Total is a real COUNT over the un-limited report, not the
    # page size: under LIMIT the old total claimed the report had
    # exactly as many rows as the caller asked to see. A report
    # declaring its own LIMIT counts within that declared cap.
    count_sql = declared_sql("SELECT COUNT(*) AS n FROM (", report.sql.rstrip().rstrip(";"), ")")
    total = session.scalar_int(count_sql, params)
    return {
        "report": name,
        "description": report.description,
        "as_of": as_of.isoformat(),
        "total": total,
        "returned": len(run_report_rows),
        "rows": run_report_rows,
    }


def search_records(
    session: Session, term: str, *, limit: int = 50, permissions: frozenset[str] | None = None
) -> dict[str, object]:
    """Find records by code or name across every coded entity.

    One UNION ALL query across every coded entity table with the search
    text bound and LIKE wildcards escaped, so a percent sign in the
    term matches literally. Results group by entity in declaration order.
    """
    term = v.require_text(term, "term", max_len=100)
    if not 1 <= limit <= 500:
        raise out_of_range("limit must be between 1 and 500", field="limit")
    pattern = f"%{v.escape_like(term)}%"
    # One UNION ALL over every coded entity table: table and column
    # names come from the declared specs (a closed allowlist), the
    # search text and per-entity limit stay bound parameters.
    branches: list[str] = []
    count_branches: list[str] = []
    params: list[str | int] = []
    count_params: list[str] = []
    order: list[str] = []
    for entity in ENTITIES:
        if not entity.has_code:
            continue
        if permissions is not None and entity.read_permission not in permissions:
            # Search answers only for entities the actor may read:
            # a finance entity's codes never surface for a viewer.
            continue
        order.append(entity.name)
        has_name = entity.field("name") is not None
        where = "code LIKE ? ESCAPE '\\'" + (" OR name LIKE ? ESCAPE '\\'" if has_name else "")
        branches.append(
            declared_sql(
                "SELECT * FROM (SELECT ? AS entity, code, ",
                "name" if has_name else "NULL",
                " AS name ",
                table_sql("FROM {table}", entity.table),
                " WHERE ",
                where,
                " ORDER BY code LIMIT ?)",
            )
        )
        count_branches.append(
            declared_sql(
                "SELECT COUNT(*) AS n ", table_sql("FROM {table}", entity.table), " WHERE ", where
            )
        )
        params.extend([entity.name, pattern])
        count_params.append(pattern)
        if has_name:
            params.append(pattern)
            count_params.append(pattern)
        params.append(limit)
    search_records_rows = session.fetchall(" UNION ALL ".join(branches), params)
    # Real match count across every entity, not the per-entity
    # limited page the caller received.
    search_total = sum(
        int(row["n"]) if isinstance(row["n"], int) else 0
        for row in session.fetchall(" UNION ALL ".join(count_branches), count_params)
    )
    grouped: dict[str, list[dict[str, object]]] = {}
    for row in search_records_rows:
        match: dict[str, object] = {"code": row["code"]}
        if row["name"] is not None:
            match["name"] = row["name"]
        grouped.setdefault(str(row["entity"]), []).append(match)
    groups = [{"entity": name, "matches": grouped[name]} for name in order if name in grouped]
    return {
        "term": term,
        "total": search_total,
        "returned": len(search_records_rows),
        "groups": groups,
    }
