"""Generic record engine through the real CLI: CRUD, transitions, roles."""

from __future__ import annotations

from tests.conftest import Cli


def test_buyer_crud_cycle(cli: Cli) -> None:
    created = cli.ok(
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-01",
        "--name",
        "Northwind",
        "--country",
        "DE",
        "--payment-terms-days",
        "45",
    )
    assert created["code"] == "B-01"
    assert created["status"] == "active"
    assert created["payment_terms_days"] == 45
    shown = cli.ok("buyer", "show", "--actor", "amina", "--key", "B-01")
    assert shown["name"] == "Northwind"
    by_id = cli.ok("buyer", "show", "--actor", "amina", "--key", str(created["id"]))
    assert by_id["code"] == "B-01"
    updated = cli.ok("buyer", "update", "--actor", "amina", "--key", "B-01", "--country", "FR")
    assert updated["country"] == "FR"
    listed = cli.ok("buyer", "list", "--actor", "amina")
    assert listed["total"] == 1
    assert listed["rows"][0]["code"] == "B-01"


def test_duplicate_code_refused(cli: Cli) -> None:
    cli.ok("buyer", "create", "--actor", "amina", "--code", "B-01", "--name", "One")
    refused = cli.refused("buyer", "create", "--actor", "amina", "--code", "B-01", "--name", "Two")
    assert refused["error"] == "duplicate_code"


def test_missing_and_bad_input(cli: Cli) -> None:
    refused = cli.refused("buyer", "show", "--actor", "amina", "--key", "NOPE")
    assert refused["error"] == "not_found"
    bad = cli.refused(
        "buyer", "create", "--actor", "amina", "--code", "bad code!", "--name", "X", code=2
    )
    assert bad["error"] == "bad_code"
    bad_email = cli.refused(
        "buyer",
        "create",
        "--actor",
        "amina",
        "--code",
        "B-2",
        "--name",
        "X",
        "--contact-email",
        "not-an-email",
        code=2,
    )
    assert bad_email["error"] == "bad_email"


def test_transitions_guarded(cli: Cli) -> None:
    cli.ok("buyer", "create", "--actor", "amina", "--code", "B-01", "--name", "One")
    held = cli.ok("buyer", "transition", "--actor", "amina", "--key", "B-01", "--to", "on_hold")
    assert held["status"] == "on_hold"
    back = cli.ok("buyer", "transition", "--actor", "amina", "--key", "B-01", "--to", "active")
    assert back["status"] == "active"
    cli.ok("buyer", "transition", "--actor", "amina", "--key", "B-01", "--to", "closed")
    refused = cli.refused(
        "buyer", "transition", "--actor", "amina", "--key", "B-01", "--to", "active"
    )
    assert refused["error"] == "bad_transition"
    assert refused["details"]["allowed"] == []


def test_update_cannot_change_code_or_status(cli: Cli) -> None:
    cli.ok("buyer", "create", "--actor", "amina", "--code", "B-01", "--name", "One")
    # Status and code are not update arguments at all: argparse refuses.
    code, _, stderr = cli.text(
        "buyer", "update", "--actor", "amina", "--key", "B-01", "--status", "closed"
    )
    assert code == 2
    assert "unrecognized" in stderr
    empty = cli.refused("buyer", "update", "--actor", "amina", "--key", "B-01", code=2)
    assert empty["error"] == "empty_update"


def test_reference_resolution_and_missing_ref(factory: Cli) -> None:
    refused = factory.refused(
        "purchase-order",
        "create",
        "--actor",
        "amina",
        "--code",
        "PO-9",
        "--buyer-id",
        "GHOST",
        "--style-id",
        "ST-100",
        "--quantity",
        "10",
        "--unit-price-cents",
        "1.00",
        "--order-date",
        "2026-01-05",
        "--ship-date",
        "2026-04-01",
    )
    assert refused["error"] == "missing_reference"
    by_id = factory.ok(
        "purchase-order",
        "create",
        "--actor",
        "amina",
        "--code",
        "PO-2",
        "--buyer-id",
        "1",
        "--style-id",
        "1",
        "--quantity",
        "10",
        "--unit-price-cents",
        "1.00",
        "--order-date",
        "2026-01-05",
        "--ship-date",
        "2026-04-01",
    )
    assert by_id["buyer_id"] == 1
    assert by_id["unit_price_usd"] == "1.00"


def test_list_search_pagination_and_like_escape(factory: Cli) -> None:
    for index in range(5):
        factory.ok(
            "buyer",
            "create",
            "--actor",
            "amina",
            "--code",
            f"B-1{index}",
            "--name",
            f"Buyer {index} 50%_off",
        )
    page = factory.ok("buyer", "list", "--actor", "amina", "--limit", "2", "--offset", "1")
    assert page["total"] == 6
    assert len(page["rows"]) == 2
    found = factory.ok("buyer", "list", "--actor", "amina", "--search", "50%_off")
    assert found["total"] == 5  # wildcards match literally, not as patterns
    none = factory.ok("buyer", "list", "--actor", "amina", "--search", "50X")
    assert none["total"] == 0
    filtered = factory.ok("buyer", "list", "--actor", "amina", "--status", "on_hold")
    assert filtered["total"] == 0
    bad_limit = factory.refused("buyer", "list", "--actor", "amina", "--limit", "9999", code=2)
    assert bad_limit["error"] == "out_of_range"


def test_actor_permissions(cli: Cli) -> None:
    cli.ok(
        "actor",
        "create",
        "--actor",
        "amina",
        "--code",
        "vera",
        "--name",
        "Vera",
        "--role",
        "viewer",
    )
    cli.ok(
        "actor",
        "create",
        "--actor",
        "amina",
        "--code",
        "sam",
        "--name",
        "Sam",
        "--role",
        "storekeeper",
    )
    denied = cli.refused("buyer", "create", "--actor", "vera", "--code", "B-01", "--name", "One")
    assert denied["error"] == "permission_denied"
    # Storekeeper can create fabric but not buyers or finance records.
    roll = cli.ok(
        "fabric-roll",
        "create",
        "--actor",
        "sam",
        "--code",
        "R-1",
        "--fabric-code",
        "FAB-1",
        "--colour",
        "navy",
        "--width-cm",
        "180",
        "--gsm",
        "180",
        "--length-m",
        "100",
    )
    assert roll["status"] == "received"
    denied_finance = cli.refused(
        "invoice",
        "create",
        "--actor",
        "sam",
        "--code",
        "INV-1",
        "--buyer-id",
        "1",
        "--po-id",
        "1",
        "--amount-cents",
        "10.00",
        "--issued-date",
        "2026-01-05",
        "--due-date",
        "2026-02-05",
    )
    assert denied_finance["error"] == "permission_denied"
    unknown = cli.refused("buyer", "list", "--actor", "ghost")
    assert unknown["error"] == "actor_unknown"
    cli.ok("actor", "transition", "--actor", "amina", "--key", "vera", "--to", "suspended")
    suspended = cli.refused("buyer", "list", "--actor", "vera")
    assert suspended["error"] == "actor_suspended"


def test_money_and_decimal_fields_exact(factory: Cli) -> None:
    style = factory.ok("style", "show", "--actor", "amina", "--key", "ST-100")
    assert style["smv_minutes"] == "12.5"
    assert style["target_cost_cents"] == 450
    assert style["target_cost_usd"] == "4.50"
    fractional = factory.refused(
        "style",
        "create",
        "--actor",
        "amina",
        "--code",
        "ST-2",
        "--name",
        "X",
        "--smv-minutes",
        "5",
        "--target-cost-cents",
        "1.234",
        code=2,
    )
    assert fractional["error"] == "fractional_cents"


def test_text_output_shape(factory: Cli) -> None:
    code, text, _ = factory.text("buyer", "show", "--actor", "amina", "--key", "B-01")
    assert code == 0
    assert "code: B-01" in text
    assert "name: Northwind" in text
    code, text, _ = factory.text("buyer", "list", "--actor", "amina")
    assert code == 0
    assert "total: 1" in text
    assert "code=B-01" in text
