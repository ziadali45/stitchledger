"""Tech-pack completeness outcomes."""

from __future__ import annotations

from tests.conftest import Cli
from tests.test_grading import seed_rules


def test_tech_pack_incomplete_without_grade_rules(factory: Cli) -> None:
    result = factory.refused("style tech-pack-check", key="ST-100")
    assert result["verdict"] == "incomplete"
    assert result["missing"] == ["no_grade_rules"]
    assert result["bom_lines"] == 2
    assert result["bom_kinds"] == ["fabric", "trim"]
    # Fabric 1.20 m + 3% wastage at 200c, label 1 at 10c.
    assert result["material_cost_cents"] == "257.20"
    assert result["target_cost_cents"] == 450
    assert result["material_share_of_target_pct"] == "57.11"
    assert result["operations"] == 2
    assert result["bulletin_smv"] == "12.5000"
    assert result["header_smv"] == "12.5000"
    assert result["smv_difference"] == "0.0000"


def test_tech_pack_ready_with_grading(factory: Cli) -> None:
    seed_rules(factory)
    result = factory.ok("style tech-pack-check", key="ST-100")
    assert result["verdict"] == "ready"
    assert result["missing"] == []
    assert result["grade_rules"] == 6
    assert result["grade_measurements"] == 2
    assert result["grade_sizes"] == 3


def test_tech_pack_bare_style_names_every_gap(factory: Cli) -> None:
    factory.ok("style create", code="ST-200", name="Bare dress", category="dress", smv_minutes="20")
    result = factory.refused("style tech-pack-check", key="ST-200")
    assert result["missing"] == [
        "no_fabric_bom",
        "no_trim_bom",
        "no_operations",
        "no_grade_rules",
        "target_cost_missing",
    ]
    assert result["material_cost_cents"] == "0.00"
    assert result["material_share_of_target_pct"] == "0.00"


def test_tech_pack_smv_mismatch_and_material_over_target(factory: Cli) -> None:
    seed_rules(factory)
    factory.ok("style update", key="ST-100", smv_minutes="13", target_cost_cents="2.00")
    result = factory.refused("style tech-pack-check", key="ST-100")
    assert result["missing"] == ["smv_mismatch", "material_over_target"]
    assert result["smv_difference"] == "-0.5000"
    assert result["target_cost_cents"] == 200
