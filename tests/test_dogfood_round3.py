"""Round-3 dogfood: one order through approvals, booking, labels,
washing, incentives, penalty, amendment and the factory boards,
using only the public CLI."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, pack, produce


def test_round3_order_flow(factory: Cli) -> None:
    # Buyer approval chain: fit then PP, gate opens for cutting.
    factory.create("sample", code="SMP-FIT")
    factory.ok(
        "sample decide",
        key="SMP-FIT",
        decision="approved",
        decided_by="Buyer QA",
        decision_date="2026-01-19",
    )
    factory.create(
        "sample", code="SMP-PP", kind="pp", sent_date="2026-01-26", due_date="2026-02-05"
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
    factory.create("order-amendment", code="AMD-1", new_quantity=1100, reason="buyer uplift")
    factory.ok("order-amendment approve", key="AMD-1")
    applied = factory.ok("order-amendment apply", key="AMD-1", as_of="2026-02-03")
    assert applied["value_delta_cents"] == 62500

    # Labels and barcodes for the amended quantity.
    factory.create("barcode-assignment", code="BC-1")
    valid = factory.ok("barcode validate", upc="036000291452")
    assert valid["verdict"] == "valid"
    factory.create("label-batch", code="LB-1", kind="piece", prefix="PCE", label_count=1100)
    plan = factory.negative("label", "plan", "--key", "PO-1", "--pieces-per-carton", "50")
    assert plan["short_kinds"] == ["carton", "hangtag", "poly_bag"]

    # Washing recipe and batch pass within tolerance.
    factory.create("wash-recipe", code="WR-1", target_shrinkage_bp=300)
    batch = factory.create("wash-batch", code="WB-1", quantity=1100, garment_weight_kg="275")
    assert batch["liquor_litres"] == "2200.0"
    factory.ok("wash-batch transition", key="WB-1", to="running")
    done = factory.ok(
        "wash-batch complete", key="WB-1", shrinkage_bp=320, completed_date="2026-03-10"
    )
    assert done["result"] == "pass"

    # Production, operators, incentive payout and attendance.
    for round3_order_code, grade, efficiency in (("OP-1", "A", 9000), ("OP-2", "B", 7000)):
        factory.create(
            "line-operator",
            operator_code=round3_order_code,
            name=f"Operator {round3_order_code}",
            skill_grade=grade,
            efficiency_bp=efficiency,
        )
    produce(factory, 1100, entry_date="2026-03-20", defects=11)
    factory.create("incentive-scheme", code="INC-1", threshold_bp=8000)
    calculated = factory.ok("incentive calculate", key="INC-1", line="L-1", period="2026-03")
    assert calculated["created_count"] == 2
    summary = factory.ok("incentive summary", period="2026-03")
    assert summary["total_cents"] == 3090

    # Subcontract embroidery out and back with rejects.
    factory.create(
        "subcontract-order",
        "SUB-1",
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
    factory.create("shipment-booking", code="BK-1")
    board = factory.ok("schedule board", as_of="2026-03-20")
    assert board["verdict"] == "clear"
    factory.ok("shipment-booking transition", key="BK-1", to="confirmed")
    loaded = factory.ok("shipment-booking advance", key="BK-1", to_status="loaded")
    assert loaded["status"] == "loaded"

    # Factory boards: maintenance, energy, certification, margin.
    factory.create("machine", code="M-1")
    factory.create("maintenance-job", code="JOB-1", kind="preventive", scheduled_date="2026-03-15")
    factory.ok(
        "maintenance-job complete",
        key="JOB-1",
        completed_date="2026-03-15",
        downtime_minutes=30,
        cost="20.00",
    )
    round3_order_machines = factory.ok("machine board", as_of="2026-03-20")
    assert round3_order_machines["verdict"] == "covered"
    factory.create("utility-meter", code="ELEC-1")
    factory.create("meter-reading", code="RD-1", value="10000")
    factory.create("meter-reading", code="RD-2", reading_date="2026-03-31", value="12100")
    energy = factory.ok("energy board", period="2026-03")
    assert energy["total_cost_cents"] == 25200
    factory.create("operator-certification", code="CERT-1")
    certs = factory.ok("certification board", as_of="2026-03-20")
    assert certs["verdict"] == "covered"
    margin = factory.ok("purchase-order margin", key="PO-1")
    assert margin["revenue_cents"] == 687500
    assert margin["verdict"] in ("healthy", "thin", "loss")
