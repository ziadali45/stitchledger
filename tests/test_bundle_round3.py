"""Bundle round-trip for round-3 tables and migration upgrade path."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from tests.conftest import Cli, produce

from stitchledger.migrations import LATEST_VERSION, MIGRATIONS
from stitchledger.store import Session, now_iso

NEW_TABLES = [
    "shipment_bookings",
    "freight_quotes",
    "penalty_accruals",
    "samples",
    "label_batches",
    "barcode_assignments",
    "wash_recipes",
    "wash_batches",
    "incentive_schemes",
    "incentive_payouts",
    "order_amendments",
    "machines",
    "maintenance_jobs",
    "utility_meters",
    "meter_readings",
    "subcontract_orders",
    "operator_certifications",
]


def seed_round3(factory: Cli) -> None:
    factory.create("shipment-booking", code="BK-1")
    factory.create(
        "freight-quote",
        "Q-1",
        carrier="Oceanic",
        method="sea",
        origin="Port A",
        destination="Port B",
        rate_cents_per_cbm="50.00",
        transit_days=26,
        valid_until="2026-06-01",
    )
    factory.ok("penalty accrue", as_of="2026-04-15")
    factory.ok(
        "sample create",
        code="SMP-1",
        style_id="ST-100",
        kind="fit",
        sent_date="2026-01-12",
        due_date="2026-01-22",
    )
    factory.create("label-batch", code="LB-1", kind="piece", prefix="PCE", label_count=100)
    factory.create("barcode-assignment", code="BC-1")
    factory.create("wash-recipe", code="WR-1")
    factory.create("wash-batch", code="WB-1", quantity=100, garment_weight_kg="25")
    factory.create("line-operator", name="Operator One", skill_grade="A", efficiency_bp=9000)
    produce(factory, 500, entry_date="2026-03-20")
    factory.create("incentive-scheme", code="INC-1")
    factory.ok("incentive calculate", key="INC-1", line="L-1", period="2026-03")
    factory.create("order-amendment", code="AMD-1", kind="ship_date", new_ship_date="2026-04-15")
    factory.create("machine", code="M-1")
    factory.create("maintenance-job", code="JOB-1", kind="preventive", scheduled_date="2026-03-15")
    factory.create("utility-meter", code="ELEC-1")
    factory.create("meter-reading", code="RD-1", value="10000")
    factory.create(
        "subcontract-order",
        "SUB-1",
        vendor="PrintCo",
        process="printing",
        quantity=100,
        rate_cents_per_piece="0.80",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    factory.create("operator-certification", code="CERT-1")


def test_bundle_round_trip_round3_tables(factory: Cli, tmp_path: Path) -> None:
    seed_round3(factory)
    path = tmp_path / "bundle.json"
    bundle_round_result = factory.ok("bundle export", path=str(path))
    for table in NEW_TABLES:
        assert bundle_round_result["tables"][table] >= 1, table
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh Factory")
    bundle_round_payload = fresh.negative(
        "bundle import", path=str(path), actor="root-admin"
    )  # privileged seeded actor refused, rest applied
    assert bundle_round_payload["refused"] == 1
    booking = fresh.ok("shipment-booking show", key="BK-1", actor="root-admin")
    assert booking["carrier"] == "Oceanic"
    amendment = fresh.ok("order-amendment show", key="AMD-1", actor="root-admin")
    assert amendment["new_ship_date"] == "2026-04-15"
    cert = fresh.ok("operator-certification show", key="CERT-1", actor="root-admin")
    assert cert["level"] == "advanced"
    reading = fresh.ok("meter-reading show", key="RD-1", actor="root-admin")
    assert reading["value"] == "10000"
    subcontract = fresh.ok("subcontract-order show", key="SUB-1", actor="root-admin")
    assert subcontract["vendor"] == "PrintCo"


def test_migration_upgrade_from_v2_preserves_data(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    for version, statements in MIGRATIONS[:2]:
        for statement in statements:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_meta(version) VALUES (?)", (version,))
    conn.execute(
        "INSERT INTO buyers(code, name, created_at) VALUES (?, ?, ?)",
        ("B-OLD", "Legacy Buyer", now_iso()),
    )
    conn.commit()
    conn.close()
    with Session.connect(path) as session:
        assert session.schema_version() == 2
        assert session.migrate() == LATEST_VERSION
        assert session.migrate() == LATEST_VERSION
        buyer = session.fetchone("SELECT code, name FROM buyers WHERE code = ?", ("B-OLD",))
        assert buyer is not None
        assert buyer["name"] == "Legacy Buyer"
        counts = session.table_counts()
        for table in NEW_TABLES:
            assert counts[table] == 0
