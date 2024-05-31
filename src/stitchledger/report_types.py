"""Declared insight-report row type shared by report families."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Report:
    name: str
    description: str
    sql: str


R = Report
