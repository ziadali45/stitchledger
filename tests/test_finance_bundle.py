"""Invoice/shipment finance guards and bundle contract outcomes."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from tests.conftest import Cli


def make_invoice(cli: Cli, code: str = "INV-1", amount: str = "6250.00") -> dict:
    return cli.ok(
        "invoice create",
        code=code,
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents=amount,
        issued_date="2026-04-05",
        due_date="2026-05-20",
    )


def pack(cli: Cli, quantity: int = 1000) -> None:
    cli.ok(
        "carton create",
        code="CTN-1",
        po_id="PO-1",
        colour="navy",
        size_mix="S:M:L 1:2:1",
        quantity=quantity,
        gross_weight_kg="420",
    )


def accept_final(cli: Cli, code: str = "INS-F") -> None:
    cli.ok("inspection create", code=code, po_id="PO-1", kind="final", lot_size=1000, aql="2.5")
    cli.ok(
        "inspection result",
        key=code,
        defects_found=3,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )


def ship(cli: Cli, code: str = "SHP-1", quantity: int = 1000) -> dict:
    return cli.ok(
        "shipment create-guarded",
        code=code,
        po_id="PO-1",
        ship_date="2026-04-01",
        method="sea",
        quantity=quantity,
        tracking_ref="MSKU-123",
    )


def test_invoice_partial_then_full_payment(factory: Cli) -> None:
    invoice = make_invoice(factory)
    assert invoice["status"] == "issued"
    assert invoice["amount_cents"] == 625000
    assert invoice["amount_usd"] == "6250.00"
    part = factory.ok("invoice pay", key="INV-1", amount="2000.00")
    assert part["status"] == "part_paid"
    assert part["paid_cents"] == 200000
    assert part["outstanding_cents"] == 425000
    full = factory.ok("invoice pay", key="INV-1", amount="4250.00")
    assert full["status"] == "paid"
    assert full["outstanding_cents"] == 0
    refused = factory.refused("invoice pay", key="INV-1", amount="0.01")
    assert refused["error"] == "bad_transition"


def test_invoice_overpayment_refused_with_outstanding(factory: Cli) -> None:
    make_invoice(factory, amount="100.00")
    refused = factory.refused("invoice pay", key="INV-1", amount="100.01")
    assert refused["error"] == "overpayment"
    assert refused["details"]["outstanding_cents"] == 10000
    shown = factory.ok("invoice show", key="INV-1")
    assert shown["paid_cents"] == 0
    assert shown["status"] == "issued"


def test_void_invoice_cannot_be_paid(factory: Cli) -> None:
    make_invoice(factory)
    factory.ok("invoice transition", key="INV-1", to="void")
    refused = factory.refused("invoice pay", key="INV-1", amount="1.00")
    assert refused["error"] == "bad_transition"


def test_invoice_ageing_buckets(factory: Cli) -> None:
    make_invoice(factory, "INV-CUR", "100.00")
    factory.ok(
        "invoice create",
        code="INV-OLD",
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents="200.00",
        issued_date="2026-01-01",
        due_date="2026-02-01",
    )
    factory.ok("invoice pay", key="INV-OLD", amount="50.00")
    ageing = factory.ok("invoice ageing", as_of="2026-05-01")
    buckets = {row["bucket"]: row for row in ageing["rows"]}
    assert buckets["current"]["outstanding_cents"] == 10000
    assert buckets["61_90"]["outstanding_cents"] == 15000
    assert buckets["over_90"]["invoices"] == 0
    assert ageing["total_outstanding_cents"] == 25000


def test_buyer_exposure_open_orders_plus_invoices(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    exposure = factory.ok("buyer exposure", key="B-01")
    # PO-1: 1000 pieces at 625c = 625000c open order value.
    assert exposure["open_order_value_cents"] == 625000
    assert exposure["outstanding_invoice_cents"] == 75000
    assert exposure["total_exposure_cents"] == 700000
    assert exposure["total_exposure_usd"] == "7000.00"


def test_shipment_blocked_without_accepted_final_audit(factory: Cli) -> None:
    pack(factory)
    refused = factory.refused(
        "shipment create-guarded", code="SHP-1", po_id="PO-1", ship_date="2026-04-01", quantity=1000
    )
    assert refused["error"] == "aql_reject"
    assert factory.ok("shipment list")["total"] == 0


def test_shipment_blocked_by_rejected_final_audit(factory: Cli) -> None:
    pack(factory)
    factory.ok("inspection create", code="INS-F", po_id="PO-1", kind="final", lot_size=1000)
    factory.ok(
        "inspection result",
        key="INS-F",
        defects_found=30,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    refused = factory.refused(
        "shipment create-guarded", code="SHP-1", po_id="PO-1", ship_date="2026-04-01", quantity=1000
    )
    assert refused["error"] == "aql_reject"
    assert refused["details"]["latest_result"] == "reject"


def test_guarded_shipment_happy_path_and_packed_guard(factory: Cli) -> None:
    pack(factory, 600)
    accept_final(factory)
    too_many = factory.refused(
        "shipment create-guarded", code="SHP-1", po_id="PO-1", ship_date="2026-04-01", quantity=601
    )
    assert too_many["error"] == "insufficient_packed"
    assert too_many["details"]["packed"] == 600
    created = ship(factory, quantity=600)
    assert created["status"] == "booked"
    assert created["tracking_ref"] == "MSKU-123"
    again = factory.refused(
        "shipment create-guarded", code="SHP-2", po_id="PO-1", ship_date="2026-04-02", quantity=1
    )
    assert again["error"] == "insufficient_packed"
    assert again["details"]["already_shipped"] == 600
    reconciliation = factory.ok("purchase-order reconciliation", key="PO-1")
    assert reconciliation["packed"] == 600


def export(factory: Cli, tmp_path: Path) -> Path:
    path = tmp_path / "bundle.json"
    result = factory.ok("bundle export", path=str(path))
    assert result["format"] == "stitchledger.bundle"
    assert result["version"] == 1
    assert result["tables"]["buyers"] == 1
    assert result["tables"]["purchase_orders"] == 1
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    return path


def restamp(data: dict) -> None:
    canonical = json.dumps(data["tables"], sort_keys=True, default=str)
    data["stamp"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_bundle_export_check_and_schema(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    code, payload, _ = factory.run("bundle check", path=str(path))
    # The seeded admin actor is privileged, so check predicts its refusal.
    assert code == 1
    assert payload["valid"] is False
    codes = [row["code"] for row in payload["predicted_refusals"]]
    assert codes == ["bundle_privileged_actor"]
    assert payload["tables"]["styles"] == 1
    schema = factory.ok("bundle schema")
    assert schema["format"] == "stitchledger.bundle"
    assert schema["schema"]["required"] == ["format", "version", "exported_at", "tables", "stamp"]


def test_bundle_import_into_fresh_database_agrees(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh Factory")
    code, payload, _ = fresh.run("bundle import", path=str(path), actor="root-admin")
    assert code == 1  # partial: privileged actor row refused, rest applied
    assert payload["partial"] is True
    assert payload["refused"] == 1
    assert payload["refusals"][0]["code"] == "bundle_privileged_actor"
    assert payload["applied"] >= 10
    buyer = fresh.ok("buyer show", key="B-01", actor="root-admin")
    assert buyer["name"] == "Northwind"
    order = fresh.ok("purchase-order show", key="PO-1", actor="root-admin")
    assert order["quantity"] == 1000
    assert order["unit_price_cents"] == 625
    matrix = fresh.ok("purchase-order matrix-check", key="PO-1", actor="root-admin")
    assert matrix["balanced"] is True
    actors = fresh.ok("actor list", actor="root-admin")
    assert [row["code"] for row in actors["rows"]] == ["root-admin"]


def test_bundle_forged_stamp_refused(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["tables"]["buyers"][0]["name"] = "Forged Buyer"
    path.write_text(json.dumps(data), encoding="utf-8")
    refused = factory.refused("bundle check", path=str(path))
    assert refused["error"] == "bundle_contract_mismatch"
    assert "stamp" in refused["message"]


def test_bundle_contract_schema_violations(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"format": "other", "version": 9}), encoding="utf-8")
    refused = factory.refused("bundle check", path=str(path))
    assert refused["error"] == "bundle_contract_mismatch"
    path.write_text("not json", encoding="utf-8")
    unreadable = factory.refused("bundle check", path=str(path), expect=2)
    assert unreadable["error"] == "bundle_unreadable"
    missing = factory.refused("bundle check", path=str(tmp_path / "nope.json"), expect=2)
    assert missing["error"] == "bundle_missing"


def test_bundle_audit_history_and_unknown_table_refused(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["tables"]["audit_log"] = [{"actor": "amina", "action": "buyer.create", "entity": "buyers"}]
    data["tables"]["secret_table"] = [{"id": 1}]
    restamp(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    code, payload, _ = factory.run("bundle check", path=str(path))
    assert code == 1
    codes = {row["code"] for row in payload["predicted_refusals"]}
    assert "bundle_audit_history" in codes
    assert "bundle_unknown_table" in codes
    code, payload, _ = factory.run("bundle import", path=str(path))
    assert code == 1
    import_codes = {row["code"] for row in payload["refusals"]}
    assert "bundle_audit_history" in import_codes
    assert "bundle_unknown_table" in import_codes


def test_bundle_bad_row_values_refused_per_row(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["tables"]["buyers"].append(
        {
            "id": 99,
            "code": "bad code!",
            "name": "Broken",
            "country": "",
            "currency": "USD",
            "contact_email": "",
            "payment_terms_days": 30,
            "status": "active",
        }
    )
    restamp(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    fresh = Cli(tmp_path / "fresh2.db")
    fresh.ok("init", actor_name="root-admin", name="Root")
    code, payload, _ = fresh.run("bundle import", path=str(path), actor="root-admin")
    assert code == 1
    buyer_refusals = [r for r in payload["refusals"] if r["table"] == "buyers"]
    assert len(buyer_refusals) == 1
    assert buyer_refusals[0]["code"] == "bad_code"
    assert fresh.ok("buyer list", actor="root-admin")["total"] == 1
