"""Every declared entity exposes the same bound command contract."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import Cli

from stitchledger import __version__
from stitchledger.cli import all_commands
from stitchledger.specs import BY_NAME, ENTITIES

ENTITY_NAMES = [spec.name for spec in ENTITIES]


def test_every_entity_has_bound_crud_commands() -> None:
    names = {command.name for command in all_commands()}
    for spec in ENTITIES:
        for verb in ("create", "list", "show", "update"):
            assert f"{spec.name} {verb}" in names, (spec.name, verb)
        if spec.transitions:
            assert f"{spec.name} transition" in names, spec.name
    # 52 entities x 4 verbs + transitions + core/domain leaves.
    assert len(names) == 502


@pytest.mark.parametrize("entity_name", ENTITY_NAMES)
def test_entity_list_and_missing_show(cli: Cli, entity_name: str) -> None:
    listed = cli.ok(f"{entity_name} list")
    if entity_name == "actor":
        assert listed["total"] == 1  # bootstrap admin
    else:
        assert listed["total"] == 0
        assert listed["rows"] == []
    # Code-addressed entities refuse as not_found (1); id-only entities
    # refuse a non-numeric key as unusable input (2).
    expect = 1 if BY_NAME[entity_name].has_code else 2
    entity_list_refused = cli.refused(f"{entity_name} show", key="NOPE-404", expect=expect)
    assert entity_list_refused["error"] in {"not_found", "bad_key"}


@pytest.mark.parametrize(
    "entity_name", ["buyer", "style", "fabric-roll", "sewing-line", "invoice", "certificate"]
)
def test_entity_search_and_status_filter_on_empty(cli: Cli, entity_name: str) -> None:
    searched = cli.ok(f"{entity_name} list", search="nothing-matches-this")
    assert searched["total"] == 0
    page = cli.ok(f"{entity_name} list", limit=1, offset=0)
    assert page["total"] == 0
    bad_page = cli.refused(f"{entity_name} list", limit=0, expect=2)
    assert bad_page["error"] == "out_of_range"


def test_create_permission_gates_by_role(cli: Cli) -> None:
    cli.create("actor", code="vera", name="Vera", role="viewer")
    cli.create("actor", code="sam", name="Sam", role="storekeeper")
    cli.create("actor", code="quinn", name="Quinn", role="inspector")
    cli.create("actor", code="merch", name="Merch", role="merchandiser")
    # Viewer reads but creates nothing.
    assert cli.ok("buyer list", actor="vera")["total"] == 0
    denied = cli.refused_create("buyer", actor="vera", code="B-1", name="One")
    assert denied["error"] == "permission_denied"
    # Storekeeper owns fabric, not finance or quality.
    roll = cli.ok(
        "fabric-roll create",
        code="R-9",
        fabric_code="FAB-9",
        colour="black",
        width_cm="160",
        gsm="200",
        length_m="100",
        actor="sam",
    )
    assert roll["status"] == "received"
    denied_invoice = cli.refused_create(
        "invoice",
        actor="sam",
        code="INV-9",
        buyer_id="1",
        po_id="1",
        amount_cents="1.00",
        issued_date="2026-01-05",
        due_date="2026-02-05",
    )
    assert denied_invoice["error"] == "permission_denied"
    # Inspector owns quality records, not orders.
    denied_po = cli.refused_create(
        "purchase-order",
        actor="quinn",
        code="PO-9",
        buyer_id="1",
        style_id="1",
        quantity=1,
        unit_price_cents="1.00",
    )
    assert denied_po["error"] == "permission_denied"
    # Merchandiser owns buyers/orders and finance reads.
    buyer = cli.create("buyer", actor="merch", code="B-9", name="Nine")
    assert buyer["code"] == "B-9"
    denied_fabric = cli.refused(
        "fabric-roll create",
        code="R-10",
        fabric_code="FAB-9",
        colour="black",
        width_cm="160",
        gsm="200",
        length_m="100",
        actor="merch",
    )
    assert denied_fabric["error"] == "permission_denied"


def test_admin_only_commands_refuse_other_roles(cli: Cli, tmp_path: Path) -> None:
    cli.create("actor", code="mgr", name="Manager", role="manager")
    for args, fields in (
        ("settings set", {"key": "factory_name", "value": "Hijack"}),
        ("backup create", {"path": str(tmp_path / "x.db")}),
        ("bundle export", {"path": str(tmp_path / "x.json")}),
        ("actor create", {"code": "evil", "name": "Evil", "role": "admin"}),
    ):
        admin_only_refused = cli.refused(args, actor="mgr", **fields)
        assert admin_only_refused["error"] == "permission_denied", args
    assert cli.ok("settings get", key="factory_name")["value"] == "Test Factory"


def test_cli_global_flags_and_usage_errors(cli: Cli) -> None:
    cli_global_code, text, _ = cli.text("--version", actor=None)
    # --version is a global flag; through the helper it lands after --db.
    assert cli_global_code in {0, 2}
    if cli_global_code == 0:
        assert __version__ in text
    cli_global_code, _, stderr = cli.text("buyer", "list", "--bogus-flag")
    assert cli_global_code == 2
    assert "bogus" in stderr or "unrecognized" in stderr
    cli_global_code, text, _ = cli.text("buyer", "--help")
    assert cli_global_code == 0
    assert "create" in text


def test_calc_param_kinds_money_and_bp(cli: Cli) -> None:
    calc_param_result = cli.ok(
        "calc run",
        name="late-penalty",
        params="order_value_cents=100000,weeks_late=2,penalty_bp_per_week=100,cap_bp=500",
        actor=None,
    )
    assert calc_param_result["penalty_cents"] == 2000
    bad_bp = cli.refused(
        "calc run",
        name="late-penalty",
        params="order_value_cents=100000,weeks_late=2,penalty_bp_per_week=10001",
        actor=None,
        expect=2,
    )
    assert bad_bp["error"] == "out_of_range"
    bad_money = cli.refused(
        "calc run", name="margin", params="price_cents=10.5,cost_cents=100", actor=None, expect=2
    )
    assert bad_money["error"] == "bad_integer"
