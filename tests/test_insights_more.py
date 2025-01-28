"""Round-2 insight reports over the new tables."""

from __future__ import annotations

from tests.conftest import Cli, accept_final, assert_reports, pack
from tests.test_compliance import finding_with_capa, restriction
from tests.test_grading import seed_rules
from tests.test_materials import make_test
from tests.test_trade import milestone

NEW_REPORTS = [
    "fabric-test-failures",
    "remnant-stock",
    "finishing-progress",
    "lc-milestones-due",
    "capa-actions-overdue",
    "cost-actuals-by-order",
    "chemical-restrictions-active",
    "grade-rules-by-style",
    "shipment-packing",
    "operator-efficiency",
    "buyer-payment-behaviour",
    "cut-plan-efficiency",
    "reservations-by-order",
    "defects-by-category",
]


def report(factory: Cli, name: str, as_of: str = "2026-03-20") -> dict:
    return factory.ok("report run", name=name, as_of=as_of)


def test_every_new_report_runs_on_seeded_factory(factory: Cli) -> None:
    assert_reports(factory, NEW_REPORTS)


def test_reports_reflect_round2_data(factory: Cli) -> None:
    restriction(factory)
    make_test(factory, "FT-1", "shrinkage", "-5", "4")
    factory.ok("fabric-test verdict", key="FT-1")
    seed_rules(factory)
    milestone(factory, "LC-1", 5000, due="2026-03-01")
    finding_with_capa(factory)
    factory.create("cost-actual", amount_cents="3000.00")
    pack(factory, 1000)
    accept_final(factory)
    factory.create("shipment", code="SHP-1")
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")

    failures = report(factory, "fabric-test-failures")
    assert failures["rows"] == [{"kind": "shrinkage", "failures": 1, "rolls": 1}]
    chemical = report(factory, "chemical-restrictions-active")
    assert chemical["rows"][0]["substance"] == "formaldehyde"
    grades = report(factory, "grade-rules-by-style")
    assert grades["rows"] == [{"style": "ST-100", "measurements": 2, "sizes": 3, "rules": 6}]
    lc = report(factory, "lc-milestones-due")
    assert lc["rows"][0]["milestone"] == "LC-1"
    assert lc["rows"][0]["amount_cents"] == 312500
    assert lc["rows"][0]["days_to_due"] == -19
    capa = report(factory, "capa-actions-overdue")
    assert [row["action_code"] for row in capa["rows"]] == ["CAPA-1"]
    assert capa["rows"][0]["severity"] == "critical"
    costs = report(factory, "cost-actuals-by-order")
    assert costs["rows"] == [{"po": "PO-1", "actual_cents": 300000, "entries": 1}]
    packing = report(factory, "shipment-packing")
    assert packing["rows"] == [
        {"shipment": "SHP-1", "declared": 1000, "cartons": 1, "linked_pieces": 1000}
    ]


def test_report_row_grammar_refuses_malformed_rows() -> None:
    from stitchledger.report_types import reports

    parsed = reports("open-orders | Open orders | SELECT code FROM purchase_orders LIMIT :limit")
    assert parsed[0].name == "open-orders"
    assert parsed[0].description == "Open orders"
    for declared in (
        "missing-separators SELECT code FROM purchase_orders",
        "Bad Name | Description | SELECT code FROM purchase_orders",
        "no-description |  | SELECT code FROM purchase_orders",
        "write-attempt | Description | DELETE FROM purchase_orders",
        "two-statements | Description | SELECT code FROM purchase_orders; SELECT 1",
    ):
        try:
            reports(declared)
        except ValueError:
            pass
        else:  # pragma: no cover - every malformed row must refuse
            raise AssertionError(f"malformed report row accepted: {declared!r}")
    try:
        reports(
            "same-name | One | SELECT code FROM purchase_orders",
            "same-name | Two | SELECT code FROM buyers",
        )
    except ValueError as error:
        assert "duplicate" in str(error)
    else:  # pragma: no cover - duplicates must refuse
        raise AssertionError("duplicate report name accepted")


def test_report_limit_is_bound_by_the_runner(factory: Cli) -> None:
    """Declared SQL ends at ORDER BY; the runner binds LIMIT once."""
    factory.create("purchase-order", "PO-2", quantity=500)
    factory.create("purchase-order", "PO-3", quantity=250)
    full = report(factory, "remaining-work-by-order")
    assert full["total"] == 3
    capped = factory.ok("report run", name="remaining-work-by-order", as_of="2026-03-20", limit=2)
    assert capped["total"] == 2
    assert [row["po"] for row in capped["rows"]] == [row["po"] for row in full["rows"][:2]]
