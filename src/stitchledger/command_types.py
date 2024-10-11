"""Declared command rows: path, arguments, permission and handler.

Command families declare rows over these types; :mod:`stitchledger.cli`
owns parsing, dispatch, idempotency and error mapping. Keeping the
declaration types separate lets command modules import them without
importing the dispatcher.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from stitchledger.config import Settings
from stitchledger.errors import unusable
from stitchledger.render import Payload
from stitchledger.store import Session

Handler = Callable[["Context", dict[str, object]], "Payload | tuple[Payload, int]"]


@dataclass(frozen=True)
class Arg:
    name: str
    kind: str = "text"
    required: bool = False
    default: object = None
    choices: tuple[str, ...] = ()
    help: str = ""

    @property
    def flag(self) -> str:
        return "--" + self.name.replace("_", "-")


def req(name: str, help: str = "") -> Arg:
    """Required text argument row."""
    return Arg(name, required=True, help=help)


def opt(name: str, default: str = "") -> Arg:
    """Optional text argument row with a declared default."""
    return Arg(name, default=default)


def num(name: str, default: int | None = None) -> Arg:
    """Integer argument row; no default means required."""
    return Arg(name, kind="int", required=default is None, default=default)


def opt_num(name: str) -> Arg:
    """Optional integer argument; None means the caller applies its default."""
    return Arg(name, kind="int", required=False, default=None)


@dataclass(frozen=True)
class Command:
    path: tuple[str, ...]
    handler: Handler
    args: tuple[Arg, ...] = ()
    permission: str = "read"
    mutation: bool = False
    needs_db: bool = True
    needs_actor: bool = True
    help: str = ""

    @property
    def name(self) -> str:
        return " ".join(self.path)


def cmd(
    path: str,
    handler: Handler,
    args: tuple[Arg, ...] = (),
    *,
    permission: str = "read",
    mutation: bool = False,
    needs_db: bool = True,
    needs_actor: bool = True,
    help: str = "",
) -> Command:
    """Declared command row: space-separated path, handler, arguments."""
    return Command(
        path=tuple(path.split()),
        handler=handler,
        args=args,
        permission=permission,
        mutation=mutation,
        needs_db=needs_db,
        needs_actor=needs_actor,
        help=help,
    )


class CommandRow(Protocol):
    """A permission-bound command row constructor."""

    def __call__(
        self,
        path: str,
        handler: Handler,
        args: tuple[Arg, ...] = (),
        *,
        help: str = "",
        mutation: bool | None = None,
        needs_db: bool = True,
        needs_actor: bool = True,
    ) -> Command: ...


def bound(permission: str, *, mutation: bool = False) -> CommandRow:
    """Bind permission (and mutation) once for a table of command rows."""
    default_mutation = mutation

    def make(
        path: str,
        handler: Handler,
        args: tuple[Arg, ...] = (),
        *,
        help: str = "",
        mutation: bool | None = None,
        needs_db: bool = True,
        needs_actor: bool = True,
    ) -> Command:
        return cmd(
            path,
            handler,
            args,
            permission=permission,
            mutation=default_mutation if mutation is None else mutation,
            needs_db=needs_db,
            needs_actor=needs_actor,
            help=help,
        )

    return make


@dataclass
class Context:
    settings: Settings
    session: Session | None = None
    actor: str = ""

    def db(self) -> Session:
        if self.session is None:
            raise unusable("db_missing", "command requires a database")
        return self.session


@dataclass
class Registry:
    commands: list[Command] = field(default_factory=list)

    def add(self, command: Command) -> Command:
        self.commands.append(command)
        return command

    def extend(self, commands: Sequence[Command]) -> None:
        self.commands.extend(commands)
