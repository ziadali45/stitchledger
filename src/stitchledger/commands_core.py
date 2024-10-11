"""Discovery commands: reports, calculators and search.

System rows (init, health, settings, audit, pipeline) live in
``commands_system``; backup/bundle rows in ``commands_data``; entity
commands are bound rows in ``commands_entities``; cross-entity
operations in ``commands_domain``. ``core_commands`` composes the
data, system and discovery families in declaration order.
"""

from __future__ import annotations

from datetime import date

from stitchledger import validate as v
from stitchledger.command_types import Command, Context, bound, num, opt, req
from stitchledger.commands_data import data_commands
from stitchledger.commands_system import system_commands
from stitchledger.engine import list_calcs, run_calc
from stitchledger.errors import unusable
from stitchledger.insights import list_reports, run_report, search_records
from stitchledger.render import Payload

query = bound("read")


def _report_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_reports()


def _report_run(ctx: Context, values: dict[str, object]) -> Payload:
    as_of = v.parse_date(values.get("as_of") or date.today().isoformat(), "as_of")
    return run_report(
        ctx.db(),
        v.require_text(values["name"], "name"),
        as_of=as_of,
        limit=v.parse_int(50 if values.get("limit") is None else values["limit"], "limit"),
    )


def _calc_list(ctx: Context, values: dict[str, object]) -> Payload:
    return list_calcs(str(values.get("group") or ""))


def _calc_run(ctx: Context, values: dict[str, object]) -> Payload:
    raw_params = values.get("params") or ""
    params: dict[str, object] = {}
    for pair in str(raw_params).split(","):
        if not pair.strip():
            continue
        if "=" not in pair:
            raise unusable("bad_param", f"parameter {pair!r} must be name=value")
        name, _, raw = pair.partition("=")
        params[name.strip()] = raw.strip()
    return run_calc(v.require_text(values["name"], "name"), params)


def _search(ctx: Context, values: dict[str, object]) -> Payload:
    return search_records(
        ctx.db(),
        v.require_text(values["term"], "term", max_len=100),
        limit=v.parse_int(50 if values.get("limit") is None else values["limit"], "limit"),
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
            help="run a calculator: --params a=1,b=2",
        ),
        query(
            "search",
            _search,
            (req("term"), num("limit", 50)),
            help="find records by code or name across entities",
        ),
    ]
