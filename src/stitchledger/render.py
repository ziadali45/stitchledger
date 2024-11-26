"""Payload rendering: text and JSON forms of one command result.

Handlers return plain payload dicts; this module owns how they reach
stdout/stderr so the dispatcher never formats inline. Decimal values
render as exact strings in JSON, never as binary floats.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal

from stitchledger.config import Settings

Payload = dict[str, object]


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
