"""Round-3 dogfood: one order through approvals, booking, labels,
washing, incentives, penalty, amendment and the factory boards,
using only the public CLI."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, pack, produce


def test_round3_order_flow(factory: Cli) -> None:
    # Buyer approval chain: fit then PP, gate opens for cutting.
    factory.ok(
        "sample create",
        code="SMP-FIT",
        style_id="ST-100",
        po_id="PO-1",
        kind="fit",
        sent_date="2026-01-12",
        due_date="2026-01-22",
    )
    factory.ok(
        "sample decide",
        key="SMP-FIT",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-01-19",
    )
    factory.ok(
        "sample create",
        code="SMP-PP",
        style_id="ST-100",
        po_id="PO-1",
        kind="pp",
        sent_date="2026-01-26",
        due_date="2026-02-05",
    )
    factory.ok(
        "sample decide",
        key="SMP-PP",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-02-02",
    )
    gate = factory.ok("sample gate", key="ST-100", as_of="2026-02-03")
    assert gate["verdict"] == "approved"

    # Amendment: buyer lifts quantity before production starts.
    factory.ok(
        "order-amendment create",
        code="AMD-1",
        po_id="PO-1",
        kind="quantity",
        new_quantity=1100,
        reason="buyer uplift",
    )
    factory.ok("order-amendment approve", key="AMD-1")
    applied = factory.ok("order-amendment apply", key="AMD-1", as_of="2026-02-03")
    assert applied["value_delta_cents"] == 62500

    # Labels and barcodes for the amended quantity.
    factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="03600029145",
    )
    valid = factory.ok("barcode validate", upc="036000291452")
    assert valid["verdict"] == "valid"
    factory.ok(
        "label-batch create",
        code="LB-1",
        po_id="PO-1",
        kind="piece",
        prefix="PCE",
        start_serial=1,
        label_count=1100,
    )
    code, plan, _ = factory.run("label", "plan", "--key", "PO-1", "--pieces-per-carton", "50")
    assert code == 1
    assert plan["short_kinds"] == ["carton", "hangtag", "poly_bag"]

    # Washing recipe and batch pass within tolerance.
    factory.ok(
        "wash-recipe create",
        code="WR-1",
        name="Enzyme wash",
        process="enzyme",
        liquor_ratio="8",
        temp_c=60,
        cycle_minutes=45,
        chemical_name="cellulase",
        dose_g_per_litre="2.5",
        target_shrinkage_bp=300,
    )
    batch = factory.ok(
        "wash-batch create",
        code="WB-1",
        po_id="PO-1",
        recipe_id="WR-1",
        quantity=1100,
        garment_weight_kg="275",
    )
    assert batch["liquor_litres"] == "2200.0"
    factory.ok("wash-batch transition", key="WB-1", to="running")
    done = factory.ok(
        "wash-batch complete", key="WB-1", shrinkage_bp=320, completed_date="2026-03-10"
    )
    assert done["result"] == "pass"

    # Production, operators, incentive payout and attendance.
    for code, grade, efficiency in (("OP-1", "A", 9000), ("OP-2", "B", 7000)):
        factory.ok(
            "line-operator create",
            line_id="L-1",
            operator_code=code,
            name=f"Operator {code}",
            skill_grade=grade,
            efficiency_bp=efficiency,
        )
    produce(factory, 1100, entry_date="2026-03-20", defects=11)
    factory.ok(
        "incentive-scheme create",
        code="INC-1",
        name="Line bonus",
        threshold_bp=8000,
        rate_cents_per_piece="0.05",
        dhu_limit="2.0",
    )
    calculated = factory.ok("incentive calculate", key="INC-1", line="L-1", period="2026-03")
    assert calculated["created_count"] == 2
    summary = factory.ok("incentive summary", period="2026-03")
    assert summary["total_cents"] == 3090

    # Subcontract embroidery out and back with rejects.
    factory.ok(
        "subcontract-order create",
        code="SUB-1",
        po_id="PO-1",
        vendor="EmbroideryCo",
        process="embroidery",
        quantity=1100,
        rate_cents_per_piece="0.40",
        sent_date="2026-03-05",
        due_date="2026-03-18",
    )
    received = factory.ok("subcontract-order receive", key="SUB-1", received=1080, rejected=20)
    assert received["payable_cents"] == 43200
    factory.ok("subcontract-order close", key="SUB-1")

    # Pack, final audit, booking and load.
    pack(factory, 1100)
    accept_final(factory)
    factory.ok(
        "shipment-booking create",
        code="BK-1",
        po_id="PO-1",
        carrier="Oceanic",
        method="sea",
        etd="2026-03-30",
        eta="2026-04-25",
        cutoff_date="2026-03-28",
        container_type="40hq",
    )
    board = factory.ok("schedule board", as_of="2026-03-20")
    assert board["verdict"] == "clear"
    factory.ok("shipment-booking transition", key="BK-1", to="confirmed")
    loaded = factory.ok("shipment-booking advance", key="BK-1", to_status="loaded")
    assert loaded["status"] == "loaded"

    # Factory boards: maintenance, energy, certification, margin.
    factory.ok(
        "machine create",
        code="M-1",
        name="Sewing machine 1",
        kind="sewing",
        line_id="L-1",
        installed_date="2026-01-01",
    )
    factory.ok(
        "maintenance-job create",
        code="JOB-1",
        machine_id="M-1",
        kind="preventive",
        scheduled_date="2026-03-15",
    )
    factory.ok(
        "maintenance-job complete",
        key="JOB-1",
        completed_date="2026-03-15",
        downtime_minutes=30,
        cost="20.00",
    )
    machines = factory.ok("machine board", as_of="2026-03-20")
    assert machines["verdict"] == "covered"
    factory.ok(
        "utility-meter create",
        code="ELEC-1",
        name="Main electricity",
        kind="electricity",
        unit="kWh",
        rate_cents_per_unit="0.12",
    )
    factory.ok(
        "meter-reading create",
        code="RD-1",
        meter_id="ELEC-1",
        reading_date="2026-02-28",
        value="10000",
    )
    factory.ok(
        "meter-reading create",
        code="RD-2",
        meter_id="ELEC-1",
        reading_date="2026-03-31",
        value="12100",
    )
    energy = factory.ok("energy board", period="2026-03")
    assert energy["total_cost_cents"] == 25200
    factory.ok(
        "operator-certification create",
        code="CERT-1",
        operator_code="OP-1",
        skill="sewing",
        level="advanced",
        issued_date="2026-01-01",
        expiry_date="2027-01-01",
    )
    certs = factory.ok("certification board", as_of="2026-03-20")
    assert certs["verdict"] == "covered"
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["revenue_cents"] == 687500
    assert margin["verdict"] in ("healthy", "thin", "loss")
