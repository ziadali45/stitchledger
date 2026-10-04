"""Costing sensitivity: hand-computed tornado/break-even oracle, CLI base.

Seeded style ST-100: fabric 247.20c, label 10c, SMV 12.5 at 8c/min,
overhead 10% -> (257.20 + 100) x 1.1 = 392.92c, ceiling price 450c.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from stitchledger.domain_costing_sensitivity import cost_sensitivity, style_cost
from stitchledger.errors import StitchError
from stitchledger.store import Session
from tests.conftest import Cli

SEEDED = {
    "fabric_cents": "247.20",
    "other_material_cents": "10",
    "smv_minutes": "12.5",
    "labour_rate_cents_per_minute": 8,
    "overhead_bp": 1000,
}


def rows(result: dict[str, object]) -> dict[str, dict[str, object]]:
    tornado = result["tornado"]
    assert isinstance(tornado, list)
    return {str(row["driver"]): row for row in tornado}


def drivers(result: dict[str, object]) -> list[str]:
    tornado = result["tornado"]
    assert isinstance(tornado, list)
    return [str(row["driver"]) for row in tornado]


def test_tornado_oracle_ranked_by_swing() -> None:
    result = cost_sensitivity(**SEEDED, price_cents=450, target_margin_bp=1000)
    assert result["base_total_cents"] == "392.92"
    assert result["binding_driver"] == "fx"
    assert result["verdict"] == "resilient"
    tornado = rows(result)
    assert drivers(result) == ["fx", "fabric_price", "smv", "efficiency"]
    # FX moves all material: (257.20 x 1.1 + 100) x 1.1 = 421.212.
    assert tornado["fx"]["plus_total_cents"] == "421.21"
    assert tornado["fx"]["minus_total_cents"] == "364.63"
    assert tornado["fx"]["swing_cents"] == "56.58"
    # Fabric alone: (247.20 x 1.1 + 10 + 100) x 1.1 = 420.112.
    assert tornado["fabric_price"]["plus_total_cents"] == "420.11"
    assert tornado["fabric_price"]["swing_cents"] == "54.38"
    # SMV +/-10% moves labour 100 -> 90/110 before overhead.
    assert tornado["smv"]["minus_total_cents"] == "381.92"
    assert tornado["smv"]["plus_total_cents"] == "403.92"
    # Efficiency is inverse and capped at standard: -10% pays
    # 100/0.9 labour; +10% cannot beat 100%, so plus is the base.
    assert tornado["efficiency"]["minus_total_cents"] == "405.14"
    assert tornado["efficiency"]["plus_total_cents"] == "392.92"
    assert tornado["efficiency"]["capped"] is True
    assert tornado["efficiency"]["margin_at_worst_pct"] == "9.97"


def test_break_even_solving_exact_decimal() -> None:
    result = cost_sensitivity(**SEEDED, price_cents=450, target_margin_bp=1000)
    even = result["break_even"]
    assert isinstance(even, dict)
    assert even["break_even_price_exact_cents"] == "392.9200"
    assert even["break_even_price_cents"] == 393  # whole cents round up
    # 392.92 / 0.9 = 436.5777... for a 10% margin on price.
    assert even["target_margin_price_exact_cents"] == "436.5778"
    assert even["target_margin_price_cents"] == 437
    assert even["headroom_cents"] == "57.08"
    assert even["price_margin_pct"] == "12.68"
    assert even["below_break_even"] is False
    # Budget before overhead is 450/1.1 = 409.0909.  Fabric may reach
    # 409.0909 - 100 - 10 = 299.0909 (+20.9915%); SMV may reach
    # (409.0909 - 257.20)/8 = 18.9864; efficiency may fall to
    # 100/(409.0909 - 257.20) = 65.8367%; FX may reach
    # (409.0909 - 100)/257.20 = 1.2018.
    assert even["max_fabric_price_rise_bp"] == "2099.15"
    assert even["max_smv_minutes"] == "18.9864"
    assert even["max_smv_rise_bp"] == "5189.09"
    assert even["min_efficiency_bp"] == "6583.67"
    assert even["efficiency_feasible"] is True
    assert even["max_fx_rate"] == "1.2018"
    assert even["max_fx_rise_bp"] == "2017.53"
    # Plug the solved fabric ceiling back in: total is the price.
    fabric_max = Decimal("247.20") * (1 + Decimal(str(even["max_fabric_price_rise_bp"])) / 10_000)
    plugged = (fabric_max + 10 + 100) * Decimal("1.1")
    assert abs(plugged - 450) < Decimal("0.01")


def test_efficiency_below_standard_and_tie_break() -> None:
    # Labour 10 SMV x 10c / 0.8 = 125; base 100 + 125 = 225.
    result = cost_sensitivity(
        fabric_cents=100,
        other_material_cents=0,
        smv_minutes=10,
        labour_rate_cents_per_minute=10,
        overhead_bp=0,
        efficiency_bp=8000,
        price_cents=250,
    )
    assert result["base_total_cents"] == "225.00"
    assert result["labour_cents"] == "125.00"
    tornado = rows(result)
    # Efficiency -10% (0.72) pays 138.89 labour: the binding driver.
    assert result["binding_driver"] == "efficiency"
    assert tornado["efficiency"]["minus_total_cents"] == "238.89"
    assert tornado["efficiency"]["plus_total_cents"] == "213.64"
    assert tornado["efficiency"]["capped"] is False
    # Fabric and FX tie when other material is zero; name breaks it.
    order = drivers(result)
    assert order.index("fabric_price") < order.index("fx")
    even = result["break_even"]
    assert isinstance(even, dict)
    assert even["max_smv_minutes"] == "12.0000"
    assert even["min_efficiency_bp"] == "6666.67"
    assert even["max_fx_rate"] == "1.2500"


def test_exposed_and_unpriced_are_stated_not_invented() -> None:
    exposed = cost_sensitivity(**SEEDED, price_cents=400)
    assert exposed["verdict"] == "exposed"  # FX shock alone passes 400
    assert exposed["resilient"] is False
    below = cost_sensitivity(**SEEDED, price_cents=350)
    even = below["break_even"]
    assert isinstance(even, dict)
    assert even["below_break_even"] is True
    assert even["headroom_cents"] == "-42.92"
    unpriced = cost_sensitivity(**SEEDED)
    assert unpriced["verdict"] == "unpriced"
    assert unpriced["resilient"] is None
    even = unpriced["break_even"]
    assert isinstance(even, dict)
    assert even["break_even_price_cents"] == 393
    assert even["max_fx_rate"] is None
    assert rows(unpriced)["fx"]["margin_at_worst_pct"] is None


@pytest.mark.parametrize(
    "over",
    [
        {"fabric_cents": "-1"},
        {"smv_minutes": "0"},
        {"efficiency_bp": 0},
        {"efficiency_bp": 10_001},
        {"fx_rate": "0"},
        {"shock_bp": 10_000},
        {"target_margin_bp": 10_000},
        {"price_cents": 0},
        {"overhead_bp": -1},
    ],
)
def test_refusals_are_typed(over: dict[str, object]) -> None:
    with pytest.raises(StitchError) as caught:
        cost_sensitivity(**{**SEEDED, **over})
    assert caught.value.code == "out_of_range"
    assert caught.value.exit_code == 2


def _session(factory: Cli) -> tuple[Session, int]:
    conn = sqlite3.connect(factory.db_path)
    conn.row_factory = sqlite3.Row
    style_id = conn.execute("SELECT id FROM styles WHERE code = 'ST-100'").fetchone()[0]
    return Session(conn, factory.db_path), int(style_id)


def _counts(session: Session) -> tuple[int, int]:
    return (
        session.scalar_int("SELECT COUNT(*) AS n FROM styles", ()),
        session.scalar_int("SELECT COUNT(*) AS n FROM bom_lines", ()),
    )


def test_style_cost_leaf_base_and_sensitivity_mode(factory: Cli) -> None:
    # Existing leaf, unchanged: the mode deepens it, never replaces it.
    base = factory.ok("style cost", key="ST-100", labour_rate_cents_per_minute=8, overhead_bp=1000)
    assert base["total_cost_cents"] == 393
    assert "tornado" not in base

    session, style_id = _session(factory)
    counts_before = _counts(session)
    result = style_cost(
        session,
        style_id,
        labour_rate_cents_per_minute=8,
        overhead_bp=1000,
        sensitivity=True,
        target_margin_bp=1000,
    )
    assert result["style"] == "ST-100"
    assert result["mode"] == "sensitivity"
    assert result["price_basis"] == "target_cost"  # seeded 450c ceiling
    assert result["rollup_total_cost_cents"] == base["total_cost_cents"]
    assert result["base_total_cents"] == "392.92"
    assert result["binding_driver"] == "fx"
    even = result["break_even"]
    assert isinstance(even, dict)
    assert even["price_cents"] == "450.00"
    assert even["break_even_price_cents"] == 393
    # Sensitivity-only inputs without the mode refuse, and no write lands.
    with pytest.raises(StitchError) as caught:
        style_cost(session, style_id, labour_rate_cents_per_minute=8, price_cents=450)
    assert caught.value.code == "out_of_range"
    counts_after = _counts(session)
    assert counts_after == counts_before
