"""Branch outcomes for composition, documents, balancing and inventory."""

from __future__ import annotations

import pytest
from tests.conftest import (
    Cli,
    accept_final,
    close,
    fabric_roll,
    inspect_roll_ok,
    make_invoice,
    open_final,
    pack,
)
from tests.test_compliance import finding_with_capa

from stitchledger.engine import run_calc
from stitchledger.errors import StitchError
from stitchledger.observability import get_logger, init_sentry


def test_composition_label_problems_named(factory: Cli) -> None:
    result = factory.refused(
        "style composition-label",
        key="ST-100",
        components="cotton:60,cotton:10,polyester:abc,elastane:0,:5",
        origin="EG",
    )
    assert result["verdict"] == "fix_label"
    problems = " ".join(result["problems"])
    assert "duplicate or blank fibre" in problems
    assert "share for polyester is not a number" in problems
    assert "share for elastane must be positive and at most 100" in problems
    assert "shares sum to 60, not 100" in problems


def test_verify_capa_requires_done_status(factory: Cli) -> None:
    finding_with_capa(factory)
    refused = factory.refused("capa-action verify", key="CAPA-1")
    assert refused["error"] == "bad_transition"
    assert refused["details"] == {"from": "open", "to": "verified"}


def test_line_balance_no_operations_and_unmanned(factory: Cli) -> None:
    factory.ok("style create", code="ST-200", name="Bare dress", category="dress", smv_minutes="20")
    refused = factory.refused("style line-balance", key="ST-200", operators=5)
    assert refused["error"] == "no_operations"
    balance = factory.ok("style line-balance", key="ST-100", operators=1)
    rows = {row["operation"]: row for row in balance["rows"]}
    assert rows["Join shoulders"]["unmanned"] is True
    assert rows["Join shoulders"]["operators"] == 0
    assert rows["Hem"]["operators"] == 1
    assert balance["pitch_minutes"] == "10.0000"
    assert balance["hourly_output"] == "6.00"


def test_shipment_documents_tracking_lc_and_final_gaps(factory: Cli) -> None:
    pack(factory)
    accept_final(factory)
    factory.ok(
        "shipment create",
        code="SHP-1",
        po_id="PO-1",
        ship_date="2026-04-01",
        method="sea",
        quantity=1000,
    )
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    make_invoice(factory)
    factory.ok(
        "lc-milestone create",
        code="LC-1",
        po_id="PO-1",
        name="sight",
        pct_bp=3000,
        due_date="2026-03-01",
    )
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
    result = factory.ok("planning buyer-concentration")
    assert result["verdict"] == "no_open_orders"
    assert result["buyers"] == 0
    assert result["open_value_cents"] == 0
    assert result["top_buyer"] == ""
    assert result["rows"] == []


def test_unpriced_remnant_and_committed_fabric(factory: Cli) -> None:
    fabric_roll(factory, "R-X1", supplier="Beta Mills", fabric_code="FAB-X", length_m="100")
    inspect_roll_ok(factory, code="R-X1", metres="100")
    factory.ok("reservation create", code="RES-X", po_id="PO-1", roll_id="R-X1", metres="100")
    committed = factory.refused("purchase-order committed-value", key="PO-1")
    assert committed["verdict"] == "unpriced_present"
    assert committed["unpriced_metres"] == "100.00"
    assert committed["committed_value_cents"] == 0
    factory.ok(
        "remnant create", code="REM-X", roll_id="R-X1", metres="50", colour="navy", shade_lot="S1"
    )
    inventory = factory.refused("fabric inventory-value")
    assert inventory["unpriced_metres"] == "150.00"
    assert inventory["unpriced_fabric_codes"] == ["FAB-X"]
    assert inventory["remnant_value_cents"] == 0


def test_engine_and_observability_edges() -> None:
    with pytest.raises(StitchError) as caught:
        run_calc("margin", {"price_cents": "10.00", "cost_cents": "7.50", "bogus": 1})
    assert caught.value.code == "unknown_param"
    with pytest.raises(StitchError) as caught:
        run_calc("no-such-calc", {})
    assert caught.value.code == "unknown_calc"
    assert init_sentry("") is False
    assert get_logger("stitchledger.test") is not None


def test_shade_risk_continuity_and_ageing(factory: Cli) -> None:
    inspect_roll_ok(factory)
    ok = factory.ok("fabric shade-risk", as_of="2026-03-20")
    assert ok["verdict"] == "no_shade_risk"
    assert ok["lots"] == 1
    assert ok["rows"][0]["free_m"] == "1500.00"
    assert ok["rows"][0]["age_days"] == 69
    assert ok["rows"][0]["flags"] == []
    factory.ok("reservation create", code="RES-1", po_id="PO-1", roll_id="R-1", metres="1236")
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
    lots = {row["shade_lot"]: row for row in aged["rows"]}
    assert lots["S1"]["flags"] == []
    assert lots["S0"]["flags"] == ["aged"]
    assert lots["S0"]["free_m"] == "2000.00"
    assert lots["S0"]["age_days"] > 90
