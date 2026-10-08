# Runbook

## Daily operation

```bash
stitchledger --db factory.db health
stitchledger --db factory.db pipeline run --actor amina --kind due_work
stitchledger --db factory.db report run --actor amina --name shipments-due
stitchledger --db factory.db purchase-order late-risk --actor amina
```

`pipeline health` exits 1 while any pipeline kind has never run; schedule
`pipeline run` for `due_work`, `certificate_watch`, `fabric_position`,
`capa_watch`, `lc_watch`, `fabric_test_watch` and `finishing_watch`
from cron or the factory task scheduler. The 124 `dq_` data-quality
assertions answer exit 1 with the violation count when recorded data
breaks an invariant (overpacked orders, inspections whose reject number
does not exceed the accept number, waived penalties without a reason and
similar); schedule them with the watches. Runs are recorded with actor,
assertion outcome and violations, and `pipeline health` totals runs,
failures and violations per kind.

Before a shipment leaves, run its documents check and the order's
readiness; both name blockers instead of answering a bare no:

```bash
stitchledger --db factory.db shipment documents --actor amina --key SHP-1
stitchledger --db factory.db purchase-order readiness --actor amina --key PO-1
stitchledger --db factory.db fabric inventory-value --actor amina
stitchledger --db factory.db fabric supplier-board --actor amina
```

Weekly boards worth a standing slot: `schedule board` for cutoff risk,
`penalty exposure` for late-order accrual, `sample ageing` for buyer
approvals waiting, `machine board` for preventive maintenance due,
`certification board` for expiring operator certificates,
`subcontract board` for vendor pieces outstanding, `energy board
--period YYYY-MM` for utility cost per produced piece, and `fabric
ageing` for stock value sitting over 180 days. Each exits 1 while it
has something to report, so cron can alert on the exit code alone.

## Backup and restore

```bash
stitchledger --db factory.db backup create --actor amina --path backups/factory-2026-01-01.db
stitchledger --db factory.db backup restore --actor amina --path backups/factory-2026-01-01.db
```

Backups use the SQLite backup API, land atomically with `0600`
permissions, and restore verifies integrity, schema shape, foreign
keys and that the restoring actor is an active admin in the backup
before replacing the live file; the replaced database is kept beside
it as `<database>.pre-restore`. Keep backups off the factory machine; test a
restore into a scratch database monthly:

```bash
stitchledger --db /tmp/scratch.db init --actor-name amina
stitchledger --db /tmp/scratch.db backup restore --actor amina --path backups/factory-2026-01-01.db
stitchledger --db /tmp/scratch.db health
```

## Bundle exchange

```bash
stitchledger --db factory.db bundle export --actor amina --path exchange/bundle.json
stitchledger --db other.db bundle check --actor amina --path exchange/bundle.json
stitchledger --db other.db bundle import --actor amina --path exchange/bundle.json
```

Import exits 1 on partial application and lists every refused row with a
stable code. Privileged-actor rows and audit history are always refused;
move a whole factory with backup/restore instead.

## Upgrades

Migrations are append-only and applied by `init` on an existing database
(or any command after upgrading the package, once `init` has run).
Back up first, upgrade with `pip install -e ".[dev]"`, run `init`, then
`health` and confirm `schema_version` equals `latest_schema`.

## Incidents

- **Database locked**: a writer holds `BEGIN IMMEDIATE`; find the process,
  let it finish, retry. Do not delete `-wal` files by hand.
- **`aql_reject` blocking shipment**: run
  `purchase-order release-check`; a later accepted final audit releases
  the lot. Never edit inspection rows directly.
- **`insufficient_fabric`**: check `fabric-roll position`; release stale
  held reservations with `reservation release`.
- **Idempotency pending**: a previous attempt crashed after reserving the
  key. Reconcile the underlying record, then retry with a new key.
- **Corrupt database**: restore the latest verified backup; audit rows in
  the backup show the last attributed mutations before the incident.
