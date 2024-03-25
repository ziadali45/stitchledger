"""Fabric inspection/reservation and AQL quality outcomes end to end."""

from __future__ import annotations

from tests.conftest import Cli, inspect_roll_ok


def reserve(cli: Cli, code: str, metres: str) -> dict:
    return cli.ok(
        "reservation",
        "create",
        "--code",
        code,
        "--po-id",
        "PO-1",
        "--roll-id",
        "R-1",
        "--metres",
        metres,
    )


def open_final(cli: Cli, code: str, lot: int = 1000, aql: str = "2.5") -> dict:
    return cli.ok(
        "inspection",
        "create",
        "--code",
        code,
        "--po-id",
        "PO-1",
        "--kind",
        "final",
        "--lot-size",
        str(lot),
        "--aql",
        aql,
    )


def close(cli: Cli, code: str, defects: int) -> dict:
    return cli.ok(
        "inspection",
        "result",
        "--key",
        code,
        "--defects-found",
        str(defects),
        "--inspector",
        "Nadia",
        "--inspected-date",
        "2026-03-20",
    )


def test_roll_inspection_accepts_with_four_point_score(factory: Cli) -> None:
    result = inspect_roll_ok(factory)
    assert result["status"] == "inspected"
    assert result["inspected_m"] == "1500"
    score = result["four_point"]
    assert score["verdict"] == "accept"
    assert score["points_per_100_sq_yd"] == "0.93"
    assert score["limit_points"] == "40"
    position = factory.ok("fabric-roll", "position", "--key", "R-1")
    assert position == {
        "roll": "R-1",
        "status": "inspected",
        "length_m": "1500",
        "inspected_m": "1500",
        "held_m": "0",
        "issued_m": "0",
        "free_m": "1500",
        "uninspected_m": "0",
    }


def test_roll_inspection_rejects_over_point_limit(factory: Cli) -> None:
    result = factory.ok(
        "fabric-roll",
        "inspect",
        "--key",
        "R-1",
        "--inspected-m",
        "1500",
        "--points",
        "2000",
        "--length-yards",
        "1640",
        "--width-inches",
        "71",
    )
    assert result["status"] == "rejected"
    assert result["four_point"]["verdict"] == "reject"
    refused = factory.refused(
        "reservation",
        "create",
        "--code",
        "RSV-1",
        "--po-id",
        "PO-1",
        "--roll-id",
        "R-1",
        "--metres",
        "10",
    )
    assert refused["error"] == "roll_not_inspected"


def test_inspected_metres_cannot_exceed_roll_length(factory: Cli) -> None:
    refused = factory.refused(
        "fabric-roll",
        "inspect",
        "--key",
        "R-1",
        "--inspected-m",
        "1501",
        "--points",
        "0",
        "--length-yards",
        "1640",
        "--width-inches",
        "71",
    )
    assert refused["error"] == "inspected_exceeds_length"
    shown = factory.ok("fabric-roll", "show", "--key", "R-1")
    assert shown["status"] == "received"


def test_reserve_before_inspection_refused(factory: Cli) -> None:
    refused = factory.refused(
        "reservation",
        "create",
        "--code",
        "RSV-1",
        "--po-id",
        "PO-1",
        "--roll-id",
        "R-1",
        "--metres",
        "100",
    )
    assert refused["error"] == "roll_not_inspected"
    assert factory.ok("reservation", "list")["total"] == 0


def test_reservation_holds_exact_metres_and_blocks_over_issue(factory: Cli) -> None:
    inspect_roll_ok(factory)
    held = reserve(factory, "RSV-1", "1236.50")
    assert held["status"] == "held"
    assert held["created_by"] == "amina"
    assert held["position"]["held_m"] == "1236.50"
    assert held["position"]["free_m"] == "263.50"
    roll = factory.ok("fabric-roll", "show", "--key", "R-1")
    assert roll["status"] == "reserved"
    refused = factory.refused(
        "reservation",
        "create",
        "--code",
        "RSV-2",
        "--po-id",
        "PO-1",
        "--roll-id",
        "R-1",
        "--metres",
        "263.51",
    )
    assert refused["error"] == "insufficient_fabric"
    assert refused["details"]["free_m"] == "263.50"
    exact = reserve(factory, "RSV-2", "263.50")
    assert exact["position"]["free_m"] == "0.00"


def test_issue_and_release_move_position_and_roll_status(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1000")
    reserve(factory, "RSV-2", "500")
    issued = factory.ok("reservation", "issue", "--key", "RSV-1")
    assert issued["status"] == "issued"
    assert issued["position"]["issued_m"] == "1000"
    assert issued["position"]["held_m"] == "500"
    assert factory.ok("fabric-roll", "show", "--key", "R-1")["status"] == "reserved"
    released = factory.ok("reservation", "release", "--key", "RSV-2")
    assert released["status"] == "released"
    assert released["position"]["free_m"] == "500"
    # Free metres are reservable again, so the roll returns to inspected.
    assert factory.ok("fabric-roll", "show", "--key", "R-1")["status"] == "inspected"
    reserve(factory, "RSV-3", "500")
    again = factory.refused("reservation", "issue", "--key", "RSV-1")
    assert again["error"] == "bad_transition"
    release_issued = factory.refused("reservation", "release", "--key", "RSV-1")
    assert release_issued["error"] == "bad_transition"


def test_full_issue_exhausts_roll(factory: Cli) -> None:
    inspect_roll_ok(factory)
    reserve(factory, "RSV-1", "1500")
    factory.ok("reservation", "issue", "--key", "RSV-1")
    position = factory.ok("fabric-roll", "position", "--key", "R-1")
    assert position["status"] == "exhausted"
    assert position["free_m"] == "0"
    refused = factory.refused(
        "fabric-roll",
        "inspect",
        "--key",
        "R-1",
        "--inspected-m",
        "10",
        "--points",
        "0",
        "--length-yards",
        "11",
        "--width-inches",
        "71",
    )
    assert refused["error"] == "bad_transition"


def test_partial_inspection_limits_reservable_metres(factory: Cli) -> None:
    inspect_roll_ok(factory, metres="900")
    position = factory.ok("fabric-roll", "position", "--key", "R-1")
    assert position["uninspected_m"] == "600"
    assert position["free_m"] == "900"
    refused = factory.refused(
        "reservation",
        "create",
        "--code",
        "RSV-1",
        "--po-id",
        "PO-1",
        "--roll-id",
        "R-1",
        "--metres",
        "900.01",
    )
    assert refused["error"] == "insufficient_fabric"


def test_inspection_plan_is_derived_not_caller_supplied(factory: Cli) -> None:
    opened = open_final(factory, "INS-1")
    assert opened["sample_size"] == 80
    assert opened["accept_no"] == 7
    assert opened["reject_no"] == 8
    assert opened["result"] == "pending"
    assert opened["status"] == "open"
    assert opened["plan"]["code_letter"] == "J"
    tight = open_final(factory, "INS-2", aql="1.0")
    assert tight["accept_no"] < opened["accept_no"]
    small = open_final(factory, "INS-3", lot=40)
    assert small["sample_size"] == 8


def test_inspection_accept_at_accept_number_reject_at_reject(factory: Cli) -> None:
    open_final(factory, "INS-1")
    accepted = close(factory, "INS-1", 7)
    assert accepted["verdict"] == "accept"
    assert accepted["result"] == "accept"
    assert accepted["status"] == "closed"
    assert accepted["inspector"] == "Nadia"
    open_final(factory, "INS-2")
    rejected = close(factory, "INS-2", 8)
    assert rejected["verdict"] == "reject"
    reopen = factory.refused(
        "inspection",
        "result",
        "--key",
        "INS-2",
        "--defects-found",
        "0",
        "--inspector",
        "Nadia",
        "--inspected-date",
        "2026-03-21",
    )
    assert reopen["error"] == "bad_transition"


def test_defects_cannot_exceed_sample(factory: Cli) -> None:
    open_final(factory, "INS-1", lot=40)
    refused = factory.refused(
        "inspection",
        "result",
        "--key",
        "INS-1",
        "--defects-found",
        "9",
        "--inspector",
        "Nadia",
        "--inspected-date",
        "2026-03-20",
    )
    assert refused["error"] == "defects_exceed_sample"
    shown = factory.ok("inspection", "show", "--key", "INS-1")
    assert shown["status"] == "open"


def test_release_check_needs_latest_closed_audit_accepted(factory: Cli) -> None:
    code, payload, _ = factory.run("purchase-order", "release-check", "--key", "PO-1")
    assert code == 1
    assert payload["releasable"] is False
    assert payload["latest_audit"] is None
    open_final(factory, "INS-1")
    close(factory, "INS-1", 20)
    code, payload, _ = factory.run("purchase-order", "release-check", "--key", "PO-1")
    assert code == 1
    assert payload["latest_result"] == "reject"
    assert payload["rejected_audits"] == 1
    open_final(factory, "INS-2")
    close(factory, "INS-2", 2)
    released = factory.ok("purchase-order", "release-check", "--key", "PO-1")
    assert released["releasable"] is True
    assert released["accepted_audits"] == 1
    assert released["latest_audit"] == "INS-2"
    # A later reject blocks shipment again: latest closed audit decides.
    open_final(factory, "INS-3")
    close(factory, "INS-3", 30)
    code, payload, _ = factory.run("purchase-order", "release-check", "--key", "PO-1")
    assert code == 1
    assert payload["latest_audit"] == "INS-3"


def test_inline_inspection_does_not_release_shipment(factory: Cli) -> None:
    factory.ok(
        "inspection",
        "create",
        "--code",
        "INS-IN",
        "--po-id",
        "PO-1",
        "--kind",
        "inline",
        "--lot-size",
        "1000",
    )
    close(factory, "INS-IN", 0)
    code, payload, _ = factory.run("purchase-order", "release-check", "--key", "PO-1")
    assert code == 1
    assert payload["accepted_audits"] == 0


def test_defect_pareto_shares_and_cumulative(factory: Cli) -> None:
    opened = open_final(factory, "INS-1")
    rows = [
        ("open-seam", "stitching", 30, "major"),
        ("stain", "fabric", 10, "minor"),
        ("broken-stitch", "stitching", 10, "major"),
    ]
    for defect_code, category, count, severity in rows:
        factory.ok(
            "defect-record",
            "create",
            "--inspection-id",
            str(opened["id"]),
            "--defect-code",
            defect_code,
            "--category",
            category,
            "--count",
            str(count),
            "--severity",
            severity,
        )
    pareto = factory.ok("defect", "pareto", "--po", "PO-1")
    assert pareto["total_defects"] == 50
    first = pareto["rows"][0]
    assert first["defect_code"] == "open-seam"
    assert first["share_pct"] == "60.00"
    assert first["cumulative_pct"] == "60.00"
    assert pareto["rows"][-1]["cumulative_pct"] == "100.00"
    other = factory.ok("defect", "pareto")
    assert other["total_defects"] == 50


def test_rework_order_lifecycle(factory: Cli) -> None:
    factory.ok(
        "cut-plan",
        "create",
        "--code",
        "CP-1",
        "--po-id",
        "PO-1",
        "--marker-length-m",
        "6.5",
        "--plies",
        "80",
        "--planned-qty",
        "1000",
    )
    bundle = factory.ok(
        "bundle",
        "create",
        "--code",
        "BND-1",
        "--cut-plan-id",
        "CP-1",
        "--colour",
        "navy",
        "--size",
        "M",
        "--quantity",
        "50",
    )
    rework = factory.ok(
        "rework-order",
        "create",
        "--code",
        "RW-1",
        "--bundle-id",
        str(bundle["id"]),
        "--defect-code",
        "open-seam",
        "--quantity",
        "12",
        "--opened-date",
        "2026-03-10",
    )
    assert rework["status"] == "open"
    factory.ok("rework-order", "transition", "--key", "RW-1", "--to", "in_progress")
    done = factory.ok("rework-order", "transition", "--key", "RW-1", "--to", "done")
    assert done["status"] == "done"
    refused = factory.refused("rework-order", "transition", "--key", "RW-1", "--to", "open")
    assert refused["error"] == "bad_transition"
