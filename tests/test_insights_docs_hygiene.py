"""Insight reports over seeded data, docs pinning and repo hygiene."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

from tests.conftest import Cli, inspect_roll_ok

from stitchledger.cli import all_commands
from stitchledger.insights import REPORTS

ROOT = Path(__file__).resolve().parent.parent


def seed_rich(factory: Cli) -> Cli:
    inspect_roll_ok(factory)
    factory.ok("reservation create", code="RSV-1", po_id="PO-1", roll_id="R-1", metres="1236")
    factory.ok(
        "trim-stock create",
        code="TRM-1",
        item_code="LBL-1",
        description="Care labels",
        quantity=500,
        unit="piece",
        unit_cost_cents="0.10",
        status="low",
    )
    factory.ok(
        "cut-plan create",
        code="CP-1",
        po_id="PO-1",
        marker_length_m="6.5",
        plies=80,
        planned_qty=1000,
    )
    bundle = factory.ok(
        "bundle create", code="BND-1", cut_plan_id="CP-1", colour="navy", size="M", quantity=50
    )
    factory.ok("bundle move", key="BND-1", to_stage="sewing")
    factory.ok(
        "line-operator create",
        line_id="L-1",
        operator_code="OP-01",
        name="Mona",
        skill_grade="A",
        efficiency_bp=9200,
    )
    factory.ok(
        "production-entry create",
        line_id="L-1",
        po_id="PO-1",
        entry_date="2026-03-02",
        hour=9,
        produced=500,
        defects=10,
        operators_present=25,
    )
    inspection = factory.ok(
        "inspection create", code="INS-1", po_id="PO-1", kind="final", lot_size=1000
    )
    factory.ok(
        "defect-record create",
        inspection_id=str(inspection["id"]),
        defect_code="open-seam",
        category="stitching",
        count=12,
        severity="major",
    )
    factory.ok(
        "inspection result",
        key="INS-1",
        defects_found=3,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    factory.ok(
        "rework-order create",
        code="RW-1",
        bundle_id=str(bundle["id"]),
        defect_code="open-seam",
        quantity=5,
        opened_date="2026-03-10",
    )
    factory.ok(
        "carton create",
        code="CTN-1",
        po_id="PO-1",
        colour="navy",
        size_mix="S:M:L 1:2:1",
        quantity=500,
        gross_weight_kg="210",
    )
    factory.ok(
        "invoice create",
        code="INV-1",
        buyer_id="B-01",
        po_id="PO-1",
        amount_cents="3125.00",
        issued_date="2026-04-05",
        due_date="2026-05-20",
    )
    factory.ok(
        "certificate create",
        code="CERT-1",
        kind="social_audit",
        issuer="Example Assurance",
        scope="Factory site",
        issued_date="2025-06-01",
        expiry_date="2026-05-15",
    )
    factory.ok(
        "audit-finding create",
        code="FND-1",
        buyer_id="B-01",
        category="quality",
        severity="major",
        description="Needle control log gaps",
        due_date="2026-04-15",
    )
    factory.ok("purchase-order tna-generate", key="PO-1")
    return factory


def report(factory: Cli, name: str, as_of: str = "2026-04-10") -> dict:
    return factory.ok("report run", name=name, as_of=as_of, limit=50)


def test_every_report_runs_over_seeded_factory(factory: Cli) -> None:
    seed_rich(factory)
    listing = factory.ok("report list")
    assert listing["total"] == 24
    assert [row["name"] for row in listing["rows"]] == sorted(
        row["name"] for row in listing["rows"]
    ) or listing["total"] == len(REPORTS)
    for declared in REPORTS:
        result = report(factory, declared.name)
        assert result["report"] == declared.name
        assert result["description"] == declared.description
        assert result["total"] == len(result["rows"])
        assert isinstance(result["rows"], list)


def test_order_and_buyer_reports(factory: Cli) -> None:
    seed_rich(factory)
    by_status = report(factory, "orders-by-status")["rows"]
    assert by_status == [
        {"status": "confirmed", "orders": 1, "pieces": 1000, "value_cents": 625000}
    ]
    book = report(factory, "buyer-order-book")["rows"]
    assert book[0]["buyer"] == "B-01"
    assert book[0]["value_cents"] == 625000
    due = report(factory, "shipments-due", as_of="2026-03-25")["rows"]
    assert due[0]["po"] == "PO-1"
    assert due[0]["days_to_ship"] == 7


def test_fabric_and_trim_reports(factory: Cli) -> None:
    seed_rich(factory)
    position = report(factory, "fabric-position")["rows"]
    assert position[0]["fabric_code"] == "FAB-1"
    assert position[0]["rolls"] == 1
    assert float(position[0]["inspected_m"]) == 1500.0
    held = report(factory, "reservations-held")["rows"]
    assert held[0]["po"] == "PO-1"
    assert float(held[0]["held_m"]) == 1236.0
    assert report(factory, "rolls-awaiting-inspection")["rows"] == []
    low = report(factory, "trim-low-stock")["rows"]
    assert low[0]["item_code"] == "LBL-1"
    assert low[0]["quantity"] == 500


def test_production_reports(factory: Cli) -> None:
    seed_rich(factory)
    cutting = report(factory, "cutting-progress")["rows"]
    assert cutting[0]["po"] == "PO-1"
    wip = {row["stage"]: row for row in report(factory, "wip-by-stage")["rows"]}
    assert wip["sewing"]["pieces"] == 50
    output = report(factory, "line-output")["rows"]
    assert output[0]["produced"] == 500
    dhu = report(factory, "dhu-by-line")["rows"]
    assert float(dhu[0]["dhu"]) == 2.0
    skills = report(factory, "operator-skill-mix")["rows"]
    assert skills[0]["skill_grade"] == "A"
    assert skills[0]["operators"] == 1


def test_quality_reports(factory: Cli) -> None:
    seed_rich(factory)
    results = report(factory, "inspection-results")["rows"]
    assert any(row["kind"] == "final" and row["result"] == "accept" for row in results)
    pareto = report(factory, "defect-pareto")["rows"]
    assert pareto[0]["defect_code"] == "open-seam"
    assert pareto[0]["total"] == 12
    rework = report(factory, "rework-open")["rows"]
    assert rework[0]["code"] == "RW-1"
    findings = report(factory, "audit-findings-open")["rows"]
    assert findings[0]["severity"] == "major"
    assert findings[0]["findings"] == 1


def test_finance_compliance_and_planning_reports(factory: Cli) -> None:
    seed_rich(factory)
    packed = report(factory, "packed-by-order")["rows"]
    assert packed[0]["po"] == "PO-1"
    assert packed[0]["pieces"] == 500
    assert packed[0]["cartons"] == 1
    ageing = report(factory, "invoice-ageing", as_of="2026-05-01")["rows"]
    assert ageing[0]["outstanding_cents"] == 312500
    certs = report(factory, "certificates-expiring", as_of="2026-04-10")["rows"]
    assert certs[0]["code"] == "CERT-1"
    overdue = report(factory, "tna-overdue", as_of="2026-04-10")["rows"]
    assert len(overdue) == 12
    smv = report(factory, "style-smv")["rows"]
    assert smv[0]["style"] == "ST-100"
    assert smv[0]["operations"] == 2
    activity = report(factory, "audit-activity")["rows"]
    assert any(row["actor"] == "amina" for row in activity)
    assert report(factory, "bundle-shortages")["rows"] == []
    assert report(factory, "shipment-schedule")["rows"] == []


def test_reports_on_empty_factory_and_refusals(cli: Cli) -> None:
    for declared in REPORTS:
        result = cli.ok("report run", name=declared.name, as_of="2026-04-10")
        assert result["rows"] == [] or declared.name in {"wip-by-stage", "audit-activity"}
    unknown = cli.refused("report run", name="nope", expect=2)
    assert unknown["error"] == "unknown_report"
    bad_limit = cli.refused("report run", name="orders-by-status", limit=9999, expect=2)
    assert bad_limit["error"] == "out_of_range"


def test_command_reference_is_pinned_to_live_table() -> None:
    spec = importlib.util.spec_from_file_location(
        "generate_docs", ROOT / "scripts" / "generate_docs.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rendered = module.render()
    assert (ROOT / "docs" / "commands.md").read_text(encoding="utf-8") == rendered
    assert "Leaf commands: 156" in rendered
    assert len(all_commands()) == 156
    names = [command.name for command in all_commands()]
    assert len(names) == len(set(names))


def test_readme_sections_and_quickstart_flags() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for section in (
        "## Quick start",
        "## What it tracks",
        "## Health checks and observability",
        "## Data safety",
        "## Troubleshooting",
        "## Documentation",
        "## Contributing",
        "## Licence",
    ):
        assert section in readme, section
    assert "init --actor-name amina" in readme
    assert "init --actor amina" not in readme


def tracked_files() -> list[str]:
    out = subprocess.run(  # noqa: S603 - fixed git argv, no shell
        [shutil.which("git") or "git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return out.stdout.splitlines()


def test_tracked_tree_hygiene() -> None:
    forbidden_names = {"STATE.md", "TODO.md", "PLAN.md", "NOTES.md", "SCRATCH.md", ".env"}
    forbidden_suffixes = (".log", ".pyc", ".db", ".sqlite", ".coverage")
    for name in tracked_files():
        path = Path(name)
        assert path.name not in forbidden_names, name
        assert not name.endswith(forbidden_suffixes), name
        assert "__pycache__" not in path.parts, name
        assert ".venv" not in path.parts, name
        assert "htmlcov" not in path.parts, name


def test_gitignore_covers_internal_and_secret_patterns() -> None:
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (
        ".env",
        "!.env.example",
        "*.log",
        "__pycache__/",
        ".pytest_cache/",
        ".ruff_cache/",
        ".mypy_cache/",
        ".coverage",
        "htmlcov/",
        "dist/",
        "build/",
        "*.egg-info/",
        ".venv/",
        "node_modules/",
        ".DS_Store",
        "STATE.md",
        "TODO.md",
        "PLAN.md",
        "NOTES.md",
        "SCRATCH.md",
    ):
        assert pattern in ignore, pattern


def test_version_single_source_and_changelog() -> None:
    import stitchledger

    assert stitchledger.__version__ == "0.1.0"
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "0.1.0" in changelog
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in pyproject
