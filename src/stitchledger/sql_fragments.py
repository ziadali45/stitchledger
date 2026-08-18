"""Declared SQL fragment assembly: the one concatenation choke point.

Callers state SQL as declared fragments -- literals in code and the
shared constants in :mod:`stitchledger.report_types` -- and bind
every value as a parameter. Assembly here refuses a fragment that
could smuggle a second statement, a comment, or a format
placeholder, so concatenation cannot become interpolation.
Identifiers never travel as fragments: a table name enters only
through :func:`table_sql`, which checks it against the allowlist
derived from the frozen DDL, and a column name only through
``store_ident.check_column`` before it is declared as a fragment.
"""

from __future__ import annotations

from stitchledger.errors import fail
from stitchledger.migrations import TABLES

_FORBIDDEN = (";", "--", "/*", "{", "}")


def declared_sql(*fragments: str) -> str:
    """Join declared SQL fragments, refusing smuggled syntax."""
    for fragment in fragments:
        if not isinstance(fragment, str) or any(mark in fragment for mark in _FORBIDDEN):
            fail("bad_sql_fragment", f"undeclared SQL fragment {fragment!r}")
    return "".join(fragments)


def table_sql(template: str, table: str) -> str:
    """State one allowlisted table in a declared SQL template.

    The template carries ``{table}`` placeholders and no other
    braces; the table must be one the frozen DDL declares.
    """
    if table not in TABLES:
        fail("bad_table", f"unknown table {table!r}")
    parts = template.split("{table}")
    if len(parts) == 1:
        fail("bad_sql_fragment", f"SQL template states no table: {template!r}")
    fragments: list[str] = []
    for part in parts[:-1]:
        fragments.extend((part, table))
    fragments.append(parts[-1])
    return declared_sql(*fragments)
