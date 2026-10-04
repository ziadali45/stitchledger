"""Insight reports over seeded data, docs pinning and repo hygiene."""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from stitchledger.cli import all_commands
from stitchledger.engine import registry
from stitchledger.insights import REPORTS
from stitchledger.pipeline_watches import DQ_KINDS
from stitchledger.specs import ENTITIES
from tests.conftest import Cli, cut_plan, trim_stock

ROOT = Path(__file__).resolve().parent.parent


def seed_rich(factory: Cli, roll_inspected: Cli) -> Cli:
    factory.reservation(metres="1236")
    trim_stock(factory, 500)
    factory.ok("trim-stock transition", key="TRM-1", to="low")
    cut_plan(factory)
    bundle = factory.bundle(quantity=50)
    factory.ok("bundle move", key="BND-1", to_stage="sewing")
    factory.line_operator(operator_code="OP-01", name="Mona", efficiency_bp=9200)
    factory.production_entry(produced=500, defects=10, operators_present=25)
    inspection = factory.inspection()
    factory.defect_record(inspection_id=str(inspection["id"]), count=12)
    factory.ok(
        "inspection result",
        key="INS-1",
        defects_found=3,
        inspector="Nadia",
        inspected_date="2026-03-28",
    )
    factory.rework_order(bundle_id=str(bundle["id"]), quantity=5, opened_date="2026-03-10")
    factory.carton(quantity=500, gross_weight_kg="210")
    factory.invoice(amount_cents="3125.00")
    factory.certificate(
        kind="social_audit",
        issuer="Example Assurance",
        scope="Factory site",
        issued_date="2025-06-01",
        expiry_date="2026-05-15",
    )
    factory.audit_finding("FND-1", description="Needle control log gaps")
    factory.ok("purchase-order tna-generate", key="PO-1")
    return factory


def report(factory: Cli, name: str, as_of: str = "2026-04-10") -> dict:
    return factory.ok("report run", name=name, as_of=as_of, limit=50)


@pytest.fixture()
def rich_seeded(factory: Cli, roll_inspected: Cli) -> Cli:
    """Seeded factory enriched across every report area."""
    return seed_rich(factory, roll_inspected)


def test_every_report_runs_over_seeded_factory(factory: Cli, rich_seeded: Cli) -> None:
    listing = factory.ok("report list")
    assert listing["total"] == 664
    assert [row["name"] for row in listing["rows"]] == [r.name for r in REPORTS]
    assert len({row["name"] for row in listing["rows"]}) == listing["total"]
    for declared in REPORTS:
        every_report_result = report(factory, declared.name)
        assert every_report_result["report"] == declared.name
        assert every_report_result["description"] == declared.description
        assert every_report_result["total"] == len(every_report_result["rows"])
        assert isinstance(every_report_result["rows"], list)


def test_order_and_buyer_reports(factory: Cli, rich_seeded: Cli) -> None:
    by_status = report(factory, "orders-by-status")["rows"]
    assert by_status == [
        {
            "currency": "USD",
            "status": "confirmed",
            "orders": 1,
            "pieces": 1000,
            "value_cents": 625000,
        }
    ]
    book = report(factory, "buyer-order-book")["rows"]
    assert book[0]["buyer"] == "B-01"
    assert book[0]["value_cents"] == 625000
    due = report(factory, "shipments-due", as_of="2026-03-25")["rows"]
    assert due[0]["po"] == "PO-1"
    assert due[0]["days_to_ship"] == 7


def test_fabric_and_trim_reports(factory: Cli, rich_seeded: Cli) -> None:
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


def test_production_reports(factory: Cli, rich_seeded: Cli) -> None:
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


def test_quality_reports(factory: Cli, rich_seeded: Cli) -> None:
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


def test_finance_compliance_and_planning_reports(factory: Cli, rich_seeded: Cli) -> None:
    packed = report(factory, "packed-by-order")["rows"]
    assert packed[0]["po"] == "PO-1"
    assert packed[0]["pieces"] == 500
    assert packed[0]["cartons"] == 1
    fill = report(factory, "carton-fill-by-colour")["rows"]
    assert fill[0]["pieces_per_carton"] == "500.00"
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
        reports_on_result = cli.ok("report run", name=declared.name, as_of="2026-04-10")
        assert reports_on_result["rows"] == [] or declared.name in {
            "wip-by-stage",
            "audit-activity",
            "plan-capacity-cover-days",
        }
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
    assert "Leaf commands: 510" in rendered
    assert len(all_commands()) == 510
    assert (len(ENTITIES), len(registry()), len(REPORTS)) == (52, 1548, 664)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "52 entities, 1,548 calculators and 664 insight reports" in readme
    # Data-quality counts pin dynamically so docs cannot go stale
    # the way the runbook count once did.
    assert f"{len(DQ_KINDS)} data-quality assertions" in readme
    runbook = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    assert f"The {len(DQ_KINDS)} `dq_` data-quality" in runbook
    assert "init --actor amina" not in runbook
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
    for tracked_tree_name in tracked_files():
        path = Path(tracked_tree_name)
        assert path.name not in forbidden_names, tracked_tree_name
        assert not tracked_tree_name.endswith(forbidden_suffixes), tracked_tree_name
        assert "__pycache__" not in path.parts, tracked_tree_name
        assert ".venv" not in path.parts, tracked_tree_name
        assert "htmlcov" not in path.parts, tracked_tree_name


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

    assert stitchledger.__version__ == "1.0.1"
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.0.1" in changelog
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in pyproject


def test_lockfile_matches_declared_runtime_dependencies() -> None:
    """uv.lock must carry exactly the runtime specifiers pyproject states.

    ``uv sync --locked`` already refuses a stale lock in CI; this pin
    makes the same drift fail in the suite, where it is seen first.
    """
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies = \[(.*?)\]", pyproject, re.M | re.S)
    assert block is not None
    declared = dict(re.findall(r'"([a-z0-9-]+)([^"]*)"', block.group(1)))
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    locked = dict(re.findall(r'\{ name = "([a-z0-9-]+)", specifier = "([^"]+)" \}', lock))
    runtime = {name: locked[name] for name in declared if name in locked}
    assert runtime == declared
    for name, specifier in declared.items():
        assert "<" in specifier, f"{name} needs an upper bound"


def test_ci_runs_the_readme_quickstart() -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for step in ("init --actor-name amina", "buyer create --actor amina", "health"):
        assert step in ci, step
