"""CLI registry, argument and dispatch contract outcomes."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import Cli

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
from stitchledger.config import Settings
from stitchledger.errors import StitchError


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


def test_context_without_session_refuses_db() -> None:
    context = Context(settings=Settings(db_path=Path("nowhere.db")))
    with pytest.raises(StitchError) as caught:
        context.db()
    assert caught.value.code == "db_missing"
    assert caught.value.exit_code == 2


def test_command_table_invariants() -> None:
    commands = all_commands()
    assert len(commands) == 239
    for command in commands:
        assert command.path
        assert command.help, command.name
        assert command.permission in {
            "read",
            "write",
            "approve",
            "finance",
            "fabric",
            "production",
            "quality",
            "admin",
        }
        arg_names = [arg.name for arg in command.args]
        assert len(arg_names) == len(set(arg_names)), command.name
        if command.mutation:
            assert command.permission != "read", command.name
    mutations = [c for c in commands if c.mutation]
    assert len(mutations) == 111
    actorless = {c.name for c in commands if not c.needs_actor}
    assert actorless == {"init", "health", "metrics", "version", "calc list", "calc run"}
    dbless = {c.name for c in commands if not c.needs_db}
    assert dbless == {"version", "calc list", "calc run"}
    by_permission = {}
    for command in commands:
        by_permission[command.permission] = by_permission.get(command.permission, 0) + 1
    assert by_permission == {
        "read": 117,
        "write": 29,
        "production": 21,
        "quality": 27,
        "fabric": 20,
        "admin": 11,
        "finance": 14,
    }


def test_dispatch_exit_code_contract(cli: Cli) -> None:
    code, payload, _ = cli.run("version", actor=None)
    assert code == 0
    assert payload["version"] == "0.1.0"
    code, _, _ = cli.run("definitely-not-a-command", actor=None)
    assert code == 2
    code, payload, _ = cli.run("buyer show", key="GHOST")
    assert code == 1
    assert payload["error"] == "not_found"
    code, payload, _ = cli.run("health", actor=None)
    assert code == 0
    assert payload["status"] == "ok"


def test_command_dataclass_defaults() -> None:
    def handler(ctx: Context, values: dict[str, object]) -> dict[str, object]:
        return {}

    command = Command(("solo",), handler)
    assert command.args == ()
    assert command.needs_db is True
    assert command.needs_actor is True
    assert command.help == ""
