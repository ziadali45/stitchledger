"""Order-depth data-quality assertions: seeded pass, legacy rows fail."""

from __future__ import annotations

import pytest

from tests.conftest import Cli, assert_dq_row


def _seed_order_depth(factory: Cli) -> None:
    factory.style("ST-200", name="Wrap dress", category="dress", smv_minutes="20")
    factory.grade_rule(measurement="chest", base_value="96", grade_step="4", tolerance="1")
    factory.grade_rule(
        measurement="chest", size="L", base_value="100", grade_step="4", tolerance="1"
    )
    factory.order_amendment(new_quantity=1200)


FAILING_ROWS = [
    (
        "dq_buyer_closed_open_orders",
        "closed_buyers_with_open_orders",
        "UPDATE buyers SET status = 'closed' WHERE code = 'B-01'",
    ),
    (
        "dq_style_discontinued_open",
        "discontinued_styles_with_open_orders",
        "UPDATE styles SET status = 'discontinued' WHERE code = 'ST-100'",
    ),
    (
        "dq_style_production_no_bom",
        "production_styles_without_bom",
        "UPDATE styles SET status = 'production' WHERE code = 'ST-200'",
    ),
    (
        "dq_style_production_no_ops",
        "production_styles_without_operations",
        "UPDATE styles SET status = 'production' WHERE code = 'ST-200'",
    ),
    (
        "dq_style_approved_no_grade",
        "approved_styles_without_grade_rules",
        "UPDATE styles SET status = 'approved' WHERE code = 'ST-200'",
    ),
    (
        "dq_bom_duplicate_item",
        "duplicate_bom_item_lines",
        "UPDATE bom_lines SET item_kind = 'fabric', item_code = 'FAB-1' WHERE item_code = 'LBL-1'",
    ),
    (
        "dq_operation_seq_gap",
        "operation_bulletins_with_sequence_gaps",
        "UPDATE operations SET seq = 5 WHERE seq = 2",
    ),
    (
        "dq_buyer_contact_missing",
        "open_order_buyers_without_contact",
        "UPDATE buyers SET contact_email = '' WHERE code = 'B-01'",
    ),
    (
        "dq_style_target_missing",
        "approved_styles_without_target_cost",
        "UPDATE styles SET status = 'approved' WHERE code = 'ST-200'",
    ),
    (
        "dq_amendment_terminal_order",
        "open_amendments_on_terminal_orders",
        "UPDATE purchase_orders SET status = 'cancelled' WHERE code = 'PO-1'",
    ),
]


@pytest.mark.parametrize(("kind", "key", "corruption"), FAILING_ROWS)
def test_order_depth_dq_assertions(factory: Cli, kind: str, key: str, corruption: str) -> None:
    _seed_order_depth(factory)
    assert_dq_row(factory, kind, key, corruption)
