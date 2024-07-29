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
    factory.ok(
        "shipment-booking create",
        code="BK-1",
        po_id="PO-1",
        carrier="Oceanic",
        method="sea",
        etd="2026-03-30",
        eta="2026-04-25",
        cutoff_date="2026-03-28",
        container_type="40hq",
    )
    factory.ok(
        "freight-quote create",
        code="Q-1",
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
    factory.ok(
        "label-batch create",
        code="LB-1",
        po_id="PO-1",
        kind="piece",
        prefix="PCE",
        start_serial=1,
        label_count=100,
    )
    factory.ok(
        "barcode-assignment create",
        code="BC-1",
        style_id="ST-100",
        colour="navy",
        size="M",
        upc_input="03600029145",
    )
    factory.ok(
        "wash-recipe create",
        code="WR-1",
        name="Enzyme wash",
        process="enzyme",
        liquor_ratio="8",
        temp_c=60,
        cycle_minutes=45,
        chemical_name="cellulase",
        dose_g_per_litre="2.5",
    )
    factory.ok(
        "wash-batch create",
        code="WB-1",
        po_id="PO-1",
        recipe_id="WR-1",
        quantity=100,
        garment_weight_kg="25",
    )
    factory.ok(
        "line-operator create",
        line_id="L-1",
        operator_code="OP-1",
        name="Operator One",
        skill_grade="A",
        efficiency_bp=9000,
    )
    produce(factory, 500, entry_date="2026-03-20")
    factory.ok(
        "incentive-scheme create",
        code="INC-1",
        name="Line bonus",
        rate_cents_per_piece="0.05",
        dhu_limit="2.0",
    )
    factory.ok("incentive calculate", key="INC-1", line="L-1", period="2026-03")
    factory.ok(
        "order-amendment create",
        code="AMD-1",
        po_id="PO-1",
        kind="ship_date",
        new_ship_date="2026-04-15",
    )
    factory.ok(
        "machine create",
        code="M-1",
        name="Sewing machine 1",
        kind="sewing",
        line_id="L-1",
        installed_date="2026-01-01",
    )
    factory.ok(
        "maintenance-job create",
        code="JOB-1",
        machine_id="M-1",
        kind="preventive",
        scheduled_date="2026-03-15",
    )
    factory.ok(
        "utility-meter create",
        code="ELEC-1",
        name="Main electricity",
        kind="electricity",
        unit="kWh",
        rate_cents_per_unit="0.12",
    )
    factory.ok(
        "meter-reading create",
        code="RD-1",
        meter_id="ELEC-1",
        reading_date="2026-02-28",
        value="10000",
    )
    factory.ok(
        "subcontract-order create",
        code="SUB-1",
        po_id="PO-1",
        vendor="PrintCo",
        process="printing",
        quantity=100,
        rate_cents_per_piece="0.80",
        sent_date="2026-03-01",
        due_date="2026-03-15",
    )
    factory.ok(
        "operator-certification create",
        code="CERT-1",
        operator_code="OP-1",
        skill="sewing",
        level="advanced",
        issued_date="2026-01-01",
        expiry_date="2027-01-01",
    )


def test_bundle_round_trip_round3_tables(factory: Cli, tmp_path: Path) -> None:
    seed_round3(factory)
    path = tmp_path / "bundle.json"
    result = factory.ok("bundle export", path=str(path))
    for table in NEW_TABLES:
        assert result["tables"][table] >= 1, table
    fresh = Cli(tmp_path / "fresh.db")
    fresh.ok("init", actor_name="root-admin", name="Root", factory_name="Fresh Factory")
    code, payload, _ = fresh.run("bundle import", path=str(path), actor="root-admin")
    assert code == 1  # privileged seeded actor refused, rest applied
    assert payload["refused"] == 1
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
