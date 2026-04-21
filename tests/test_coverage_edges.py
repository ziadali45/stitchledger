"""Branch outcomes for composition, documents, balancing and inventory."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import (
    Cli,
    accept_final,
    close,
    fabric_roll,
    inspect_roll_ok,
    lc_milestone,
    make_invoice,
    open_final,
    pack,
    refused_call,
)

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError
from stitchledger.observability import get_logger, init_sentry


def test_composition_label_problems_named(factory: Cli) -> None:
    composition_label_result = factory.refused(
        "style composition-label",
        key="ST-100",
        components="cotton:60,cotton:10,polyester:abc,elastane:0,:5",
        origin="EG",
    )
    assert composition_label_result["verdict"] == "fix_label"
    problems = " ".join(composition_label_result["problems"])
    assert "duplicate or blank fibre" in problems
    assert "share for polyester is not a number" in problems
    assert "share for elastane must be positive and at most 100" in problems
    assert "shares sum to 60, not 100" in problems


def test_verify_capa_requires_done_status(factory: Cli, capa_finding: Cli) -> None:
    verify_capa_refused = factory.refused(
        "capa-action verify", key="CAPA-1", error="bad_transition"
    )
    assert verify_capa_refused["details"] == {"from": "open", "to": "verified"}


def test_line_balance_no_operations_and_unmanned(factory: Cli) -> None:
    factory.style("ST-200")
    factory.refused("style line-balance", key="ST-200", operators=5, error="no_operations")
    balance = factory.ok("style line-balance", key="ST-100", operators=1)
    rows = {row["operation"]: row for row in balance["rows"]}
    assert rows["Join shoulders"]["unmanned"] is True
    assert rows["Join shoulders"]["operators"] == 0
    assert rows["Hem"]["operators"] == 1
    assert balance["pitch_minutes"] == "10.0000"
    assert balance["hourly_output"] == "6.00"


def test_shipment_documents_tracking_lc_and_final_gaps(
    factory: Cli, packed: Cli, final_accepted: Cli) -> None:
    factory.shipment()
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)
    lc_milestone(factory)
    documents = factory.refused("shipment documents", key="SHP-1")
    assert documents["missing"] == ["tracking_missing", "lc_unclaimed"]
    open_final(factory, "INS-2")
    close(factory, "INS-2", 20, date="2026-03-29")
    documents = factory.refused("shipment documents", key="SHP-1")
    assert documents["final_inspection"] == "reject"
    assert documents["missing"] == [
        "final_inspection_not_accepted",
        "tracking_missing",
        "lc_unclaimed",
    ]


def test_buyer_concentration_no_open_orders(factory: Cli) -> None:
    factory.ok("purchase-order transition", key="PO-1", to="cancelled")
    buyer_concentration_result = factory.ok("planning buyer-concentration")
    assert buyer_concentration_result["verdict"] == "no_open_orders"
    assert buyer_concentration_result["buyers"] == 0
    assert buyer_concentration_result["open_value_cents"] == 0
    assert buyer_concentration_result["top_buyer"] == ""
    assert buyer_concentration_result["rows"] == []


def test_unpriced_remnant_and_committed_fabric(factory: Cli) -> None:
    fabric_roll(factory, "R-X1", supplier="Beta Mills", fabric_code="FAB-X", length_m="100")
    inspect_roll_ok(factory, code="R-X1", metres="100")
    factory.reservation("RES-X", roll_id="R-X1", metres="100")
    committed = factory.refused("purchase-order committed-value", key="PO-1")
    assert committed["verdict"] == "unpriced_present"
    assert committed["unpriced_metres"] == "100.00"
    assert committed["committed_value_cents"] == 0
    factory.remnant("REM-X", roll_id="R-X1", metres="50")
    inventory = factory.refused("fabric inventory-value")
    assert inventory["unpriced_metres"] == "150.00"
    assert inventory["unpriced_fabric_codes"] == ["FAB-X"]
    assert inventory["remnant_value_cents"] == 0


def test_engine_and_observability_edges() -> None:
    with pytest.raises(StitchError) as caught:
        run_calc("margin", {"price_cents": "10.00", "cost_cents": "7.50", "bogus": 1})
    assert caught.value.code == "unknown_param"
    error = refused_call(run_calc, "no-such-calc", {})
    assert error.code == "unknown_calc"
    assert init_sentry("") is False
    assert get_logger("stitchledger.test") is not None


def test_shade_risk_continuity_and_ageing(factory: Cli, roll_inspected: Cli) -> None:
    ok = factory.ok("fabric shade-risk", as_of="2026-03-20")
    assert ok["verdict"] == "no_shade_risk"
    assert ok["lots"] == 1
    assert ok["rows"][0]["free_m"] == "1500.00"
    assert ok["rows"][0]["age_days"] == 69
    assert ok["rows"][0]["flags"] == []
    factory.reservation("RES-1", metres="1236")
    risk = factory.refused("fabric shade-risk", as_of="2026-03-20")
    assert risk["verdict"] == "risk_present"
    assert risk["risk_lots"] == 1
    assert risk["rows"][0]["free_m"] == "264.00"
    assert risk["rows"][0]["flags"] == ["continuity_risk"]
    fabric_roll(
        factory,
        "R-OLD",
        fabric_code="FAB-1",
        length_m="2000",
        shade_lot="S0",
        received_date="2025-01-01",
    )
    inspect_roll_ok(factory, code="R-OLD", metres="2000")
    aged = factory.refused("fabric shade-risk", as_of="2026-03-20", required_m="100")
    shade_risk_lots = {row["shade_lot"]: row for row in aged["rows"]}
    assert shade_risk_lots["S1"]["flags"] == []
    assert shade_risk_lots["S0"]["flags"] == ["aged"]
    assert shade_risk_lots["S0"]["free_m"] == "2000.00"
    assert shade_risk_lots["S0"]["age_days"] > 90


def test_records_coerce_and_reference_edges(factory: Cli) -> None:
    from stitchledger.records import coerce_field, resolve_ref
    from stitchledger.spec_types import Field
    from stitchledger.store import Session, row_decimal

    session = Session.connect(factory.db_path)
    try:
        assert coerce_field(session, Field.text("name", required=False), "") == ""
        assert coerce_field(session, Field.ref_to("buyer_id", "buyers", required=False), "") is None
        assert coerce_field(session, Field.cents("amount_cents"), 625000) == 625000
        assert coerce_field(session, Field.cents("amount_cents"), "6.25") == 625
        assert coerce_field(session, Field("contact_email", "email", required=False), "") == ""
        error = refused_call(coerce_field, session, Field.text("name"), "")
        assert error.code == "blank_field"
        error = refused_call(coerce_field, session, Field("mystery", "hologram"), "x")
        assert error.code == "bad_field_kind"
        buyer_id = resolve_ref(session, "buyers", "B-01", "buyer_id")
        assert resolve_ref(session, "buyers", buyer_id, "buyer_id") == buyer_id
        assert resolve_ref(session, "buyers", str(buyer_id), "buyer_id") == buyer_id
        error = refused_call(resolve_ref, session, "buyers", "GHOST", "buyer_id")
        assert error.code == "missing_reference"
        error = refused_call(resolve_ref, session, "po_lines", "not-a-number", "po_line_id")
        assert error.code == "bad_reference"
        assert str(row_decimal({"metres": "12.50"}, "metres")) == "12.50"
        from stitchledger.records import get_record
        from stitchledger.specs import entity

        bool_error = refused_call(get_record, session, entity("buyer"), True)
        assert bool_error.code == "bad_key"
        assert bool_error.exit_code == 2
        ref_error = refused_call(resolve_ref, session, "buyers", True, "buyer_id")
        assert ref_error.code == "bad_reference"
    finally:
        session.close()


def test_records_update_and_transition_guards(factory: Cli) -> None:
    from stitchledger.records import transition_record, update_record
    from stitchledger.specs import entity
    from stitchledger.store import Session

    session = Session.connect(factory.db_path)
    try:
        error = refused_call(update_record, session, entity("buyer"), "B-01", {}, actor="amina")
        assert error.code == "empty_update"
        error = refused_call(
            update_record, session, entity("invoice"), "INV-1", {"paid_cents": 1}, actor="amina"
        )
        assert error.code == "guarded_field"
        error = refused_call(
            update_record, session, entity("buyer"), "B-01", {"code": "B-99"}, actor="amina"
        )
        assert error.code == "immutable_field"
        error = refused_call(
            transition_record, session, entity("shipment-carton"), 1, "shipped", actor="amina"
        )
        assert error.code == "no_transitions"
    finally:
        session.close()


def test_bundle_load_refusals(tmp_path: Path) -> None:
    from stitchledger.bundle import load_bundle

    with pytest.raises(StitchError) as caught:
        load_bundle(tmp_path / "missing.json")
    assert caught.value.code == "bundle_missing"
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(StitchError) as caught:
        load_bundle(bad)
    assert caught.value.code == "bundle_unreadable"
    root = tmp_path / "root.json"
    root.write_text("[1, 2]", encoding="utf-8")
    error = refused_call(load_bundle, root)
    assert error.code == "bundle_contract_mismatch"


def test_close_partial_shipment_and_bad_inputs(factory: Cli) -> None:
    pack(factory, quantity=500)
    accept_final(factory)
    factory.shipment(quantity=500, tracking_ref="MSKU-9")
    factory.ok("purchase-order transition", key="PO-1", to="in_production")
    factory.ok("purchase-order transition", key="PO-1", to="shipped")
    short = factory.refused("purchase-order close", key="PO-1", allow_uninvoiced=True)
    assert short["error"] == "shipment_short"
    assert short["details"] == {"ordered": 1000, "shipped": 500, "short": 500}
    bad_required = factory.refused(
        "fabric shade-risk", as_of="2026-03-20", required_m="0", expect=2
    )
    assert bad_required["error"] == "out_of_range"
    missing_style = factory.refused("style tech-pack-check", key="ST-GHOST")
    assert missing_style["error"] == "missing_reference"
