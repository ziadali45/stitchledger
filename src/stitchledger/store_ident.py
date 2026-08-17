"""SQL identifier allowlist for the session write choke point.

Table names must be ones the frozen DDL declares and column names
must match the identifier shape, so identifiers can be declared as
SQL fragments while every value travels as a bound parameter.
"""

from __future__ import annotations

import re

from stitchledger.errors import fail
from stitchledger.migrations import TABLES

_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")


def check_table(table: str) -> str:
    if table not in TABLES:
        fail("bad_table", f"unknown table {table!r}")
    return table


def check_column(column: str) -> str:
    if not _IDENT.match(column):
        fail("bad_column", f"unknown column {column!r}")
    return column
