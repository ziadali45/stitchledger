"""Carton and shipment integrity at the packing-list gate.

Cartons are recorded before they ship, so the link command is where a
carton must agree with its order: colour and sizes in the matrix, size
counts summing to the carton quantity, a weight behind a label, and
cumulative packed pieces within the order quantity. The packing list
itself changes only while the shipment is booked.
"""

from __future__ import annotations

import pytest

from tests.conftest import Cli, accept_final


def _shipment(factory: Cli, quantity: int) -> None:
    accept_final(factory)
    factory.shipment(quantity=quantity)


def _link(factory: Cli, codes: str) -> dict:
    return factory.ok("shipment link-cartons", key="SHP-1", carton_codes=codes)


def _refused_link(factory: Cli, codes: str, error: str) -> dict:
    return factory.refused("shipment link-cartons", key="SHP-1", carton_codes=codes, error=error)


def _packed_carton(factory: Cli, quantity: int = 100, **carton_fields: object) -> None:
    """One carton recorded, then a shipment for the same quantity."""
    factory.carton("CTN-1", **carton_fields, quantity=quantity)
    _shipment(factory, quantity)


def _packed_pair(factory: Cli, first: int, second: int, shipment: int) -> None:
    """Two M cartons recorded, then a shipment of the stated quantity."""
    factory.carton("CTN-1", size_mix="M", quantity=first)
    factory.carton("CTN-2", size_mix="M", quantity=second)
    _shipment(factory, shipment)


@pytest.fixture()
def linked_carton(factory: Cli) -> Cli:
    """A 100-piece M carton already linked to its shipment."""
    _packed_carton(factory, size_mix="M")
    _link(factory, "CTN-1")
    return factory


@pytest.fixture()
def explicit_carton(factory: Cli) -> Cli:
    """A carton with explicit S/M/L counts and a weight, shipment ready."""
    _packed_carton(factory, size_mix="S=25,M=50,L=25", gross_weight_kg="5")
    return factory


def test_explicit_size_counts_link(explicit_carton: Cli) -> None:
    linked = _link(explicit_carton, "CTN-1")
    assert linked["verdict"] == "complete"
    assert linked["linked_pieces"] == 100
    assert explicit_carton.ok("carton show", key="CTN-1")["status"] == "shipped"


def test_ratio_size_mix_links(factory: Cli) -> None:
    # The ratio form states proportions; ten pieces at 1:2:1 still
    # account for the whole carton.
    _packed_carton(factory, quantity=10)
    assert _link(factory, "CTN-1")["linked_pieces"] == 10


def test_cumulative_packed_cannot_exceed_order(factory: Cli) -> None:
    _packed_pair(factory, 600, 500, 600)
    refused = _refused_link(factory, "CTN-1", "packed_exceeds_po")
    assert refused["details"] == {"po": "PO-1", "packed": 1100, "ordered": 1000}
    assert factory.ok("carton show", key="CTN-1")["status"] == "packed"
    # Correcting the overpacked carton reopens the gate.
    factory.ok("carton update", key="CTN-2", quantity=400)
    assert _link(factory, "CTN-1")["linked_pieces"] == 600


def test_carton_colour_must_be_in_matrix(factory: Cli) -> None:
    _packed_carton(factory, colour="red", size_mix="M")
    refused = _refused_link(factory, "CTN-1", "carton_colour_not_in_matrix")
    assert refused["details"] == {"carton": "CTN-1", "colour": "red"}
    assert factory.negative("shipment cartons", key="SHP-1")["linked_pieces"] == 0


def test_carton_size_must_be_in_colour_matrix(factory: Cli) -> None:
    _packed_carton(factory, size_mix="XXL=100")
    refused = _refused_link(factory, "CTN-1", "carton_size_not_in_matrix")
    assert refused["details"] == {"carton": "CTN-1", "colour": "navy", "size": "XXL"}


def test_size_mix_counts_must_sum_to_quantity(factory: Cli) -> None:
    _packed_carton(factory, size_mix="S=10,M=20")
    refused = _refused_link(factory, "CTN-1", "carton_size_mix_sum")
    assert refused["details"]["expected"] == 100
    assert refused["details"]["actual"] == 30


def test_size_mix_without_distribution_refuses(factory: Cli) -> None:
    factory.carton("CTN-1", size_mix="S:M:L", quantity=100)
    factory.carton("CTN-2", size_mix="M=0,S=100", quantity=100)
    _shipment(factory, 100)
    _refused_link(factory, "CTN-1", "bad_size_mix")
    _refused_link(factory, "CTN-2", "bad_size_mix")


def test_labelled_carton_requires_weight(factory: Cli) -> None:
    factory.carton("CTN-1", size_mix="M", quantity=100)
    factory.ok("carton transition", key="CTN-1", to="labelled")
    _shipment(factory, 100)
    _refused_link(factory, "CTN-1", "carton_weight_required")
    factory.ok("carton update", key="CTN-1", gross_weight_kg="5.5")
    assert _link(factory, "CTN-1")["linked_pieces"] == 100


def test_link_refused_once_loaded_or_in_transit(factory: Cli) -> None:
    _packed_pair(factory, 600, 100, 700)
    _link(factory, "CTN-1")
    for status in ("loaded", "in_transit"):
        factory.ok("shipment transition", key="SHP-1", to=status)
        _refused_link(factory, "CTN-2", "bad_transition")
    assert factory.ok("carton show", key="CTN-2")["status"] == "packed"


def test_unlink_before_loading_with_reason_and_audit(factory: Cli) -> None:
    _packed_pair(factory, 600, 400, 1000)
    _link(factory, "CTN-1,CTN-2")
    unlinked = factory.ok(
        "shipment link-cartons",
        key="SHP-1",
        carton_codes="CTN-2",
        unlink=True,
        reason="wrong carton picked",
    )
    assert unlinked["linked_pieces"] == 600
    assert unlinked["unlinked"] == ["CTN-2"]
    assert unlinked["reason"] == "wrong carton picked"
    assert factory.ok("carton show", key="CTN-2")["status"] == "packed"
    audit = factory.ok("audit list", action="shipment-carton.unlink")
    assert audit["returned"] == 1
    assert audit["rows"][0]["actor"] == "amina"
    assert "wrong carton picked" in audit["rows"][0]["detail"]
    assert "CTN-2" in audit["rows"][0]["detail"]
    # The carton can join the packing list again after correction.
    assert _link(factory, "CTN-2")["verdict"] == "complete"


def test_unlink_refusals(factory: Cli) -> None:
    _packed_pair(factory, 600, 400, 1000)
    _link(factory, "CTN-1")
    for fields, expect, error in (
        ({"carton_codes": "CTN-1", "unlink": True}, 2, "blank_field"),
        ({"carton_codes": "CTN-2", "reason": "not linking"}, 2, "reason_without_unlink"),
        (
            {"carton_codes": "CTN-2", "unlink": True, "reason": "not on list"},
            1,
            "carton_not_linked",
        ),
    ):
        factory.refused("shipment link-cartons", key="SHP-1", expect=expect, error=error, **fields)
    factory.ok("shipment transition", key="SHP-1", to="loaded")
    factory.refused(
        "shipment link-cartons",
        key="SHP-1",
        carton_codes="CTN-1",
        unlink=True,
        reason="too late",
        error="bad_transition",
    )
    assert factory.ok("carton show", key="CTN-1")["status"] == "shipped"


def test_unlink_requires_actor(linked_carton: Cli) -> None:
    factory = linked_carton
    code, _payload, stderr = factory.text(
        "shipment link-cartons",
        key="SHP-1",
        carton_codes="CTN-1",
        unlink=True,
        reason="picked in error",
        actor=None,
    )
    assert code == 2
    assert "--actor" in stderr
    factory.refused(
        "shipment link-cartons",
        key="SHP-1",
        carton_codes="CTN-1",
        unlink=True,
        reason="picked in error",
        actor="nobody",
        error="actor_unknown",
    )
    assert factory.ok("carton show", key="CTN-1")["status"] == "shipped"


def test_shipped_carton_quantity_is_immutable(linked_carton: Cli) -> None:
    factory = linked_carton
    refused = factory.refused("carton update", key="CTN-1", quantity=50, error="update_guard")
    assert refused["details"]["field"] == "quantity"
    assert factory.ok("carton show", key="CTN-1")["quantity"] == 100


def test_link_text_output(factory: Cli) -> None:
    _packed_carton(factory, size_mix="M")
    code, text, _stderr = factory.text("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    assert code == 0
    assert "CTN-1" in text
    assert "100" in text


def test_shipped_carton_facts_immutable(explicit_carton: Cli) -> None:
    factory = explicit_carton
    factory.ok("shipment link-cartons", key="SHP-1", carton_codes="CTN-1")
    for fields in ({"colour": "black"}, {"size_mix": "M"}, {"gross_weight_kg": "9.9"}):
        refused = factory.refused("carton update", key="CTN-1", error="update_guard", **fields)
        assert refused["details"]["field"] in fields
