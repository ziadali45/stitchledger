"""Pipeline lineage fields and bundle import records."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import Cli
from tests.test_pipeline_dq import legacy_row

from stitchledger.pipeline_watches import DQ_KINDS


def test_pipeline_run_records_actor_and_assertion(factory: Cli) -> None:
    run = factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    assert run["summary"]["assertion"] == "pass"
    health = factory.negative("pipeline health")
    row = next(r for r in health["kinds"] if r["kind"] == "dq_matrix")
    assert row["last_actor"] == "amina"
    assert row["last_assertion"] == "pass"
    assert row["last_violations"] == 0


def test_pipeline_health_shows_failed_assertion(factory: Cli) -> None:
    factory.po_line(colour="black", size="XL", quantity=400)
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    health = factory.negative("pipeline health")
    row = next(r for r in health["kinds"] if r["kind"] == "dq_matrix")
    assert row["last_assertion"] == "fail"
    assert row["last_violations"] == 1


def test_bundle_import_records_refusal_rate(factory: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "roundtrip.json"
    exported = factory.ok("bundle export", path=str(bundle_path))
    assert exported["rows"] > 0
    data = json.loads(bundle_path.read_text(encoding="utf-8"))
    data["tables"]["audit_log"] = [{"id": 1, "actor": "forged"}]
    from stitchledger.bundle import _stamp

    data["stamp"] = _stamp(data["tables"])
    bundle_path.write_text(json.dumps(data), encoding="utf-8")
    imported = factory.negative("bundle import", path=str(bundle_path))
    assert imported["import_id"] >= 1
    assert imported["refused"] >= 1
    assert imported["refusal_rate_bp"] > 0
    assert imported["partial"] is True


def test_bundle_import_clean_records_zero_rate(factory: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "clean.json"
    factory.ok("bundle export", path=str(bundle_path))
    imported = factory.negative("bundle import", path=str(bundle_path))
    # Re-importing the same rows refuses on id clash; the record still
    # states the rate honestly instead of hiding the partial result.
    assert imported["refusal_rate_bp"] == 10000
    assert imported["applied"] == 0


def test_legacy_pipeline_run_without_lineage_reads_blank(factory: Cli) -> None:
    legacy_row(
        factory,
        "INSERT INTO pipeline_runs (kind, status, started_at, finished_at, summary)"
        " VALUES ('due_work', 'completed', '2026-01-01', '2026-01-01', '{}')",
    )
    health = factory.negative("pipeline health")
    row = next(r for r in health["kinds"] if r["kind"] == "due_work")
    assert row["last_actor"] == ""
    assert row["last_assertion"] == ""


def test_pipeline_health_totals_lineage_across_runs(factory: Cli) -> None:
    factory.ok("pipeline run", kind="dq_matrix", as_of="2026-03-20")
    factory.po_line(colour="black", size="XL", quantity=400)
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-21")
    factory.negative("pipeline run", kind="dq_matrix", as_of="2026-03-22")
    health = factory.negative("pipeline health")
    row = next(r for r in health["kinds"] if r["kind"] == "dq_matrix")
    assert (row["runs"], row["failures"], row["total_violations"]) == (3, 2, 2)
    assert health["dq_assertions"] == len(DQ_KINDS)
    assert health["dq_failing"] == 1
    assert health["dq_never_run"] == len(DQ_KINDS) - 1
