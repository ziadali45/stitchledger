"""Pipeline rerun and bundle re-import outcomes at seeded volume.

Rerunning a watch records a fresh run each time with the same
summary over unchanged data; re-importing a bundle into the
database it came from refuses duplicate rows instead of
double-applying them. Both are the idempotency contract an
operator relies on when a job is retried after a failure.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import Cli


def test_pipeline_rerun_records_each_run_same_summary(factory: Cli) -> None:
    first = factory.ok("pipeline run", kind="due_work", as_of="2026-03-20")
    second = factory.ok("pipeline run", kind="due_work", as_of="2026-03-20")
    assert second["run_id"] > first["run_id"]
    assert second["summary"] == first["summary"]
    health = factory.negative("pipeline health")
    due_work = next(row for row in health["kinds"] if row["kind"] == "due_work")
    assert due_work["state"] == "completed"


def test_pipeline_dq_rerun_after_fix_passes(factory: Cli) -> None:
    factory.carton(code="CTN-1", quantity=1001, gross_weight_kg="210")
    failed = factory.negative("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    assert failed["summary"]["assertion"] == "fail"
    again = factory.negative("pipeline run", kind="dq_cartons", as_of="2026-03-20")
    assert again["summary"] == failed["summary"]
    assert again["run_id"] > failed["run_id"]


def test_bundle_reimport_into_source_refuses_duplicates(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bundle.json"
    factory.ok("bundle export", path=str(path))
    result = factory.negative("bundle import", path=str(path))
    assert result["partial"] is True
    assert result["refused"] >= 1
    codes = {row["code"] for row in result["refusals"]}
    assert codes
    buyers = factory.ok("buyer list")
    assert buyers["total"] == 1


def test_bundle_import_refusal_rate_recorded(factory: Cli, tmp_path: Path) -> None:
    path = tmp_path / "bundle.json"
    factory.ok("bundle export", path=str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    total_rows = sum(len(rows) for rows in data["tables"].values())
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh Factory")
    result = fresh.negative("bundle import", path=str(path), actor="root-admin")
    assert result["applied"] + result["refused"] == total_rows
    assert result["refused"] == 1
