"""Payload rendering: text and JSON forms of one command result.

Handlers return plain payload dicts; this module owns how they reach
stdout/stderr so the dispatcher never formats inline. Decimal values
render as exact strings in JSON, never as binary floats.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal
from typing import TypeVar

from stitchledger.config import Settings

Payload = dict[str, object]
R = TypeVar("R")
# A domain board may answer (verdict, fields); the adapter wraps the
# pair through verdict_payload so the envelope lives in one home.
BoardResult = Payload | tuple[str, Payload]


def dated_payload(as_of: date | str, **fields: object) -> Payload:
    """Board envelope: the as-of date first, then the board's own fields.

    Every dated board reports the date its ledger snapshot describes;
    one constructor owns that key so boards declare only their counts,
    rows and verdict, and the envelope cannot drift between boards.
    """
    return {"as_of": as_of.isoformat() if isinstance(as_of, date) else as_of, **fields}


def board_payload(as_of: date, rows: list[Payload], verdict: str, **counts: object) -> Payload:
    """Dated board envelope: as-of, rows, verdict, then board counts.

    Every dated board answers the same shape; stating rows and verdict
    positionally keeps each board's declaration to its counts and its
    verdict rule, and the envelope keys cannot drift between boards.
    An empty verdict fails loudly through :func:`verdict_payload`.
    """
    return dated_payload(as_of, rows=rows, **verdict_payload(verdict, **counts))


def verdict_payload(verdict: str, **fields: object) -> Payload:
    """Result envelope: declared fields plus the named verdict, last.

    Calculators and domain boards answer with fields and one verdict
    string the command row maps to an exit code. One constructor owns
    that shape so a verdict can never be misspelled as a field name or
    dropped from a result; an empty verdict is a programming error and
    fails loudly instead of rendering a verdict-less answer.
    """
    if not verdict:
        raise ValueError("verdict_payload needs a non-empty verdict")
    return {**fields, "verdict": verdict}


def picked(source: Mapping[str, object], *names: str, **renamed: str) -> Payload:
    """Stated fields copied from a row, in stated order.

    ``renamed`` maps the payload key to the row column where the
    two differ (``stored_status="status"``); every other field
    keeps its column name, so a shaped row declares its columns
    once instead of repeating each key beside its lookup.
    """
    fields: Payload = {name: source[name] for name in names}
    fields.update({key: source[column] for key, column in renamed.items()})
    return fields


def field_values(source: dict[str, object],
                 convert: Callable[[dict[str, object], str], object],
                 *names: str, **renamed: str) -> Payload:
    """Stated fields read through a typed row accessor, in order.

    The accessor (``row_int``, ``row_text``) still judges every
    column, so a wrong stored type fails exactly as the repeated
    per-field calls did; ``renamed`` maps payload key to column.
    """
    fields: Payload = {name: convert(source, name) for name in names}
    fields.update({key: convert(source, column) for key, column in renamed.items()})
    return fields


def field_tuple(source: dict[str, object],
                convert: Callable[[dict[str, object], str], R],
                *names: str) -> tuple[R, ...]:
    """Stated columns read through a typed accessor, for unpacking.

    A board that works with several legs of one row names them
    once, in the order it unpacks them; the accessor still judges
    each column, in that order, as the repeated calls did.
    """
    return tuple(convert(source, name) for name in names)


def wrap_board_result(result: BoardResult) -> Payload:
    """Wrap a (verdict, fields) board answer into its payload envelope."""
    if isinstance(result, tuple):
        verdict, fields = result
        return verdict_payload(verdict, **fields)
    return result


def render_text(payload: Payload) -> str:
    lines: list[str] = []
    render_text_rows = payload.get("rows")
    for key, value in payload.items():
        if key == "rows":
            continue
        if isinstance(value, (dict, list)):
            lines.append(f"{key}: {json.dumps(value, default=str)}")
        else:
            lines.append(f"{key}: {value}")
    if isinstance(render_text_rows, list):
        for row in render_text_rows:
            if isinstance(row, dict):
                lines.append("  ".join(f"{k}={v}" for k, v in row.items()))
            else:
                lines.append(str(row))
    return "\n".join(lines)


def emit(settings: Settings, payload: Payload, *, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    if settings.json_output:
        print(json.dumps(payload, default=str, indent=2, sort_keys=True), file=stream)
    elif "metrics_text" in payload and not error:
        print(str(payload["metrics_text"]), end="", file=stream)
    else:
        print(render_text(payload), file=stream)


def jsonable(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value
