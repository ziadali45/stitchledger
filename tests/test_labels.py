"""Label and barcode outcomes: check digits, serial ranges, plan."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.conftest import Cli

from stitchledger.domain_labels import gs1_check_digit, payload_text
from stitchledger.engine import run_calc
from stitchledger.errors import StitchError


def batch(cli: Cli, code: str = "LB-1", **overrides: object) -> dict:
    fields: dict[str, object] = {
        "code": code,
        "po_id": "PO-1",
        "kind": "carton",
        "prefix": "CTN",
        "start_serial": 1,
        "label_count": 100,
    }
    fields.update(overrides)
    return cli.ok("label-batch create", **fields)


def test_gs1_check_digit_known_values() -> None:
    assert gs1_check_digit("03600029145") == 2
    assert gs1_check_digit("01234567890") == 5
    with pytest.raises(StitchError):
        gs1_check_digit("12345")


def test_register_upc_from_body_computes_check_digit(factory: Cli) -> None:
    record = factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="03600029145",
    )
    assert record["upc"] == "036000291452"
    assert record["check_digit"] == 2


def test_register_upc_full_verified_and_bad_digit_refused(factory: Cli) -> None:
    record = factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="036000291452",
    )
    assert record["upc"] == "036000291452"
    refused = factory.refused(
        "barcode-assignment create",
        code="BC-2",
        style_id="ST-100",
        colour="navy",
        size="L",
        upc_input="036000291453",
    )
    assert refused["error"] == "bad_check_digit"
    assert refused["details"]["expected_check_digit"] == 2
    short = factory.refused(
        "barcode-assignment create",
        code="BC-3",
        style_id="ST-100",
        colour="navy",
        size="S",
        upc_input="12345",
        expect=2,
    )
    assert short["error"] == "bad_upc"


def test_upc_reuse_and_size_uniqueness(factory: Cli) -> None:
    factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="03600029145",
    )
    reuse = factory.refused(
        "barcode-assignment create",
        code="BC-2",
        style_id="ST-100",
        colour="black",
        size="M",
        upc_input="03600029145",
    )
    assert reuse["error"] == "upc_in_use"
    same_size = factory.refused(
        "barcode-assignment create",
        code="BC-3",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="01234567890",
    )
    assert same_size["error"] == "integrity_error"


def test_barcode_validate_command(factory: Cli) -> None:
    ok = factory.ok("barcode validate", upc="036000291452")
    assert ok["valid"] is True
    code, payload, _ = factory.run("barcode", "validate", "--upc", "036000291453")
    assert code == 1
    assert payload["expected_check_digit"] == 2
    code, payload, _ = factory.run("barcode", "validate", "--upc", "ABC")
    assert code == 1
    assert payload["reason"] == "not 12 digits"


def test_serial_overlap_refused_and_void_frees_range(factory: Cli) -> None:
    first = batch(factory)
    assert first["end_serial"] == 100
    assert first["first_payload"] == payload_text("CTN", 1)
    overlap = factory.refused(
        "label-batch create",
        code="LB-2",
        po_id="PO-1",
        kind="carton",
        prefix="CTN",
        start_serial=100,
        label_count=50,
    )
    assert overlap["error"] == "serial_overlap"
    assert overlap["details"]["conflicting_batch"] == "LB-1"
    adjacent = batch(factory, "LB-2", start_serial=101, label_count=50)
    assert adjacent["end_serial"] == 150
    other_prefix = batch(factory, "LB-3", prefix="PLB", start_serial=1, label_count=10)
    assert other_prefix["prefix"] == "PLB"
    factory.ok("label-batch void", key="LB-2", reason="printer jam, range scrapped")
    reused = batch(factory, "LB-4", start_serial=101, label_count=50)
    assert reused["status"] == "issued"


def test_print_and_payload_range(factory: Cli) -> None:
    batch(factory)
    payload = factory.ok("label-batch payload", key="LB-1", serial=42)
    assert payload["payload"] == payload_text("CTN", 42)
    outside = factory.refused("label-batch payload", key="LB-1", serial=101)
    assert outside["error"] == "serial_out_of_range"
    assert outside["details"]["end_serial"] == 100
    printed = factory.ok("label-batch print", key="LB-1")
    assert printed["status"] == "printed"
    assert printed["last_payload"] == payload_text("CTN", 100)
    again = factory.refused("label-batch print", key="LB-1")
    assert again["error"] == "bad_transition"
    applied = factory.ok("label-batch transition", key="LB-1", to="applied")
    assert applied["status"] == "applied"
    void_late = factory.refused("label-batch void", key="LB-1", reason="too late")
    assert void_late["error"] == "bad_transition"


def test_generic_transition_cannot_print_or_void(factory: Cli) -> None:
    batch(factory)
    code, _, _ = factory.run("label-batch", "transition", "--key", "LB-1", "--to", "printed")
    assert code == 2
    code, _, _ = factory.run("label-batch", "transition", "--key", "LB-1", "--to", "void")
    assert code == 2


def test_serial_audit_gaps(factory: Cli) -> None:
    batch(factory)
    batch(factory, "LB-2", start_serial=151, label_count=50)
    code, audit, _ = factory.run("label", "audit", "--prefix", "CTN")
    assert code == 1
    assert audit["gaps"] == [{"from_serial": 101, "to_serial": 150}]
    assert audit["live_labels"] == 150
    batch(factory, "LB-3", start_serial=101, label_count=50)
    audit = factory.ok("label audit", prefix="ctn")
    assert audit["verdict"] == "contiguous"
    assert audit["live_labels"] == 200


def test_label_plan_shortfall_and_cover(factory: Cli) -> None:
    code, plan, _ = factory.run("label", "plan", "--key", "PO-1", "--pieces-per-carton", "25")
    assert code == 1
    assert plan["cartons"] == 40
    assert set(plan["short_kinds"]) == {"carton", "piece", "hangtag", "poly_bag"}
    batch(factory, "LB-C", kind="carton", prefix="CTN", start_serial=1, label_count=40)
    batch(factory, "LB-P", kind="piece", prefix="PCS", start_serial=1, label_count=1000)
    batch(factory, "LB-H", kind="hangtag", prefix="HTG", start_serial=1, label_count=1000)
    batch(factory, "LB-B", kind="poly_bag", prefix="PLB", start_serial=1, label_count=999)
    code, plan, _ = factory.run("label", "plan", "--key", "PO-1", "--pieces-per-carton", "25")
    assert code == 1
    assert plan["short_kinds"] == ["poly_bag"]
    batch(factory, "LB-B2", kind="poly_bag", prefix="PLB", start_serial=1000, label_count=1)
    plan = factory.ok("label plan", key="PO-1", pieces_per_carton=25)
    assert plan["verdict"] == "covered"


def test_label_reports(factory: Cli) -> None:
    batch(factory)
    factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="03600029145",
    )
    by_kind = factory.ok("report run", name="labels-by-kind", as_of="2026-03-20")
    assert by_kind["rows"][0]["labels"] == 100
    assert by_kind["rows"][0]["last_serial"] == 100
    assignments = factory.ok("report run", name="barcode-assignments", as_of="2026-03-20")
    assert assignments["rows"][0]["colours"] == 1
    open_batches = factory.ok("report run", name="label-batches-open", as_of="2026-03-20")
    assert open_batches["rows"][0]["end_serial"] == 100


def test_label_calculators() -> None:
    rolls = run_calc("label-roll-usage", {"labels": 1000, "labels_per_roll": 500, "waste_bp": 200})
    assert rolls["usable_per_roll"] == 490
    assert rolls["rolls"] == 3
    assert rolls["waste_labels"] == 500
    capacity = run_calc(
        "serial-capacity", {"start_serial": 1, "end_serial": 10000, "daily_labels": 250}
    )
    assert capacity["days_of_supply"] == 40
    assert capacity["verdict"] == "ample"
    waste = run_calc("print-waste", {"printed": 1000, "misprints": 30, "cost_cents_per_label": 3})
    assert waste["waste_pct"] == Decimal("3.00")
    assert waste["verdict"] == "excess_waste"
    hangtag = run_calc(
        "hangtag-cost",
        {
            "quantity": 1000,
            "ticket_cents": 4,
            "sticker_cents": 1,
            "pin_cents": 2,
            "labour_cents_per_garment": 3,
        },
    )
    assert hangtag["per_garment_cents"] == 10
    assert hangtag["total_usd"] == "100.00"
    with pytest.raises(StitchError):
        run_calc("label-roll-usage", {"labels": 10, "labels_per_roll": 100, "waste_bp": 10000})
