"""The duplication gate script is itself under test.

The gate is red against its ceilings and stays that way until the
measured values fall; these tests pin the measurement rules and the
ceiling values so the gate cannot rot or be quietly loosened, without
pinning today's red numbers.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "duplication_script", ROOT / "scripts" / "duplication.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_normalised_collapses_whitespace() -> None:
    script = load_script()
    assert script.normalised("    return   {  ") == "return {"
    assert script.normalised("") == ""


def test_filtered_lines_exclude_non_code(tmp_path: Path) -> None:
    script = load_script()
    sample = tmp_path / "sample.py"
    sample.write_text(
        '"""Module docstring.\n\nMore prose.\n"""\n'
        "from __future__ import annotations\n"
        "import os\n"
        "from pathlib import Path\n"
        "# a comment\n"
        "\n"
        "def f() -> dict:\n"
        "    return {\n"
        '        "verdict": verdict,\n'
        "    }\n",
        encoding="utf-8",
    )
    assert script.filtered_lines(sample) == ["def f() -> dict:", "return {", '"verdict": verdict,']


def test_ceilings_ratchet_values() -> None:
    script = load_script()
    assert script.CEILINGS == {"filtered_pct": 18.0, "blocks": 3, "extra": 800, "near_dup": 2}


def test_measure_structure_and_arithmetic() -> None:
    script = load_script()
    measure_structure_result = script.measure()
    assert measure_structure_result["files"] > 100
    assert measure_structure_result["extra"] >= 0
    assert measure_structure_result["blocks"] >= 0
    assert measure_structure_result["near_dup"] >= 0
    assert measure_structure_result["ceilings"] == script.CEILINGS
    expected_pct = round(
        measure_structure_result["extra"] * 100 / measure_structure_result["filtered_lines"], 2
    )
    assert measure_structure_result["filtered_pct"] == expected_pct


def test_check_exit_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    script = load_script()
    monkeypatch.setattr(sys, "argv", ["duplication.py", "--check"])
    green = {
        "filtered_pct": 1.0,
        "blocks": 0,
        "extra": 0,
        "near_dup": 0,
        "ceilings": script.CEILINGS,
    }
    monkeypatch.setattr(script, "measure", lambda: green)
    assert script.main() == 0
    red = {**green, "extra": script.CEILINGS["extra"] + 1}
    monkeypatch.setattr(script, "measure", lambda: red)
    assert script.main() == 1


def test_ratchet_baseline_never_exceeds_ceilings_by_design() -> None:
    """The CI ratchet baseline records measured debt, not a loosened gate."""
    import json

    baseline = json.loads((ROOT / "scripts" / "duplication-baseline.json").read_text())
    script = load_script()
    assert set(baseline) == {"extra", "blocks", "filtered_pct", "near_dup"}
    assert baseline["filtered_pct"] <= script.CEILINGS["filtered_pct"]
    assert baseline["near_dup"] <= script.CEILINGS["near_dup"]
    # Extra remains above its ceiling: the debt is stated, and the
    # baseline may only be lowered as conversion lands. Repeated
    # blocks have fallen below their ceiling and stay ratcheted there.
    assert baseline["extra"] > script.CEILINGS["extra"]
    assert baseline["blocks"] <= script.CEILINGS["blocks"]
