"""Trim allocation depth: shortage named, substitution, simulation."""

from __future__ import annotations

from tests.conftest import Cli, second_order, trim_stock


def _stock(factory: Cli, code: str, item_code: str, quantity: int, unit: str = "piece") -> None:
    factory.create(
        "trim-stock",
        code,
        item_code=item_code,
        description=item_code,
        quantity=quantity,
        unit=unit,
        unit_cost_cents="0.10",
    )


def test_shortage_named_per_item_with_fairness_note(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert result["priority_rule"] == "earliest ship_date first; ties by purchase_order code"
    assert result["shortage_by_item"] == [
        {
            "item_code": "LBL-1",
            "item_kind": "trim",
            "unit": "piece",
            "stock": 600,
            "total_required": 1500,
            "total_allocated": 600,
            "total_shortfall": 900,
            "short_orders": [
                {"purchase_order": "PO-1", "ship_date": "2026-04-01", "shortfall": 400},
                {"purchase_order": "PO-2", "ship_date": "2026-04-15", "shortfall": 500},
            ],
        }
    ]
    fairness = result["fairness"]
    assert fairness["covered_orders"] == []
    assert [
        (row["purchase_order"], row["shortfall"], row["state"]) for row in fairness["short_orders"]
    ] == [("PO-1", 400, "partial"), ("PO-2", 500, "uncovered")]
    # The earliest ship date is served first, so PO-1 holds all 600
    # and the later order is the one left uncovered.
    assert "PO-1 (ships 2026-04-01) is short 400 piece" in fairness["note"]
    assert "PO-2 (ships 2026-04-15) is short 500 piece" in fairness["note"]
    assert result["simulation"]["simulated"] is False
    assert result["simulation"]["unblocked_orders"] == []


def test_order_position_states_shortage_per_item(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    result = factory.refused("purchase-order trim-position", key="PO-2")
    assert result["blocked_by"] == ["LBL-1"]
    assert result["shortage_by_item"] == [
        {
            "item_code": "LBL-1",
            "item_kind": "trim",
            "unit": "piece",
            "required": 500,
            "allocated": 0,
            "shortfall": 500,
            "orders_ahead": 1,
            "state": "uncovered",
        }
    ]


def test_substitutions_ranked_by_surplus_net_of_own_demand(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    # Candidates on a style with no open orders: surplus is their stock.
    factory.style("ST-200", name="Spare tee", category="knit_top", smv_minutes="10")
    for item_code in ("LBL-2", "LBL-3"):
        factory.create(
            "bom-line",
            style_id="ST-200",
            item_kind="trim",
            item_code=item_code,
            consumption="1",
            unit="piece",
            unit_cost_cents="0.10",
        )
    _stock(factory, "TRM-2", "LBL-2", 1200)
    _stock(factory, "TRM-3", "LBL-3", 300)
    # Same kind and unit, but its own open demand (1500) leaves only
    # 100 surplus despite the largest holding, so it ranks last.
    factory.create(
        "bom-line",
        item_kind="trim",
        item_code="LBL-4",
        consumption="1",
        unit="piece",
        unit_cost_cents="0.10",
    )
    _stock(factory, "TRM-4", "LBL-4", 1600)
    # Decoys: wrong kind and wrong unit never substitute, however deep.
    factory.create(
        "bom-line",
        style_id="ST-200",
        item_kind="accessory",
        item_code="ACC-1",
        consumption="1",
        unit="piece",
        unit_cost_cents="0.10",
    )
    _stock(factory, "TRM-5", "ACC-1", 5000)
    factory.create(
        "bom-line",
        style_id="ST-200",
        item_kind="trim",
        item_code="THR-1",
        consumption="1",
        unit="cone",
        unit_cost_cents="0.10",
    )
    _stock(factory, "TRM-6", "THR-1", 5000, unit="cone")

    result = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert [(row["rank"], row["item_code"], row["surplus"]) for row in result["substitutions"]] == [
        (1, "LBL-2", 1200),
        (2, "LBL-3", 300),
        (3, "LBL-4", 100),
    ]
    best = result["substitutions"][0]
    assert best["item_kind"] == "trim"
    assert best["unit"] == "piece"
    assert best["open_required"] == 0
    assert best["usable_against_shortfall"] == 900
    assert best["covers_shortfall"] is True
    assert best["shortfall_after_if_used"] == 0
    last = result["substitutions"][2]
    assert last["open_required"] == 1500
    assert last["covers_shortfall"] is False
    assert last["shortfall_after_if_used"] == 800


def test_incoming_simulation_unblocks_without_writing(factory: Cli) -> None:
    trim_stock(factory, 600)
    second_order(factory)
    partial = factory.refused("fabric trim-queue", item_code="LBL-1", incoming=400)
    simulation = partial["simulation"]
    assert simulation["simulated"] is True
    assert simulation["incoming"] == 400
    assert simulation["unit"] == "piece"
    assert simulation["stock_after_incoming"] == 1000
    # The arrival serves the queue in priority order: PO-1 completes,
    # PO-2 is still short its whole 500.
    assert simulation["unblocked_orders"] == ["PO-1"]
    assert simulation["unblocked"][0]["shortfall_before"] == 400
    assert simulation["unblocked"][0]["allocated_after"] == 1000
    assert [
        (row["purchase_order"], row["shortfall_after"]) for row in simulation["still_short"]
    ] == [("PO-2", 500)]
    assert simulation["simulated_verdict"] == "shortage"
    # The headline answer still describes the real floor.
    assert partial["stock"] == 600
    assert partial["total_shortfall"] == 900

    full = factory.refused("fabric trim-queue", item_code="LBL-1", incoming=900)
    assert full["simulation"]["unblocked_orders"] == ["PO-1", "PO-2"]
    assert full["simulation"]["still_short"] == []
    assert full["simulation"]["total_shortfall_after"] == 0
    assert full["simulation"]["simulated_verdict"] == "covered"

    # Nothing was written: the plain queue is unchanged afterwards.
    after = factory.refused("fabric trim-queue", item_code="LBL-1")
    assert after["stock"] == 600
    assert after["total_shortfall"] == 900
    assert after["simulation"]["simulated"] is False


def test_incoming_negative_is_typed_refusal(factory: Cli) -> None:
    trim_stock(factory, 600)
    factory.refused(
        "fabric trim-queue", item_code="LBL-1", incoming=-1, expect=2, error="out_of_range"
    )


def test_incoming_across_units_is_typed_refusal(factory: Cli) -> None:
    # The same item demanded in pieces by one style and cones by
    # another: one incoming quantity names no unit, so it refuses
    # rather than guessing which pool the arrival joins.
    factory.style("ST-200", name="Spare tee", category="knit_top", smv_minutes="10")
    factory.create(
        "bom-line",
        style_id="ST-200",
        item_kind="trim",
        item_code="LBL-1",
        consumption="1",
        unit="cone",
        unit_cost_cents="0.10",
    )
    factory.purchase_order("PO-9", style_id="ST-200", quantity=10)
    factory.refused(
        "fabric trim-queue",
        item_code="LBL-1",
        incoming=10,
        expect=2,
        error="ambiguous_incoming_unit",
    )


def test_covered_queue_offers_no_substitution(factory: Cli) -> None:
    trim_stock(factory, 1500)
    second_order(factory)
    result = factory.ok("fabric trim-queue", item_code="LBL-1")
    assert result["substitutions"] == []
    assert result["fairness"]["short_orders"] == []
    assert result["fairness"]["covered_orders"] == ["PO-1", "PO-2"]
    assert result["shortage_by_item"][0]["total_shortfall"] == 0
