"""More workflow outcomes: cutting, packing, choices and re-import."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import Cli, accept_final, inspect_roll_ok, pack, reserve


def test_cut_plan_lifecycle_and_bundle_short(factory: Cli) -> None:
    plan = factory.ok(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        efficiency_bp=8200,
        planned_qty=1000,
    )
    assert plan["status"] == "planned"
    assert plan["efficiency_bp"] == 8200
    short = factory.refused("cut-plan start", key="CP-1")
    assert short["error"] == "lay_fabric_short"
    assert short["details"]["shortfall_m"] == "520.00"
    inspect_roll_ok(factory)
    reserve(factory, "RES-1", "520")
    started = factory.ok("cut-plan start", key="CP-1")
    assert started["status"] == "cutting"
    assert started["fabric_demand_m"] == "520.00"
    assert started["committed_m"] == "520"
    factory.ok(
        "bundle create", code="BND-1", cut_plan_id="CP-1", colour="navy", size="M", quantity=40
    )
    factory.ok("bundle transition", key="BND-1", to="short")
    shortages = factory.ok("report run", name="bundle-shortages", as_of="2026-04-10")
    assert shortages["rows"][0]["colour"] == "navy"
    assert shortages["rows"][0]["pieces"] == 40
    refused = factory.refused("bundle move", key="BND-1", to_stage="sewing")
    assert refused["error"] == "bad_transition"
    factory.ok("cut-plan transition", key="CP-1", to="cut")
    refused = factory.refused("cut-plan transition", key="CP-1", to="planned")
    assert refused["error"] == "bad_transition"


def test_shipment_and_carton_transition_guards(factory: Cli) -> None:
    # Shipment create is the guarded release path: no accepted final audit
    # and nothing packed means refusal, not a booked shipment.
    blocked = factory.refused(
        "shipment create",
        code="SHP-1",
        po_id="PO-1",
        ship_date="2026-04-01",
        method="air",
        quantity=10,
    )
    assert blocked["error"] == "aql_reject"
    pack(factory, 10)
    accept_final(factory)
    factory.ok(
        "shipment create",
        code="SHP-1",
        po_id="PO-1",
        ship_date="2026-04-01",
        method="air",
        quantity=10,
    )
    skip = factory.refused("shipment transition", key="SHP-1", to="delivered")
    assert skip["error"] == "bad_transition"
    for target in ("loaded", "in_transit", "delivered"):
        moved = factory.ok("shipment transition", key="SHP-1", to=target)
        assert moved["status"] == target
    schedule = factory.ok("report run", name="shipment-schedule", as_of="2026-04-10")
    assert schedule["rows"] == []  # delivered shipments leave the schedule


@pytest.mark.parametrize(
    ("command", "fields"),
    [
        (
            "style create",
            {"code": "ST-X", "name": "X", "category": "spacesuit", "smv_minutes": "5"},
        ),
        (
            "bom-line create",
            {
                "style_id": "ST-100",
                "item_kind": "glue",
                "item_code": "G-1",
                "consumption": "1",
                "unit": "piece",
            },
        ),
        (
            "operation create",
            {"style_id": "ST-100", "seq": 9, "name": "X", "machine": "laser", "smv_minutes": "1"},
        ),
        ("inspection create", {"code": "INS-X", "po_id": "PO-1", "kind": "xray", "lot_size": 10}),
        (
            "certificate create",
            {
                "code": "CERT-X",
                "kind": "vibes",
                "issuer": "X",
                "issued_date": "2026-01-01",
                "expiry_date": "2027-01-01",
            },
        ),
        (
            "shipment create",
            {
                "code": "SHP-X",
                "po_id": "PO-1",
                "ship_date": "2026-04-01",
                "method": "teleport",
                "quantity": 1,
            },
        ),
        ("buyer create", {"code": "B-X", "name": "X", "currency": "BTC"}),
        ("actor create", {"code": "x1", "name": "X", "role": "overlord"}),
    ],
)
def test_choice_fields_refuse_unknown_values(
    factory: Cli, command: str, fields: dict[str, object]
) -> None:
    code, _, stderr = factory.text(command, **fields)
    assert code == 2
    assert "invalid choice" in stderr


def test_production_entry_update_corrects_counts(factory: Cli) -> None:
    entry = factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date="2026-03-02",
        hour=9,
        produced=100,
        defects=5,
        operators_present=25,
    )
    updated = factory.ok("production-entry update", key=str(entry["id"]), produced=120, defects=3)
    assert updated["produced"] == 120
    assert updated["defects"] == 3
    efficiency = factory.ok("sewing-line efficiency", key="L-1", as_of="2026-03-02")
    assert efficiency["produced"] == 120
    assert efficiency["dhu"] == "2.50"


def test_bundle_reimport_refuses_duplicate_rows(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bundle.json"
    factory.ok("bundle export", path=str(path))
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root")
    first_code, first, _ = fresh.run("bundle import", path=str(path), actor="root-admin")
    assert first_code == 1
    assert first["applied"] >= 10
    second_code, second, _ = fresh.run("bundle import", path=str(path), actor="root-admin")
    assert second_code == 1
    assert second["applied"] == 0
    assert second["refused"] >= 10
    codes = {row["code"] for row in second["refusals"]}
    assert "bundle_privileged_actor" in codes
    # Business data unchanged by the refused re-import.
    assert fresh.ok("buyer list", actor="root-admin")["total"] == 1
    assert fresh.ok("purchase-order list", actor="root-admin")["total"] == 1


def test_export_overwrites_atomically(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bundle.json"
    path.write_text("stale contents", encoding="utf-8")
    exported = factory.ok("bundle export", path=str(path))
    assert exported["rows"] >= 10
    assert "stale contents" not in path.read_text(encoding="utf-8")
    check_code, check, _ = factory.run("bundle check", path=str(path))
    assert check_code == 1  # privileged actor prediction only
    assert check["tables"]["buyers"] == 1


def test_reservation_expiry_transition(factory: Cli) -> None:
    inspect_roll_ok(factory)
    factory.ok("reservation create", code="RSV-1", po_id="PO-1", roll_id="R-1", metres="100")
    expired = factory.ok("reservation transition", key="RSV-1", to="expired")
    assert expired["status"] == "expired"
    refused = factory.refused("reservation issue", key="RSV-1")
    assert refused["error"] == "bad_transition"
    # Expiry resyncs the roll in the same transaction: status returns to
    # inspected (not stale reserved) and the metres can be re-reserved.
    position = factory.ok("fabric-roll position", key="R-1")
    assert position["status"] == "inspected"
    assert position["held_m"] == "0"
    assert position["free_m"] == "1500"
    again = factory.ok(
        "reservation create", code="RSV-2", po_id="PO-1", roll_id="R-1", metres="1500"
    )
    assert again["status"] == "held"
    assert factory.ok("fabric-roll position", key="R-1")["status"] == "reserved"


def test_invoice_overdue_transition_and_ageing(factory: Cli) -> None:
    factory.ok(
        "invoice create",
        code="INV-1",
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents="500.00",
        issued_date="2026-01-05",
        due_date="2026-02-19",
    )
    factory.ok("invoice transition", key="INV-1", to="overdue")
    ageing = factory.ok("invoice ageing", as_of="2026-04-10")
    buckets = {row["bucket"]: row for row in ageing["rows"]}
    assert buckets["31_60"]["outstanding_cents"] == 50000
    paid = factory.ok("invoice pay", key="INV-1", amount="500.00")
    assert paid["status"] == "paid"
    ageing = factory.ok("invoice ageing", as_of="2026-04-10")
    assert ageing["total_outstanding_cents"] == 0


def test_tna_blocked_and_waived_tasks(factory: Cli) -> None:
    generated = factory.ok("purchase-order tna-generate", key="PO-1")
    first, second = generated["rows"][0], generated["rows"][1]
    factory.ok("tna-task transition", key=str(first["id"]), to="blocked")
    factory.ok("tna-task transition", key=str(second["id"]), to="waived")
    code, status, _ = factory.run("purchase-order tna-status", key="PO-1", as_of="2026-04-10")
    assert code == 1  # late verdict is a negative answer
    assert status["overdue"] == 11  # waived task no longer counts overdue
    factory.ok("tna-task transition", key=str(first["id"]), to="done")
    code, status, _ = factory.run("purchase-order tna-status", key="PO-1", as_of="2026-04-10")
    assert code == 1
    assert status["done"] == 1
    assert status["overdue"] == 10
