"""Declared insight-report rows shared by report families.

A report is one declared string, ``"name | description | SELECT ..."``,
parsed and validated here; families are tuples of those strings over
the shared runner in :mod:`stitchledger.insights`. Adding a report is
adding a row, never copying a handler. The SQL is a single SELECT with
named ``:as_of`` / ``:limit`` parameters bound by the runner.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NAME = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    sql: str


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
