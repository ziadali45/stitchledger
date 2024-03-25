"""Shared CLI test helpers: run the real entry point, assert outcomes."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

import pytest

from stitchledger.cli import main


class Cli:
    """Invoke stitchledger main() in-process against a scratch database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # Commands that take no --actor; everything else defaults to the
    # seeded admin so tests state only the actor when it is the subject.
    NO_ACTOR = frozenset({"init", "health", "metrics", "version", "calc"})

    def run(
        self, *args: str, json_output: bool = True, actor: str | None = "amina", **fields: object
    ) -> tuple[int, object, str]:
        # Compact call style: ok("buyer create", code="B-01", name="Northwind")
        if args and " " in args[0]:
            args = (*args[0].split(), *args[1:])
        expanded: list[str] = []
        for key, value in fields.items():
            flag = "--" + key.replace("_", "-")
            if value is True:
                expanded.append(flag)
            elif value is not False and value is not None:
                expanded.extend([flag, str(value)])
        args = (*args, *expanded)
        argv = ["--db", str(self.db_path)]
        if json_output:
            argv.append("--json")
        argv.extend(args)
        if (
            actor
            and args
            and args[0] not in self.NO_ACTOR
            and args[:2] != ("bundle", "schema")
            and "--actor" not in args
        ):
            argv.extend(["--actor", actor])
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(argv)
        text = stdout.getvalue()
        payload: object = text
        if json_output and text.strip():
            payload = json.loads(text)
        elif json_output and stderr.getvalue().strip():
            # Errors render as JSON on stderr.
            try:
                payload = json.loads(stderr.getvalue())
            except json.JSONDecodeError:
                payload = stderr.getvalue()
        return code, payload, stderr.getvalue()

    def ok(self, *args: str, actor: str | None = "amina", **fields: object) -> dict:
        code, payload, stderr = self.run(*args, actor=actor, **fields)
        assert code == 0, f"{args} -> {code}: {payload} {stderr}"
        assert isinstance(payload, dict)
        return payload

    def refused(
        self, *args: str, expect: int = 1, actor: str | None = "amina", **fields: object
    ) -> dict:
        got, payload, _ = self.run(*args, actor=actor, **fields)
        assert got == expect, f"{args} -> {got}: {payload}"
        assert isinstance(payload, dict)
        return payload

    def text(
        self, *args: str, actor: str | None = "amina", **fields: object
    ) -> tuple[int, str, str]:
        code, payload, stderr = self.run(*args, json_output=False, actor=actor, **fields)
        return code, str(payload), stderr


@pytest.fixture()
def cli(tmp_path: Path) -> Cli:
    runner = Cli(tmp_path / "factory.db")
    runner.ok("init", "--actor-name", "amina", "--name", "Amina", "--factory-name", "Test Factory")
    return runner


@pytest.fixture()
def factory(cli: Cli) -> Cli:
    """A seeded factory: buyer, style, PO with matrix, fabric, line."""
    cli.ok(
        "buyer",
        "create",
        "--code",
        "B-01",
        "--name",
        "Northwind",
        "--country",
        "DE",
        "--contact-email",
        "orders@example.com",
    )
    cli.ok(
        "style",
        "create",
        "--code",
        "ST-100",
        "--name",
        "Crew tee",
        "--category",
        "knit_top",
        "--smv-minutes",
        "12.5",
        "--target-cost-cents",
        "4.50",
    )
    cli.ok(
        "purchase-order",
        "create",
        "--code",
        "PO-1",
        "--buyer-id",
        "B-01",
        "--style-id",
        "ST-100",
        "--quantity",
        "1000",
        "--unit-price-cents",
        "6.25",
        "--order-date",
        "2026-01-05",
        "--ship-date",
        "2026-04-01",
        "--penalty-bp-per-week",
        "100",
    )
    for colour, size, qty in (("navy", "S", 250), ("navy", "M", 500), ("navy", "L", 250)):
        cli.ok(
            "po-line",
            "create",
            "--po-id",
            "PO-1",
            "--colour",
            colour,
            "--size",
            size,
            "--quantity",
            str(qty),
        )
    cli.ok(
        "bom-line",
        "create",
        "--style-id",
        "ST-100",
        "--item-kind",
        "fabric",
        "--item-code",
        "FAB-1",
        "--consumption",
        "1.20",
        "--unit",
        "metre",
        "--wastage-bp",
        "300",
        "--unit-cost-cents",
        "2.00",
    )
    cli.ok(
        "bom-line",
        "create",
        "--style-id",
        "ST-100",
        "--item-kind",
        "trim",
        "--item-code",
        "LBL-1",
        "--consumption",
        "1",
        "--unit",
        "piece",
        "--unit-cost-cents",
        "0.10",
    )
    cli.ok(
        "operation",
        "create",
        "--style-id",
        "ST-100",
        "--seq",
        "1",
        "--name",
        "Join shoulders",
        "--machine",
        "overlock",
        "--smv-minutes",
        "2.5",
    )
    cli.ok(
        "operation",
        "create",
        "--style-id",
        "ST-100",
        "--seq",
        "2",
        "--name",
        "Hem",
        "--machine",
        "flatlock",
        "--smv-minutes",
        "10",
    )
    cli.ok(
        "fabric-roll",
        "create",
        "--code",
        "R-1",
        "--fabric-code",
        "FAB-1",
        "--colour",
        "navy",
        "--shade-lot",
        "S1",
        "--width-cm",
        "180",
        "--gsm",
        "180",
        "--length-m",
        "1500",
        "--received-date",
        "2026-01-10",
    )
    cli.ok(
        "sewing-line",
        "create",
        "--code",
        "L-1",
        "--name",
        "Line 1",
        "--operators",
        "25",
        "--shift-minutes",
        "480",
    )
    return cli


def inspect_roll_ok(cli: Cli, code: str = "R-1", metres: str = "1500") -> dict:
    return cli.ok(
        "fabric-roll",
        "inspect",
        "--key",
        code,
        "--inspected-m",
        metres,
        "--points",
        "30",
        "--length-yards",
        "1640",
        "--width-inches",
        "71",
    )
