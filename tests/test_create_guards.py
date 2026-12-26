"""Generic create guards: declared cross-entity rules at write time.

Create used to accept any spec-valid row, so an invoice could name
a buyer its order never had and bundles could exceed the cut plan
they join; the DQ catalogue flagged both after the fact. Declared
create validators now refuse those rows with ``create_guard`` while
boundary-exact rows still land.
"""

from __future__ import annotations

from tests.conftest import Cli


def test_invoice_create_buyer_must_match_order(factory: Cli) -> None:
    factory.buyer("B-02", name="Second Buyer", country="FR")
    refused = factory.refused_create(
        "invoice", "INV-X", buyer_id="B-02", amount_cents="100.00", error="create_guard"
    )
    assert refused["details"]["field"] == "buyer_id"
    created = factory.create("invoice", "INV-OK", amount_cents="100.00")
    assert created["buyer_id"] == 1


def test_bundle_create_capped_by_cut_plan(factory: Cli) -> None:
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.bundle("BND-A", cut_plan_id="CP-G", quantity=60)
    refused = factory.refused_create(
        "bundle", "BND-B", cut_plan_id="CP-G", quantity=41, error="create_guard"
    )
    assert refused["details"]["field"] == "quantity"
    assert refused["details"]["floor"] == "40"
    exact = factory.bundle("BND-C", cut_plan_id="CP-G", quantity=40)
    assert exact["quantity"] == 40


def test_bundle_create_refuses_finished_plan(factory: Cli) -> None:
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.ok("cut-plan transition", key="CP-G", to="cancelled")
    refused = factory.refused_create(
        "bundle", "BND-X", cut_plan_id="CP-G", quantity=10, error="create_guard"
    )
    assert refused["details"]["field"] == "cut_plan_id"
    assert refused["details"]["floor"] == "cancelled"


def test_production_entry_bounds(factory: Cli) -> None:
    over_defects = factory.refused_create(
        "production-entry", produced=10, defects=11, error="create_guard"
    )
    assert over_defects["details"]["field"] == "defects"
    over_roster = factory.refused_create(
        "production-entry", produced=10, operators_present=26, error="create_guard"
    )
    assert over_roster["details"]["field"] == "operators_present"
    factory.production_entry(produced=10, defects=2, operators_present=25)
    duplicate = factory.refused_create("production-entry", produced=5, error="create_guard")
    assert duplicate["details"]["field"] == "hour"


def test_defect_and_rework_caps(factory: Cli) -> None:
    opened = factory.inspection("INS-G", lot_size=100, aql="2.5")
    sample = int(opened["plan"]["sample_size"])
    factory.defect_record(inspection_id="INS-G", count=sample)
    over_sample = factory.refused_create(
        "defect-record", inspection_id="INS-G", count=1, error="create_guard"
    )
    assert over_sample["details"]["floor"] == "0"
    factory.cut_plan("CP-G", marker_length_m="5", plies=10, planned_qty=100)
    factory.bundle("BND-G", cut_plan_id="CP-G", quantity=50)
    over_bundle = factory.refused_create(
        "rework-order",
        "RW-G",
        bundle_id="BND-G",
        quantity=51,
        opened_date="2026-03-10",
        error="create_guard",
    )
    assert over_bundle["details"]["floor"] == "50"


def test_finishing_and_subcontract_caps(factory: Cli) -> None:
    factory.finishing_entry("FIN-G", process="wash", quantity=700, entry_date="2026-03-25")
    over_finish = factory.refused_create(
        "finishing-entry",
        "FIN-H",
        process="wash",
        quantity=301,
        entry_date="2026-03-26",
        error="create_guard",
    )
    assert over_finish["details"]["floor"] == "300"
    factory.subcontract_order(
        "SUB-G", vendor="WashCo", process="washing", quantity=600, rate_cents_per_piece="0.40"
    )
    over_sub = factory.refused_create(
        "subcontract-order",
        "SUB-H",
        vendor="PrintCo",
        process="printing",
        quantity=401,
        rate_cents_per_piece="0.20",
        error="create_guard",
    )
    assert over_sub["details"]["floor"] == "400"


def test_lc_cost_freight_and_unique_keys(factory: Cli) -> None:
    factory.lc_milestone("LC-G1", name="Deposit", pct_bp=7000, due_date="2026-02-01")
    over_lc = factory.refused_create(
        "lc-milestone",
        "LC-G2",
        name="Balance",
        pct_bp=3001,
        due_date="2026-04-01",
        error="lc_over_allocated",
    )
    assert over_lc["details"]["allocated_bp"] == 7000
    early_cost = factory.refused_create(
        "cost-actual", amount_cents="10.00", recorded_date="2026-01-01", error="create_guard"
    )
    assert early_cost["details"]["field"] == "recorded_date"
    same_port = factory.refused_create(
        "freight-quote",
        "FQ-G",
        origin="Alexandria",
        destination="alexandria",
        rate_cents_per_cbm="18.00",
        transit_days=18,
        valid_until="2026-04-30",
        error="create_guard",
    )
    assert same_port["details"]["field"] == "destination"
    duplicate_line = factory.refused_create(
        "po-line", colour="navy", size="S", quantity=10, error="create_guard"
    )
    assert duplicate_line["details"]["field"] == "size"
    duplicate_seq = factory.refused_create(
        "operation", seq=1, name="Duplicate", smv_minutes="1", error="create_guard"
    )
    assert duplicate_seq["details"]["field"] == "seq"


def test_bom_line_duplicate_item_refuses(factory: Cli) -> None:
    factory.create("bom-line", item_kind="trim", item_code="ZIP-9", consumption="1", unit="piece")
    refused = factory.refused_create(
        "bom-line",
        item_kind="trim",
        item_code="ZIP-9",
        consumption="2",
        unit="piece",
        error="create_guard",
    )
    assert refused["details"]["field"] == "item_code"
    other_kind = factory.create(
        "bom-line", item_kind="accessory", item_code="ZIP-9", consumption="1", unit="piece"
    )
    assert other_kind["item_code"] == "ZIP-9"


def test_remnant_metres_capped_by_roll(factory: Cli) -> None:
    # Seeded roll R-1 is 1500 m; remnants hold cloth cut from it.
    factory.create("remnant", "REM-A", metres="1000")
    refused = factory.refused_create("remnant", "REM-B", metres="500.01", error="create_guard")
    assert refused["details"]["field"] == "metres"
    exact = factory.create("remnant", "REM-C", metres="500")
    assert exact["metres"] == "500"


def test_chemical_substance_active_unique(factory: Cli) -> None:
    factory.create("chemical-restriction", "CR-A", substance="Formaldehyde", limit_value="75")
    refused = factory.refused_create(
        "chemical-restriction",
        "CR-B",
        substance="formaldehyde",
        limit_value="50",
        error="create_guard",
    )
    assert refused["details"]["field"] == "substance"


def test_invoice_cumulative_cap_at_order_value(factory: Cli) -> None:
    # Seeded PO-1 is 1000 pieces at 6.25, so its buyer-currency
    # order value caps cumulative invoicing at 6250.00 exactly.
    factory.invoice("INV-A", amount_cents="6000.00")
    refused = factory.refused_create(
        "invoice", "INV-B", amount_cents="250.01", error="create_guard"
    )
    assert refused["details"]["field"] == "amount_cents"
    assert refused["details"]["floor"] == "25000"
    exact = factory.invoice("INV-C", amount_cents="250.00")
    assert exact["amount_cents"] == 25000
    # Voiding releases the amount: the same exact invoice lands again.
    factory.ok("invoice transition", key="INV-C", to="void")
    reissued = factory.invoice("INV-D", amount_cents="250.00")
    assert reissued["amount_cents"] == 25000


def test_bundle_colour_size_must_be_in_order_matrix(factory: Cli) -> None:
    # Seeded PO-1 matrix is navy S/M/L; the cut plan joins that order.
    factory.cut_plan("CP-M", marker_length_m="5", plies=10, planned_qty=100)
    wrong_colour = factory.refused_create(
        "bundle",
        "BND-M1",
        cut_plan_id="CP-M",
        colour="black",
        size="M",
        quantity=10,
        error="create_guard",
    )
    assert wrong_colour["details"]["field"] == "colour"
    assert wrong_colour["details"]["floor"] == "black"
    wrong_size = factory.refused_create(
        "bundle",
        "BND-M2",
        cut_plan_id="CP-M",
        colour="navy",
        size="XL",
        quantity=10,
        error="create_guard",
    )
    assert wrong_size["details"]["field"] == "size"
    assert wrong_size["details"]["floor"] == "XL"
    edge_cell = factory.bundle("BND-M3", cut_plan_id="CP-M", colour="navy", size="L", quantity=10)
    assert (edge_cell["colour"], edge_cell["size"]) == ("navy", "L")


def test_line_operator_active_unique_and_roster_cap(factory: Cli) -> None:
    factory.sewing_line("L-SMALL", name="Small line", operators=2)
    factory.create("line-operator", line_id="L-SMALL", operator_code="OP-A", name="Ana")
    duplicate = factory.refused_create(
        "line-operator", line_id="L-1", operator_code="OP-A", name="Ana", error="create_guard"
    )
    assert duplicate["details"]["field"] == "operator_code"
    assert duplicate["details"]["floor"] == "OP-A"
    second = factory.create("line-operator", line_id="L-SMALL", operator_code="OP-B", name="Bea")
    over_roster = factory.refused_create(
        "line-operator", line_id="L-SMALL", operator_code="OP-C", name="Cid", error="create_guard"
    )
    assert over_roster["details"]["field"] == "line_id"
    assert over_roster["details"]["floor"] == "0"
    # Absent releases both the code and the roster place.
    factory.ok("line-operator transition", key=str(second["id"]), to="absent")
    moved = factory.create("line-operator", line_id="L-1", operator_code="OP-B", name="Bea")
    assert moved["status"] == "active"
    exact = factory.create("line-operator", line_id="L-SMALL", operator_code="OP-C", name="Cid")
    assert exact["operator_code"] == "OP-C"
