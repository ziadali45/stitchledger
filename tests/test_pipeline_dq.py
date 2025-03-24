"""Pipeline data-quality assertions: pass, fail and exit contract."""

from __future__ import annotations

from tests.conftest import Cli


def test_dq_matrix_passes_without_lines(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"
    assert run["summary"]["orders_matrix_mismatch"] == 0


def test_dq_matrix_fails_on_mismatched_lines(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=400)
    run = factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "fail"
    assert run["summary"]["orders_matrix_mismatch"] == 1


def test_dq_cartons_fails_when_overpacked(factory: Cli) -> None:
    factory.carton(code="CTN-1", quantity=1001, gross_weight_kg="210")
    run = factory.negative("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    assert run["summary"]["orders_overpacked"] == 1


def test_dq_production_passes_clean(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_production", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"


def test_watch_kinds_still_answer_zero(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="due_work", as_of="2026-03-20")
    assert "assertion" not in run["summary"]
