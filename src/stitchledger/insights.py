"""Insight reports: declared SQL rows over one shared runner.

Report families live in :mod:`stitchledger.insights_orders`,
:mod:`stitchledger.insights_finance` and
:mod:`stitchledger.insights_stock`; this module owns the registry,
the runner and cross-entity search. Queries aggregate in SQL with
named ``:as_of`` / ``:limit`` parameters; Python only shapes rows.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.errors import unusable
from stitchledger.insights_finance import FINANCE_REPORTS
from stitchledger.insights_orders import ORDERS_REPORTS
from stitchledger.insights_stock import STOCK_REPORTS
from stitchledger.report_types import Report
from stitchledger.specs import ENTITIES
from stitchledger.store import Session

__all__ = ["REPORTS", "Report", "list_reports", "run_report", "search_records"]

REPORTS: tuple[Report, ...] = ORDERS_REPORTS + FINANCE_REPORTS + STOCK_REPORTS

BY_NAME: dict[str, Report] = {report.name: report for report in REPORTS}
if len(BY_NAME) != len(REPORTS):  # one home per report name
    raise RuntimeError("duplicate insight report name declared")


def list_reports() -> dict[str, object]:
    rows = [{"name": report.name, "description": report.description} for report in REPORTS]
    return {"total": len(rows), "rows": rows}


def run_report(session: Session, name: str, *, as_of: date, limit: int = 50) -> dict[str, object]:
    report = BY_NAME.get(name)
    if report is None:
        raise unusable("unknown_report", f"unknown report {name!r}", report=name)
    if not 1 <= limit <= 500:
        raise unusable("out_of_range", "limit must be between 1 and 500", field="limit")
    rows = session.fetchall(report.sql, {"as_of": as_of.isoformat(), "limit": limit})
    return {
        "report": name,
        "description": report.description,
        "as_of": as_of.isoformat(),
        "total": len(rows),
        "rows": rows,
    }


def search_records(session: Session, term: str, *, limit: int = 50) -> dict[str, object]:
    """Find records by code or name across every coded entity.

    One set-based query per entity table with the search text bound and
    LIKE wildcards escaped, so a percent sign in the term matches
    literally. Results group by entity in declaration order.
    """
    term = v.require_text(term, "term", max_len=100)
    if not 1 <= limit <= 500:
        raise unusable("out_of_range", "limit must be between 1 and 500", field="limit")
    pattern = f"%{v.escape_like(term)}%"
    groups: list[dict[str, object]] = []
    total = 0
    for entity in ENTITIES:
        if not entity.has_code:
            continue
        columns = ["code"] + (["name"] if entity.field("name") else [])
        where = " OR ".join(f"{column} LIKE ? ESCAPE '\\'" for column in columns)
        rows = session.fetchall(
            f"SELECT code{', name' if 'name' in columns else ''} FROM {entity.table}"  # noqa: S608
            f" WHERE {where} ORDER BY code LIMIT ?",
            [*([pattern] * len(columns)), limit],
        )
        if rows:
            groups.append({"entity": entity.name, "matches": rows})
            total += len(rows)
    return {"term": term, "total": total, "groups": groups}
