"""Totals state real COUNTs under LIMIT, never the page size."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import Cli


def test_report_total_counts_beyond_limit(factory: Cli) -> None:
    page = factory.ok("report run", name="audit-activity", as_of="2026-04-10", limit=1)
    assert len(page["rows"]) == 1
    assert page["returned"] == 1
    assert page["total"] > 1
    full = factory.ok("report run", name="audit-activity", as_of="2026-04-10", limit=500)
    assert full["total"] == page["total"] == len(full["rows"])


def test_ageing_report_obeys_runner_limit(factory: Cli) -> None:
    factory.purchase_order("PO-2", quantity=500)
    page = factory.ok("report run", name="largest-open-orders", as_of="2026-04-10", limit=1)
    assert page["total"] == 2
    assert page["returned"] == 1


def test_search_total_counts_beyond_per_entity_limit(factory: Cli) -> None:
    for index in range(3):
        factory.buyer(f"B-S{index}", name=f"Searchable {index}", country="DE")
    page = factory.ok("search", term="Searchable", limit=1)
    assert page["total"] == 3
    assert page["returned"] == 1
    assert page["groups"][0]["matches"] == [{"code": "B-S0", "name": "Searchable 0"}]


def test_audit_list_and_export_totals(factory: Cli, tmp_path: Path) -> None:
    page = factory.ok("audit list", limit=1)
    assert len(page["rows"]) == 1
    assert page["returned"] == 1
    assert page["total"] > 10
    exported = factory.ok("audit export", path=str(tmp_path / "a.csv"), limit=2)
    assert exported["rows"] == 2
    assert exported["total"] >= page["total"]
    report = factory.ok(
        "report export",
        name="audit-activity",
        path=str(tmp_path / "r.csv"),
        as_of="2026-04-10",
        limit=1,
    )
    assert report["rows"] == 1
    assert report["total"] > 1
