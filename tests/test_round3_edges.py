"""Round-3 edge outcomes: refusal branches and empty-state verdicts."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, pack, produce


def test_scheduling_edges(factory: Cli) -> None:
    code, board, _ = factory.run("schedule", "board", "--as-of", "2026-04-05")
    assert code == 1
    row = board["rows"][0]
    assert row["verdict"] == "unbooked_late"
    code, quote, _ = factory.run(
        "freight-quote", "compare", "--key", "PO-1", "--cbm", "10", "--as-of", "2026-03-20"
    )
    assert code == 1
    assert quote["verdict"] == "no_quote"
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
    refused = factory.refused(
        "shipment-booking reschedule",
        key="BK-1",
        etd="2026-03-29",
        eta="2026-04-24",
        cutoff_date="2026-03-30",
    )
    assert refused["error"] == "cutoff_after_etd"
    pack(factory)
    accept_final(factory)
    factory.ok("shipment-booking transition", key="BK-1", to="confirmed")
    factory.ok("shipment-booking advance", key="BK-1", to_status="loaded")
    refused = factory.refused(
        "shipment-booking reschedule",
        key="BK-1",
        etd="2026-04-02",
        eta="2026-04-28",
        cutoff_date="2026-04-01",
    )
    assert refused["error"] == "booking_locked"


def test_penalty_and_sample_edges(factory: Cli) -> None:
    exposure = factory.ok("penalty exposure", as_of="2026-03-20")
    assert exposure["verdict"] == "clear"
    factory.ok("penalty accrue", as_of="2026-04-15")
    factory.ok("penalty-accrual waive", key="PEN-PO-1-W1", reason="buyer agreed")
    refused = factory.refused("penalty-accrual waive", key="PEN-PO-1-W1", reason="again")
    assert refused["error"] == "bad_transition"
    factory.ok(
        "sample create",
        code="SMP-1",
        style_id="ST-100",
        kind="fit",
        sent_date="2026-01-12",
        due_date="2026-01-22",
    )
    code, ageing, _ = factory.run("sample", "ageing", "--as-of", "2026-02-01")
    assert code == 1
    assert ageing["verdict"] == "overdue"
    assert ageing["rows"][0]["days_overdue"] == 10
    refused = factory.refused(
        "sample resubmit", key="SMP-1", sent_date="2026-02-02", due_date="2026-02-12"
    )
    assert refused["error"] == "bad_transition"
    factory.ok(
        "fit-comment create",
        code="FC-1",
        sample_id="SMP-1",
        area="sleeve",
        comment="tight",
        severity="major",
    )
    refused = factory.refused("fit-comment verify", key="FC-1")
    assert refused["error"] == "bad_transition"


def test_label_and_washing_edges(factory: Cli) -> None:
    factory.ok(
        "label-batch create",
        code="LB-1",
        po_id="PO-1",
        kind="carton",
        prefix="CTN",
        start_serial=1,
        label_count=10,
    )
    factory.ok("label-batch void", key="LB-1", reason="misprint")
    refused = factory.refused("label-batch print", key="LB-1")
    assert refused["error"] == "bad_transition"
    factory.ok(
        "label-batch create",
        code="LB-2",
        po_id="PO-1",
        kind="carton",
        prefix="CTN",
        start_serial=1,
        label_count=10,
    )
    refused = factory.refused("label-batch payload", key="LB-2", serial=11)
    assert refused["error"] == "serial_out_of_range"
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
    )
    factory.ok(
        "wash-batch create",
        code="WB-1",
        po_id="PO-1",
        recipe_id="WR-1",
        quantity=100,
        garment_weight_kg="25",
    )
    refused = factory.refused(
        "wash-batch complete", key="WB-1", shrinkage_bp=300, completed_date="2026-03-10"
    )
    assert refused["error"] == "bad_transition"
    failed = factory.ok("wash-batch fail", key="WB-1", reason="machine fault")
    assert failed["status"] == "failed"
    code, board, _ = factory.run("wash", "board")
    assert code == 1
    assert board["verdict"] == "failures"


def test_incentive_margin_attendance_edges(factory: Cli) -> None:
    code, summary, _ = factory.run("incentive", "summary", "--period", "2026-03")
    assert code == 1
    assert summary["verdict"] == "empty"
    factory.ok(
        "line-operator create",
        line_id="L-1",
        operator_code="OP-1",
        name="Operator One",
        skill_grade="A",
        efficiency_bp=9000,
    )
    produce(factory, 1000, defects=10)
    factory.ok(
        "incentive-scheme create",
        code="INC-1",
        name="Line bonus",
        rate_cents_per_piece="0.05",
        dhu_limit="2.0",
        cap_cents_per_operator="10.00",
    )
    factory.ok("incentive calculate", key="INC-1", line="L-1", period="2026-03")
    payout = factory.ok("incentive-payout list")
    code_value = payout["rows"][0]["code"]
    refused = factory.refused("incentive-payout pay", key=code_value)
    assert refused["error"] == "bad_transition"
    simulated = factory.ok(
        "incentive simulate", key="INC-1", line="L-1", period="2026-03", rate_multiplier_bp=40000
    )
    assert simulated["total_cents"] == 1000
    code, payload, _ = factory.run(
        "sewing-line", "attendance", "--key", "L-1", "--period", "2026-13"
    )
    assert code == 2
    assert payload["error"] == "bad_period"
    factory.ok(
        "cost-actual create",
        po_id="PO-1",
        category="fabric",
        amount_cents="7000.00",
        recorded_date="2026-03-01",
    )
    code, margin, _ = factory.run("purchase-order", "margin", "--key", "PO-1")
    assert code == 1
    assert margin["verdict"] == "loss"
    assert margin["gross_margin_cents"] == -75000


def test_empty_board_verdicts(factory: Cli) -> None:
    machines = factory.ok("machine board", as_of="2026-03-20")
    assert machines["verdict"] == "covered"
    assert machines["machines"] == []
    certs = factory.ok("certification board", as_of="2026-03-20")
    assert certs["verdict"] == "covered"
    assert certs["total_certifications"] == 0
    code, board, _ = factory.run("subcontract", "board", "--as-of", "2026-03-20")
    assert code == 1
    assert board["verdict"] == "none_open"
    code, ageing, _ = factory.run("fabric", "ageing", "--as-of", "2026-03-20")
    assert code == 0
    assert ageing["verdict"] == "current"


def test_amendment_on_closed_order_refused(factory: Cli) -> None:
    factory.ok("purchase-order transition", key="PO-1", to="cancelled")
    refused = factory.refused(
        "order-amendment create", code="AMD-1", po_id="PO-1", kind="quantity", new_quantity=1100
    )
    assert refused["error"] == "order_not_open"
    refused = factory.refused(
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
    assert refused["error"] == "order_not_open"
