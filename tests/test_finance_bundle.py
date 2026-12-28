"""Invoice/shipment finance guards and bundle contract outcomes."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from tests.conftest import HAS_FCHMOD, Cli, accept_final, make_invoice, pack, ship


def test_invoice_partial_then_full_payment(factory: Cli) -> None:
    invoice = make_invoice(factory)
    assert invoice["status"] == "issued"
    assert invoice["amount_cents"] == 625000
    assert invoice["amount_amount"] == "6250.00" and invoice["currency"] == "USD"
    part = factory.ok("invoice pay", key="INV-1", amount="2000.00")
    assert part["status"] == "part_paid"
    assert part["paid_cents"] == 200000
    assert part["outstanding_cents"] == 425000
    full = factory.ok("invoice pay", key="INV-1", amount="4250.00")
    assert full["status"] == "paid"
    assert full["outstanding_cents"] == 0
    factory.refused("invoice pay", key="INV-1", amount="0.01", error="bad_transition")


def test_invoice_overpayment_refused_with_outstanding(factory: Cli) -> None:
    make_invoice(factory, amount="100.00")
    invoice_overpayment_refused = factory.refused(
        "invoice pay", key="INV-1", amount="100.01", error="overpayment"
    )
    assert invoice_overpayment_refused["details"]["outstanding_cents"] == 10000
    shown = factory.ok("invoice show", key="INV-1")
    assert shown["paid_cents"] == 0
    assert shown["status"] == "issued"


def test_void_invoice_cannot_be_paid(factory: Cli, invoice_made: Cli) -> None:
    factory.ok("invoice transition", key="INV-1", to="void")
    factory.refused("invoice pay", key="INV-1", amount="1.00", error="bad_transition")


def test_invoice_ageing_buckets(factory: Cli) -> None:
    make_invoice(factory, "INV-CUR", "100.00")
    factory.invoice(
        "INV-OLD", amount_cents="200.00", issued_date="2026-01-01", due_date="2026-02-01"
    )
    factory.ok("invoice pay", key="INV-OLD", amount="50.00")
    ageing = factory.ok("invoice ageing", as_of="2026-05-01")
    buckets = {row["bucket"]: row for row in ageing["rows"]}
    assert buckets["current"]["outstanding_cents_by_currency"] == {"USD": 10000}
    assert buckets["61_90"]["outstanding_cents_by_currency"] == {"USD": 15000}
    assert buckets["over_90"]["invoices"] == 0
    assert ageing["total_outstanding_cents_by_currency"] == {"USD": 25000}


def test_buyer_exposure_open_orders_plus_invoices(factory: Cli) -> None:
    make_invoice(factory, amount="1000.00")
    factory.ok("invoice pay", key="INV-1", amount="250.00")
    exposure = factory.ok("buyer exposure", key="B-01")
    # PO-1: 1000 pieces at 625c = 625000c open order value.
    assert exposure["open_order_value_cents"] == 625000
    assert exposure["outstanding_invoice_cents"] == 75000
    assert exposure["total_exposure_cents"] == 700000
    assert exposure["total_exposure_amount"] == "7000.00"


def test_shipment_blocked_without_accepted_final_audit(factory: Cli, packed: Cli) -> None:
    factory.refused_create("shipment", code="SHP-1", error="aql_reject")
    assert factory.ok("shipment list")["total"] == 0


def test_shipment_blocked_by_rejected_final_audit(factory: Cli, packed: Cli) -> None:
    factory.inspection("INS-F")
    factory.ok(
        "inspection result",
        key="INS-F",
        defects_found=30,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    shipment_blocked_refused = factory.refused_create("shipment", code="SHP-1", error="aql_reject")
    assert shipment_blocked_refused["details"]["latest_result"] == "reject"


def test_guarded_shipment_happy_path_and_packed_guard(factory: Cli) -> None:
    pack(factory, 600)
    accept_final(factory)
    too_many = factory.refused_create("shipment", code="SHP-1", quantity=601)
    assert too_many["error"] == "insufficient_packed"
    assert too_many["details"]["packed"] == 600
    created = ship(factory, quantity=600)
    assert created["status"] == "booked"
    assert created["tracking_ref"] == "MSKU-123"
    again = factory.refused_create("shipment", code="SHP-2", ship_date="2026-04-02", quantity=1)
    assert again["error"] == "insufficient_packed"
    assert again["details"]["already_shipped"] == 600
    reconciliation = factory.ok("purchase-order reconciliation", key="PO-1")
    assert reconciliation["packed"] == 600


def export(factory: Cli, tmp_path: Path) -> Path:
    path = tmp_path / "bundle.json"
    export_result = factory.ok("bundle export", path=str(path))
    assert export_result["format"] == "stitchledger.bundle"
    assert export_result["version"] == 1
    assert export_result["tables"]["buyers"] == 1
    assert export_result["tables"]["purchase_orders"] == 1
    if HAS_FCHMOD:
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    return path


def restamp(data: dict) -> None:
    canonical = json.dumps(data["tables"], sort_keys=True, default=str)
    data["stamp"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_bundle_export_check_and_schema(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    bundle_export_code, bundle_export_payload, _ = factory.run("bundle check", path=str(path))
    # Simulation against the source database predicts the privileged
    # actor refusal plus a duplicate refusal for every seeded row.
    assert bundle_export_code == 1
    assert bundle_export_payload["valid"] is False
    assert bundle_export_payload["simulated"] is True
    assert bundle_export_payload["predicted_applied"] == 0
    codes = [row["code"] for row in bundle_export_payload["predicted_refusals"]]
    assert codes[0] == "bundle_privileged_actor"
    assert set(codes[1:]) == {"integrity_error"}
    assert bundle_export_payload["tables"]["styles"] == 1
    schema = factory.ok("bundle schema")
    assert schema["format"] == "stitchledger.bundle"
    assert schema["schema"]["required"] == ["format", "version", "exported_at", "tables", "stamp"]


def test_bundle_import_into_fresh_database_agrees(factory: Cli, tmp_path: Path) -> None:
    path = export(factory, tmp_path)
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh Factory")
    bundle_import_payload = fresh.negative(
        "bundle import", path=str(path), actor="root-admin"
    )  # partial: privileged actor row refused, rest applied
    assert bundle_import_payload["partial"] is True
    assert bundle_import_payload["refused"] == 1
    assert bundle_import_payload["refusals"][0]["code"] == "bundle_privileged_actor"
    assert bundle_import_payload["applied"] >= 10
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
    bundle_forged_refused = factory.refused(
        "bundle check", path=str(path), error="bundle_contract_mismatch"
    )
    assert "stamp" in bundle_forged_refused["message"]


def test_bundle_contract_schema_violations(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"format": "other", "version": 9}), encoding="utf-8")
    factory.refused("bundle check", path=str(path), error="bundle_contract_mismatch")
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
    bundle_audit_payload = factory.negative("bundle check", path=str(path))
    codes = {row["code"] for row in bundle_audit_payload["predicted_refusals"]}
    assert "bundle_audit_history" in codes
    assert "bundle_unknown_table" in codes
    bundle_audit_payload = factory.negative("bundle import", path=str(path))
    import_codes = {row["code"] for row in bundle_audit_payload["refusals"]}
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
    bundle_bad_payload = fresh.negative("bundle import", path=str(path), actor="root-admin")
    buyer_refusals = [r for r in bundle_bad_payload["refusals"] if r["table"] == "buyers"]
    assert len(buyer_refusals) == 1
    assert buyer_refusals[0]["code"] == "bad_code"
    assert fresh.ok("buyer list", actor="root-admin")["total"] == 1


def test_bundle_id_conflict_and_bad_id_are_per_row_refusals(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "ids.json"
    factory.ok("bundle export", path=str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    buyer = dict(data["tables"]["buyers"][0])
    clash = {**buyer, "code": "B-99"}  # same preserved id as B-01
    bad = {**buyer, "code": "B-98", "id": -5}
    data["tables"] = {"buyers": [clash, bad]}
    restamp(data)
    path.write_text(json.dumps(data), encoding="utf-8")
    bundle_id_payload = factory.negative("bundle import", path=str(path))
    assert bundle_id_payload["applied"] == 0
    # The store choke point maps an id clash to integrity_error.
    assert [row["code"] for row in bundle_id_payload["refusals"]] == [
        "integrity_error",
        "bundle_bad_id",
    ]
    assert factory.refused("buyer show", key="B-99")["error"] == "not_found"
    assert factory.ok("buyer show", key="B-01")["code"] == "B-01"


def test_invoice_dunning_stages_oldest_first(factory: Cli) -> None:
    # INV-CUR due 2026-05-20 (seeded default) is current at 2026-05-01;
    # INV-OLD due 2026-02-01 is 89 days overdue, part-paid 50 of 200.
    make_invoice(factory, "INV-CUR", "100.00")
    factory.invoice(
        "INV-OLD", amount_cents="200.00", issued_date="2026-01-01", due_date="2026-02-01"
    )
    factory.ok("invoice pay", key="INV-OLD", amount="50.00")
    payload = factory.negative("invoice dunning", as_of="2026-05-01")
    assert payload["verdict"] == "shipment_hold_recommended"
    assert payload["open_invoices"] == 2
    assert payload["total_outstanding_cents_by_currency"] == {"USD": 25000}
    assert payload["overdue_outstanding_cents_by_currency"] == {"USD": 15000}
    assert payload["stage_counts"] == {
        "current": 1,
        "reminder": 0,
        "escalation": 0,
        "hold_shipment": 1,
    }
    assert payload["hold_buyers"] == ["B-01"]
    oldest, current = payload["rows"]
    assert oldest["invoice"] == "INV-OLD"
    assert oldest["days_overdue"] == 89
    assert oldest["outstanding_cents"] == 15000
    assert oldest["outstanding_amount"] == "150.00"
    assert oldest["stage"] == "hold_shipment"
    assert current["invoice"] == "INV-CUR"
    assert current["stage"] == "current"
    assert current["days_overdue"] == -19


def test_invoice_dunning_reminder_and_escalation_bands(factory: Cli) -> None:
    factory.invoice(
        "INV-REM", amount_cents="100.00", issued_date="2026-03-01", due_date="2026-04-20"
    )
    factory.invoice(
        "INV-ESC", amount_cents="300.00", issued_date="2026-02-01", due_date="2026-03-15"
    )
    payload = factory.negative("invoice dunning", as_of="2026-05-01")
    # 11 days overdue is a reminder; 47 days is escalation, not hold.
    assert payload["verdict"] == "escalation_present"
    stages = {row["invoice"]: row["stage"] for row in payload["rows"]}
    assert stages == {"INV-ESC": "escalation", "INV-REM": "reminder"}
    assert payload["rows"][0]["invoice"] == "INV-ESC"
    assert payload["rows"][0]["days_overdue"] == 47


def test_invoice_dunning_current_and_threshold_refusal(factory: Cli) -> None:
    make_invoice(factory, "INV-CUR", "100.00")
    payload = factory.ok("invoice dunning", as_of="2026-05-01")
    assert payload["verdict"] == "collections_current"
    assert payload["overdue_outstanding_cents_by_currency"] == {"USD": 0}
    factory.refused(
        "invoice dunning",
        as_of="2026-05-01",
        escalation_days=60,
        hold_days=30,
        error="bad_thresholds",
    )


def test_buyer_currency_labels_and_groups(factory: Cli) -> None:
    """EUR buyer money is labelled EUR and never summed into USD.

    Present emits currency + *_amount for buyer-linked cents (order
    price, invoice) while factory money (style target cost) stays
    *_usd; cross-buyer invoice/order reports group by currency.
    """
    factory.buyer("B-EUR", name="Euro Buyer", currency="EUR")
    euro_po = factory.purchase_order(
        "PO-EUR", buyer_id="B-EUR", quantity=100, unit_price_cents="10.00"
    )
    assert euro_po["currency"] == "EUR"
    assert euro_po["unit_price_amount"] == "10.00"
    assert "unit_price_usd" not in euro_po
    euro_invoice = factory.invoice(
        "INV-EUR", buyer_id="B-EUR", po_id="PO-EUR", amount_cents="1000.00"
    )
    assert euro_invoice["currency"] == "EUR"
    assert euro_invoice["amount_amount"] == "1000.00"
    assert "amount_usd" not in euro_invoice
    style = factory.ok("style show", key="ST-100")
    assert style["target_cost_usd"] == "4.50" and "currency" not in style
    make_invoice(factory)
    by_status = factory.ok("report run", name="invoice-status-flow", as_of="2026-04-01")
    assert {(row["currency"], row["billed_cents"]) for row in by_status["rows"]} == {
        ("USD", 625000),
        ("EUR", 100000),
    }
    orders = factory.ok("report run", name="orders-by-status", as_of="2026-04-01")
    assert {(row["currency"], row["value_cents"]) for row in orders["rows"]} == {
        ("USD", 625000),
        ("EUR", 100000),
    }
