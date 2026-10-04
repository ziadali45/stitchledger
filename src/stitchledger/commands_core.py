"""Discovery commands: reports, calculators and search.

System rows (init, health, settings, audit, pipeline) live in
``commands_system``; backup/bundle rows in ``commands_data``; entity
commands are bound rows in ``commands_entities``; cross-entity
operations in ``commands_domain``. ``core_commands`` composes the
data, system and discovery families in declaration order.
"""

from __future__ import annotations

import re

from stitchledger import validate as v
from stitchledger.command_types import Command, Context, bound, num, opt, req
from stitchledger.commands_common import as_of, int_param
from stitchledger.commands_data import data_commands
from stitchledger.commands_system import system_commands
from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import fail
from stitchledger.insights import list_reports, run_report, search_records
from stitchledger.records import require_actor
from stitchledger.render import Payload
from stitchledger.spec_types import ROLE_PERMISSIONS

query = bound("read")


def _report_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_reports()


def _actor_permissions(ctx: Context) -> frozenset[str]:
    """The acting role's permission set, for per-report/entity gates."""
    row = require_actor(ctx.db(), ctx.actor, "read")
    return ROLE_PERMISSIONS.get(str(row["role"]), frozenset())


def _report_run(ctx: Context, values: dict[str, object]) -> Payload:
    # Parsed before the name read, as before: a bad date refuses first.
    as_of_date = as_of(values)
    return run_report(
        ctx.db(),
        v.require_text(values["name"], "name"),
        as_of=as_of_date,
        limit=int_param(values, "limit", 50),
        permissions=_actor_permissions(ctx),
    )


def _calc_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_calcs(str(values.get("group") or ""))


def _calc_run(ctx: Context, values: dict[str, object]) -> Payload:
    # Semicolons separate parameters so comma-separated list values
    # (decimal_list inputs) survive the CLI; the legacy comma form
    # still parses where a comma introduces the next name=value.
    raw_params = str(values.get("params") or "")
    params: dict[str, object] = {}
    for chunk in raw_params.split(";"):
        for pair in re.split(r",(?=\s*[A-Za-z_][A-Za-z0-9_]*=)", chunk):
            if not pair.strip():
                continue
            if "=" not in pair:
                fail("bad_param", f"parameter {pair!r} must be name=value")
            name, _, raw = pair.partition("=")
            name = name.strip()
            if name in params:
                fail("bad_param", f"parameter {name!r} is stated twice", field=name)
            params[name] = raw.strip()
    return run_calc(v.require_text(values["name"], "name"), params)


def _search(ctx: Context, values: dict[str, object]) -> Payload:
    return search_records(
        ctx.db(),
        v.require_text(values["term"], "term", max_len=100),
        limit=int_param(values, "limit", 50),
        permissions=_actor_permissions(ctx),
    )


def core_commands() -> list[Command]:
    return [
        *data_commands(),
        *system_commands(),
        query("report list", _report_list, help="list insight reports"),
        query(
            "report run",
            _report_run,
            (req("name"), opt("as_of"), num("limit", 50)),
            help="run an insight report",
        ),
        query(
            "calc list",
            _calc_list,
            (opt("group"),),
            needs_db=False,
            needs_actor=False,
            help="list calculators",
        ),
        query(
            "calc run",
            _calc_run,
            (req("name"), opt("params")),
            needs_db=False,
            needs_actor=False,
            help="run a calculator: --params a=1;b=2 (lists keep commas)",
        ),
        query(
            "search",
            _search,
            (req("term"), num("limit", 50)),
            help="find records by code or name across entities",
        ),
    ]
