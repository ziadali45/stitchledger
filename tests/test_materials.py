"""Fabric-test verdicts, shade allocation and remnant outcomes."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli, inspect_roll_ok, reserve

from stitchledger.domain_materials import test_verdict as verdict_of


@pytest.mark.parametrize(
    ("kind", "result", "limit", "expected"),
    [
        ("shrinkage", "-3.5", "4", "pass"),
        ("shrinkage", "-4.5", "4", "fail"),
        ("colourfastness", "4", "4", "pass"),
        ("colourfastness", "3.5", "4", "fail"),
        ("ph", "7.8", "1", "pass"),
        ("ph", "8.5", "1", "fail"),
        ("formaldehyde", "75", "75", "pass"),
        ("formaldehyde", "76", "75", "fail"),
    ],
)
def test_verdict_rules(kind: str, result: str, limit: str, expected: str) -> None:
    assert verdict_of(kind, Decimal(result), Decimal(limit)) == expected


def make_test(factory: Cli, code: str, kind: str, result: str, limit: str) -> dict:
    return factory.ok(
        "fabric-test create",
        code=code,
        roll_id="R-1",
        kind=kind,
        result_value=result,
        limit_value=limit,
    )


def test_fabric_test_close_derives_verdict(factory: Cli) -> None:
    created = make_test(factory, "FT-1", "shrinkage", "-3.5", "4")
    assert created["verdict"] == "pending"
    assert created["status"] == "open"
    closed = factory.ok("fabric-test verdict", key="FT-1")
    assert closed["verdict"] == "pass"
    assert closed["status"] == "closed"
    assert closed["roll"] == "R-1"
    refused = factory.refused("fabric-test verdict", key="FT-1")
    assert refused["error"] == "bad_transition"


def test_roll_test_summary_latest_per_kind(factory: Cli) -> None:
    make_test(factory, "FT-1", "shrinkage", "-5", "4")
    factory.ok("fabric-test verdict", key="FT-1")
    code, payload, _ = factory.run("fabric-roll tests", key="R-1")
    assert code == 1
    assert payload["verdict"] == "fail"
    assert payload["failures"] == ["shrinkage"]
    # A passing retest supersedes the earlier failure for that kind.
    make_test(factory, "FT-2", "shrinkage", "-2", "4")
    factory.ok("fabric-test verdict", key="FT-2")
    make_test(factory, "FT-3", "colourfastness", "4", "4")
    factory.ok("fabric-test verdict", key="FT-3")
    summary = factory.ok("fabric-roll tests", key="R-1")
    assert summary["verdict"] == "pass"
    assert summary["kinds_tested"] == ["colourfastness", "shrinkage"]


def test_roll_untested_summary(factory: Cli) -> None:
    summary = factory.ok("fabric-roll tests", key="R-1")
    assert summary["verdict"] == "untested"
    assert summary["latest"] == []


def add_roll(factory: Cli, code: str, lot: str, metres: str) -> None:
    factory.ok(
        "fabric-roll create",
        code=code,
        fabric_code="FAB-1",
        colour="navy",
        shade_lot=lot,
        width_cm="180",
        gsm="180",
        length_m=metres,
    )
    inspect_roll_ok(factory, code=code, metres=metres)


def test_shade_plan_prefers_single_covering_lot(factory: Cli) -> None:
    inspect_roll_ok(factory)  # R-1, lot S1, 1500 m free
    add_roll(factory, "R-2", "S2", "400")
    add_roll(factory, "R-3", "S2", "400")
    plan = factory.ok("fabric shade-plan", fabric_code="FAB-1", colour="navy", required_m="700")
    # S2 (800 free) covers with less surplus than S1 (1500): best fit wins.
    assert plan["verdict"] == "covered"
    assert plan["shade_lots"] == ["S2"]
    assert plan["mixed_shade"] is False
    assert [(row["roll"], row["metres"]) for row in plan["plan"]] == [
        ("R-2", "400"),
        ("R-3", "300"),
    ]


def test_shade_plan_short_without_mixing(factory: Cli) -> None:
    inspect_roll_ok(factory)
    add_roll(factory, "R-2", "S2", "400")
    code, payload, _ = factory.run(
        "fabric shade-plan", fabric_code="FAB-1", colour="navy", required_m="1600"
    )
    assert code == 1
    assert payload["verdict"] == "short"
    assert payload["largest_lot_m"] == "1500"
    assert payload["total_free_m"] == "1900"
    assert payload["shortfall_m"] == "100"
    mixed = factory.ok(
        "fabric shade-plan",
        fabric_code="FAB-1",
        colour="navy",
        required_m="1600",
        allow_mixed_shade=True,
    )
    assert mixed["mixed_shade"] is True
    assert mixed["shade_lots"] == ["S1", "S2"]
    assert sum(Decimal(row["metres"]) for row in mixed["plan"]) == Decimal("1600")


def test_shade_plan_respects_reservations(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1400")
    code, payload, _ = factory.run(
        "fabric shade-plan", fabric_code="FAB-1", colour="navy", required_m="200"
    )
    assert code == 1
    assert payload["total_free_m"] == "100"
    assert payload["shortfall_m"] == "100"


def test_remnant_return_and_stock(factory: Cli) -> None:
    inspect_roll_ok(factory)
    refused = factory.refused("remnant return", key="R-1", code="REM-1", metres="10")
    assert refused["error"] == "roll_not_issued"
    reserve(factory, "RSV-1", "1000")
    factory.ok("reservation issue", key="RSV-1")
    remnant = factory.ok("remnant return", key="R-1", code="REM-1", metres="120.5")
    assert remnant["status"] == "available"
    assert remnant["colour"] == "navy"
    assert remnant["shade_lot"] == "S1"
    refused = factory.refused("remnant return", key="R-1", code="REM-2", metres="900")
    assert refused["error"] == "remnant_exceeds_issued"
    assert refused["details"]["issued_m"] == "1000"
    stock = factory.ok("remnant stock", colour="navy")
    assert stock["total_available_m"] == "120.5"
    assert stock["rows"][0]["pieces"] == 1
    empty = factory.ok("remnant stock", colour="white")
    assert empty["rows"] == []
    assert empty["total_available_m"] == "0"
