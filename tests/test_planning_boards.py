"""Planning and workshop board outcomes over the seeded factory."""

from __future__ import annotations

from tests.conftest import Cli, certificate, produce


def test_tna_slack_board_open_tasks_by_order(factory: Cli) -> None:
    factory.create(
        "tna-task", po_id="PO-1", name="Fabric in house", owner="amina", planned_date="2026-03-01"
    )
    slack_board = factory.negative("planning tna-slack", as_of="2026-03-25")
    assert slack_board["verdict"] == "tna_at_risk"
    assert slack_board["orders"] >= 1
    assert slack_board["overdue_tasks"] >= 1
    order_entry = next(entry for entry in slack_board["rows"] if entry["po"] == "PO-1")
    assert order_entry["ship_date"] == "2026-04-01"
    assert order_entry["days_to_ship"] == 7
    assert order_entry["open_tasks"] >= 1
    assert order_entry["state"] in ("overdue_present", "blocked_present")


def test_amendment_ageing_board_proposed_kinds(factory: Cli) -> None:
    empty_board = factory.ok("planning amendment-ageing", as_of="2026-03-25")
    assert empty_board["verdict"] == "amendments_current"
    assert empty_board["proposed"] == 0
    factory.create(
        "order-amendment", code="AMD-1", kind="quantity", new_quantity=1200, reason="buyer upsized"
    )
    ageing_board = factory.negative("planning amendment-ageing", as_of="2030-01-01")
    assert ageing_board["verdict"] == "amendments_stale"
    assert ageing_board["proposed"] == 1
    assert ageing_board["aged_over_fortnight"] == 1
    (quantity_entry,) = ageing_board["rows"]
    assert quantity_entry["kind"] == "quantity"
    assert quantity_entry["orders"] == 1
    assert quantity_entry["max_age_days"] > 14


def test_certificate_horizon_board_expired_and_expiring(factory: Cli) -> None:
    certificate(factory, "CERT-OLD", "social_audit", "2026-01-01")
    certificate(factory, "CERT-SOON", "organic", "2026-05-01")
    certificate(factory, "CERT-FAR", "chemical", "2027-06-01")
    horizon_board = factory.negative(
        "quality certificate-horizon", as_of="2026-03-25", horizon_days=90
    )
    assert horizon_board["verdict"] == "certificates_expired"
    assert horizon_board["already_expired"] == 1
    assert horizon_board["expiring_in_horizon"] == 1
    by_kind = {entry["kind"]: entry for entry in horizon_board["rows"]}
    assert by_kind["social_audit"]["already_expired"] == 1
    assert by_kind["organic"]["expiring_in_horizon"] == 1
    assert by_kind["chemical"]["expiring_in_horizon"] == 0


def test_certification_gap_board_cliff_skill(factory: Cli) -> None:
    factory.create(
        "operator-certification",
        code="CERT-OP1",
        operator_code="OP-1",
        skill="sewing",
        expiry_date="2026-04-15",
    )
    factory.create(
        "operator-certification",
        code="CERT-OP2",
        operator_code="OP-2",
        skill="quality",
        expiry_date="2027-04-15",
    )
    gap_board = factory.negative("quality certification-gap", as_of="2026-03-25", horizon_days=60)
    assert gap_board["verdict"] == "certification_cliff"
    assert gap_board["cliff_skills"] == 1
    by_skill = {entry["skill"]: entry for entry in gap_board["rows"]}
    assert by_skill["sewing"]["state"] == "cliff_risk"
    assert by_skill["sewing"]["active_valid"] == 1
    assert by_skill["sewing"]["advanced_valid"] == 1
    assert by_skill["quality"]["state"] == "covered"


def test_wash_batch_board_done_and_failed(factory: Cli) -> None:
    factory.create("wash-recipe", code="WR-1")
    factory.create("wash-batch", code="WB-1", quantity=500, garment_weight_kg="125")
    factory.ok("wash-batch transition", key="WB-1", to="running")
    factory.ok("wash-batch complete", key="WB-1", shrinkage_bp=320, completed_date="2026-03-10")
    factory.create("wash-batch", code="WB-2", quantity=300, garment_weight_kg="75")
    factory.ok("wash-batch transition", key="WB-2", to="running")
    factory.ok("wash-batch fail", key="WB-2", reason="machine fault")
    wash_board = factory.negative("planning wash-batches", as_of="2027-01-15", days=365)
    assert wash_board["verdict"] == "wash_failures"
    assert wash_board["failed_batches"] == 1
    (enzyme_entry,) = wash_board["rows"]
    assert enzyme_entry["process"] == "enzyme"
    assert enzyme_entry["done_batches"] == 1
    assert enzyme_entry["failed_batches"] == 1
    assert enzyme_entry["pieces"] == 800
    assert enzyme_entry["avg_shrinkage_bp"] == 320.0
    assert enzyme_entry["avg_target_bp"] == 300.0


def test_label_batch_board_void_share(factory: Cli) -> None:
    factory.create("label-batch", code="LB-1", label_count=100)
    factory.create("label-batch", code="LB-2", kind="piece", prefix="PCE", label_count=50)
    factory.ok("label-batch void", key="LB-2", reason="printer jam")
    label_board = factory.negative("planning label-batches", as_of="2026-03-25")
    assert label_board["verdict"] == "label_voids_present"
    assert label_board["void_batches"] == 1
    by_kind = {entry["kind"]: entry for entry in label_board["rows"]}
    assert by_kind["piece"]["void_batches"] == 1
    assert by_kind["piece"]["void_labels"] == 50
    assert by_kind["piece"]["void_share_pct"] == "100.00"
    assert by_kind["carton"]["issued_batches"] == 1
    assert by_kind["carton"]["void_share_pct"] == "0.00"


def test_incentive_payout_board_zero_share(factory: Cli) -> None:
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
    factory.ok("incentive calculate", key="INC-STD", line="L-1", period="2026-03")
    payout_board = factory.negative("finance incentive-payouts", as_of="2026-03-25")
    assert payout_board["verdict"] == "incentive_zeroes_present"
    assert payout_board["zero_payouts"] == 1
    (period_entry,) = payout_board["rows"]
    assert period_entry["period"] == "2026-03"
    assert period_entry["payouts"] == 2
    assert period_entry["operators"] == 2
    assert period_entry["amount_cents"] == 2810
    assert period_entry["zero_share_pct"] == "50.00"


def test_fit_comment_board_critical_open(factory: Cli) -> None:
    factory.create("sample", code="SMP-FIT")
    factory.create(
        "fit-comment",
        code="FC-1",
        sample_id="SMP-FIT",
        area="sleeve",
        comment="sleeve pitch twisted",
        severity="critical",
    )
    factory.create(
        "fit-comment",
        code="FC-2",
        sample_id="SMP-FIT",
        area="hem",
        comment="hem uneven",
        severity="minor",
    )
    comment_board = factory.negative("quality fit-comments", as_of="2030-01-01")
    assert comment_board["verdict"] == "fit_critical_open"
    assert comment_board["critical_open"] == 1
    top_entry = comment_board["rows"][0]
    assert top_entry["area"] == "sleeve"
    assert top_entry["severity"] == "critical"
    assert top_entry["open_comments"] == 1
    assert top_entry["max_age_days"] > 14
