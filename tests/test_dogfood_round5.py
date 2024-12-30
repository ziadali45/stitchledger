"""Round-5 dogfood: boards, calculators and reports on one factory story.

One seeded order flows through maintenance, subcontract washing,
booking, LC claim, certification and incentive calculation; every
new board must answer consistently about the same underlying rows,
and the new calculator families price the same story in isolation.
"""

from __future__ import annotations

from tests.conftest import Cli, certificate, lc_milestone, produce

from stitchledger.engine import run_calc


def _seed_workshop(factory: Cli) -> None:
    factory.create("machine", code="M-1", name="Sewing machine 1", kind="sewing")
    factory.create(
        "maintenance-job",
        code="JOB-1",
        machine_id="M-1",
        kind="breakdown",
        scheduled_date="2026-03-01",
    )
    factory.ok(
        "maintenance-job complete",
        key="JOB-1",
        completed_date="2026-03-02",
        downtime_minutes=180,
        cost="40.00",
    )
    factory.create(
        "maintenance-job",
        code="JOB-2",
        machine_id="M-1",
        kind="preventive",
        scheduled_date="2026-02-01",
    )
    factory.create("utility-meter", code="ELEC-1")
    factory.create("meter-reading", code="RD-1", value="10000")
    factory.create("meter-reading", code="RD-2", reading_date="2026-03-25", value="11200")
    factory.create(
        "subcontract-order",
        code="SUB-1",
        vendor="WashCo",
        process="washing",
        quantity=1000,
        rate_cents_per_piece="0.40",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    factory.ok("subcontract-order receive", key="SUB-1", received=900, rejected=20)
    factory.create("shipment-booking", code="BK-1")
    factory.create(
        "freight-quote",
        code="FQ-1",
        carrier="Maersk",
        origin="Alexandria",
        destination="Hamburg",
        rate_cents_per_cbm="18.00",
        transit_days=18,
        valid_until="2026-04-30",
    )
    lc_milestone(factory, "LC-1", pct_bp=3000, due_date="2026-03-01")
    certificate(factory, "CERT-1", "organic", "2026-05-01")
    factory.create(
        "operator-certification",
        code="CERT-OP1",
        operator_code="OP-1",
        skill="sewing",
        expiry_date="2026-04-15",
    )
    factory.create("wash-recipe", code="WR-1")
    factory.create("wash-batch", code="WB-1", quantity=500, garment_weight_kg="125")
    factory.ok("wash-batch transition", key="WB-1", to="running")
    factory.ok("wash-batch complete", key="WB-1", shrinkage_bp=310, completed_date="2026-03-10")
    factory.create("label-batch", code="LB-1", label_count=100)
    factory.create("sample", code="SMP-FIT")
    factory.create(
        "fit-comment",
        code="FC-1",
        sample_id="SMP-FIT",
        area="sleeve",
        comment="sleeve pitch twisted",
        severity="critical",
    )


def test_supply_boards_agree_on_seeded_story(factory: Cli) -> None:
    _seed_workshop(factory)
    downtime = factory.negative("planning machine-downtime", as_of="2026-03-25", days=90)
    assert downtime["total_downtime_minutes"] == 180
    assert downtime["rows"][0]["machine_kind"] == "sewing"
    overdue = factory.negative("planning maintenance-overdue", as_of="2026-03-25")
    assert overdue["overdue_jobs"] == 1
    assert overdue["jobs_over_month"] == 1
    utility = factory.ok("planning utility-cost", as_of="2026-03-25", days=30)
    assert utility["total_cost_cents"] == 14400
    vendor = factory.negative("planning subcontractor-performance", as_of="2026-03-25")
    assert vendor["overdue_open_qty"] == 100
    assert vendor["rows"][0]["reject_pct_of_received"] == "2.22"
    quotes = factory.ok("finance freight-quotes", as_of="2026-03-25")
    assert quotes["verdict"] == "quotes_current"
    assert quotes["rows"][0]["cheapest_rate_cents_per_cbm"] == 1800
    cutoffs = factory.ok("planning booking-cutoffs", as_of="2026-03-25")
    assert cutoffs["cutoff_within_week"] == 1
    milestones = factory.negative("finance lc-milestones", as_of="2026-03-25")
    assert milestones["overdue_cents"] == 187500


def test_planning_boards_agree_on_seeded_story(factory: Cli) -> None:
    _seed_workshop(factory)
    horizon = factory.negative("quality certificate-horizon", as_of="2026-03-25", horizon_days=90)
    assert horizon["verdict"] == "certificates_expiring"
    assert horizon["expiring_in_horizon"] == 1
    gap = factory.negative("quality certification-gap", as_of="2026-03-25", horizon_days=60)
    assert gap["verdict"] == "certification_cliff"
    wash = factory.ok("planning wash-batches", as_of="2026-03-25", days=90)
    assert wash["verdict"] == "wash_clean"
    assert wash["rows"][0]["avg_shrinkage_bp"] == 310.0
    labels = factory.ok("planning label-batches", as_of="2026-03-25")
    assert labels["verdict"] == "labels_clean"
    comments = factory.negative("quality fit-comments", as_of="2026-03-25")
    assert comments["critical_open"] == 1


def test_incentive_board_after_calculation(factory: Cli) -> None:
    factory.create("incentive-scheme", code="INC-STD")
    factory.create(
        "line-operator",
        operator_code="OP-1",
        name="Operator OP-1",
        skill_grade="A",
        efficiency_bp=9000,
    )
    factory.create(
        "line-operator",
        operator_code="OP-2",
        name="Operator OP-2",
        skill_grade="A",
        efficiency_bp=7000,
    )
    produce(factory, 1000, entry_date="2026-03-20", defects=10)
    calculated = factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    assert calculated["total_cents"] == 2810
    board = factory.negative("finance incentive-payouts", as_of="2026-03-25")
    assert board["zero_payouts"] == 1
    assert board["rows"][0]["amount_cents"] == calculated["total_cents"]


def test_new_calculator_families_price_the_story() -> None:
    load_profile = run_calc(
        "utility-load-profile",
        {
            "hourly_kw": "100,200,300,200",
            "demand_rate_cents_per_kw": "500",
            "energy_rate_cents_per_kwh": "12.5",
        },
    )
    assert load_profile["total_charge_cents"] == 160000
    splice = run_calc(
        "roll-splice-plan",
        {"roll_lengths_m": "120,95,80", "lay_length_m": "250", "splice_loss_m": "0.5"},
    )
    assert splice["verdict"] == "lay_covered"
    needle = run_calc(
        "needle-control-reconciliation",
        {
            "issued": "120",
            "intact_returned": "113",
            "broken_complete": "7",
            "broken_missing_fragment": "0",
        },
    )
    assert needle["verdict"] == "needle_control_passed"
    storage = run_calc(
        "port-storage-tariff",
        {
            "containers": "6",
            "days": "18",
            "free_days": "7",
            "tier1_days": "7",
            "tier1_rate_cents_per_day": "4500",
            "tier2_rate_cents_per_day": "9000",
        },
    )
    assert storage["total_charge_cents"] == 405000
    reserve = run_calc(
        "chargeback-reserve",
        {
            "shipments": "240",
            "claim_rate_bp": "750",
            "avg_chargeback_cents": "180000",
            "dispute_success_bp": "3000",
        },
    )
    assert reserve["net_reserve_cents"] == 2268000
    flow = run_calc(
        "bundle-flow-time", {"stage_minutes": "30,45,20", "stations": "2,3,1", "bundles": "40"}
    )
    assert str(flow["makespan_minutes"]) == "875.00"


def test_operations_reports_answer_seeded_story(factory: Cli) -> None:
    _seed_workshop(factory)
    ship_month = factory.ok("report run", name="buyer-ship-month-value", as_of="2026-03-25")
    assert ship_month["rows"][0]["value_cents"] == 625000
    smv_load = factory.ok("report run", name="style-smv-load-open", as_of="2026-03-25")
    assert smv_load["rows"][0]["smv_minutes"] == 12500.0
    utility_month = factory.ok("report run", name="utility-cost-by-kind-month", as_of="2026-03-25")
    assert utility_month["total"] >= 1
    assert utility_month["rows"][0]["utility_kind"] == "electricity"
    container_mix = factory.ok("report run", name="booking-container-mix", as_of="2026-03-25")
    assert container_mix["rows"][0]["container_type"] == "40hq"
    assert container_mix["rows"][0]["bookings"] == 1
    lc_overdue = factory.ok("report run", name="lc-overdue-by-buyer", as_of="2026-03-25")
    assert lc_overdue["rows"][0]["overdue_cents"] == 187500
