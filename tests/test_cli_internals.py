"""CLI registry, argument and dispatch contract outcomes."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import Cli, refused_call

from stitchledger import __version__
from stitchledger.cli import (
    Arg,
    Command,
    Context,
    Registry,
    all_commands,
    bound,
    cmd,
    num,
    opt,
    req,
)
from stitchledger.commands_common import command_table, query_rows
from stitchledger.config import Settings
from stitchledger.spec_types import PERMISSIONS


def test_arg_factories_and_flags() -> None:
    assert req("po_id").flag == "--po-id"
    assert req("po_id").required is True
    assert opt("search").default == ""
    assert opt("weekend", "sat,sun").default == "sat,sun"
    assert num("limit", 50).kind == "int"
    assert num("limit", 50).required is False
    assert num("quantity").required is True
    assert Arg("verbose", kind="bool").flag == "--verbose"


def test_cmd_and_bound_row_constructors() -> None:
    def handler(ctx: Context, values: dict[str, object]) -> dict[str, object]:
        return {"ok": True}

    plain = cmd("thing do", handler, (req("key"),), help="do a thing")
    assert plain.path == ("thing", "do")
    assert plain.name == "thing do"
    assert plain.permission == "read"
    assert plain.mutation is False
    admin = bound("admin", mutation=True)
    guarded = admin("thing purge", handler, help="purge things")
    assert guarded.permission == "admin"
    assert guarded.mutation is True
    read_only = admin("thing inspect", handler, mutation=False)
    assert read_only.mutation is False
    assert read_only.permission == "admin"


def test_registry_collects_commands_in_order() -> None:
    def handler(ctx: Context, values: dict[str, object]) -> dict[str, object]:
        return {}

    registry = Registry()
    first = registry.add(cmd("a one", handler))
    registry.extend([cmd("b two", handler), cmd("c three", handler)])
    assert first.name == "a one"
    assert [command.name for command in registry.commands] == ["a one", "b two", "c three"]


def test_command_table_splices_row_lists_in_order() -> None:
    def board(session: object) -> dict[str, object]:
        """Splice board."""
        return {"verdict": "clear"}

    commands = command_table(
        ("query", "alpha one", board),
        query_rows(("beta two", board), ("beta three", board)),
        ("quality_read", "gamma four", board),
    )
    assert [command.name for command in commands] == [
        "alpha one",
        "beta two",
        "beta three",
        "gamma four",
    ]
    assert [command.permission for command in commands] == ["read", "read", "read", "quality"]
    assert [command.mutation for command in commands] == [False, False, False, False]
    assert [command.help for command in commands] == ["Splice board"] * 4
    with pytest.raises(ValueError, match="list entry must hold commands"):
        command_table([board])


def test_context_without_session_refuses_db() -> None:
    context = Context(settings=Settings(db_path=Path("nowhere.db")))
    error = refused_call(context.db)
    assert error.code == "db_missing"
    assert error.exit_code == 2


def test_command_table_invariants() -> None:
    commands = all_commands()
    assert len(commands) == 510
    for command in commands:
        assert command.path
        assert command.help, command.name
        assert command.permission in PERMISSIONS
        arg_names = [arg.name for arg in command.args]
        assert len(arg_names) == len(set(arg_names)), command.name
        if command.mutation:
            assert command.permission != "read", command.name
    mutations = [c for c in commands if c.mutation]
    # 195: inspection result and audit-finding close are mutations.
    assert len(mutations) == 195
    actorless = {c.name for c in commands if not c.needs_actor}
    assert actorless == {"init", "health", "metrics", "version", "calc list", "calc run"}
    dbless = {c.name for c in commands if not c.needs_db}
    assert dbless == {"version", "calc list", "calc run"}
    by_permission = {}
    for command in commands:
        by_permission[command.permission] = by_permission.get(command.permission, 0) + 1
    assert by_permission == {
        "read": 144,
        "write": 52,
        "production": 102,
        "quality": 84,
        "fabric": 34,
        "admin": 16,
        "finance": 74,
        "approve": 3,
    }


def test_dispatch_exit_code_contract(cli: Cli) -> None:
    dispatch_exit_code, dispatch_exit_payload, _ = cli.run("version", actor=None)
    assert dispatch_exit_code == 0
    assert dispatch_exit_payload["version"] == __version__
    cli.unusable("definitely-not-a-command", actor=None)
    dispatch_exit_payload = cli.negative("buyer show", key="GHOST")
    assert dispatch_exit_payload["error"] == "not_found"
    dispatch_exit_code, dispatch_exit_payload, _ = cli.run("health", actor=None)
    assert dispatch_exit_code == 0
    assert dispatch_exit_payload["status"] == "ok"


def test_command_dataclass_defaults() -> None:
    def handler(ctx: Context, values: dict[str, object]) -> dict[str, object]:
        return {}

    command = Command(("solo",), handler)
    assert command.args == ()
    assert command.needs_db is True
    assert command.needs_actor is True
    assert command.help == ""


def test_parser_cache_keyed_by_command_table(capsys) -> None:  # type: ignore[no-untyped-def]
    from stitchledger.cli import cmd, dispatch

    first = [
        cmd("thing run", lambda ctx, values: {"which": "first"}, needs_db=False, needs_actor=False)
    ]
    second = [
        cmd("thing run", lambda ctx, values: {"which": "second"}, needs_db=False, needs_actor=False)
    ]
    assert dispatch(first, ["--json", "thing", "run"]) == 0
    assert '"first"' in capsys.readouterr().out
    assert dispatch(second, ["--json", "thing", "run"]) == 0
    assert '"second"' in capsys.readouterr().out
    # The cached first table still resolves to its own handler.
    assert dispatch(first, ["--json", "thing", "run"]) == 0
    assert '"first"' in capsys.readouterr().out
    # The cache is bounded: many tables still dispatch correctly.
    for index in range(6):
        handler = lambda ctx, values, index=index: {"which": f"t{index}"}  # noqa: E731
        table = [cmd("thing run", handler, needs_db=False, needs_actor=False)]
        assert dispatch(table, ["--json", "thing", "run"]) == 0
        assert f'"t{index}"' in capsys.readouterr().out


def test_row_args_and_table_derive_from_signature() -> None:
    from datetime import date

    from stitchledger.commands_common import derive_args, derive_table, domain_row, query
    from stitchledger.store import Session

    def board(
        session: Session, po_id: int, *, weeks: int = 8, verbose: bool = False, as_of: date
    ) -> dict[str, object]:
        """Board summary."""
        return {}

    derived = derive_args(board)
    assert [arg.name for arg in derived] == ["key", "weeks", "verbose", "as_of"]
    assert derived[0].help == "id or code"
    assert (derived[1].kind, derived[1].required, derived[1].default) == ("int", False, 8)
    assert derived[2].kind == "bool"
    assert derived[3].default == ""
    assert derive_table("purchase-order board", board) == "purchase_orders"
    command = domain_row(query, "purchase-order board", board)
    assert command.args == derived
    assert command.help == "Board summary"


def test_row_derivation_refuses_unresolvable_key_table() -> None:
    from stitchledger.commands_common import domain_row, query
    from stitchledger.store import Session

    def orphan(session: Session, widget_id: int) -> dict[str, object]:
        return {}

    try:
        domain_row(query, "widget show", orphan)
    except ValueError as error:
        assert "declare table=" in str(error)
    else:  # pragma: no cover - the guard above must fire
        raise AssertionError("unresolvable key table was accepted")
    explicit = domain_row(query, "widget show", orphan, table="widgets")
    assert [arg.name for arg in explicit.args] == ["key"]
