# Stitchledger

Stitchledger is a command-line operations system for a garment factory. It
tracks a purchase order from buyer confirmation through style development,
fabric inspection and reservation, cutting, sewing-line production, quality
inspection, finishing, packing and shipment, with exact costing at every
step. One SQLite database file holds the whole factory; every mutation is
attributed to an actor and written to an audit trail in the same transaction.

## Who it is for

Production managers, merchandisers, fabric-store keepers, cutting and sewing
supervisors, quality inspectors and costing clerks in a cut-make-trim (CMT)
or full-package (FOB) factory who need one shared, auditable record instead
of spreadsheets that disagree with each other. It is operational planning
and record software; it does not certify product safety or labour compliance,
and local regulatory validation remains the factory's responsibility.

## Scope and non-goals

Stitchledger is a local, single-file command-line ledger, not a server,
scheduler, orchestrator or streaming ingest pipeline. There is no DAG
engine, backfill runner or message consumer by design: factory records
are operational state entered and corrected through commands, not an
event stream to replay. `pipeline run` and `pipeline health` record and
report counts for declared watches (due work, certificate expiry, fabric
position and similar) and 124 data-quality assertions over orders, fabric,
production, finance, quality and compliance records, so an external
scheduler such as cron can run them and alert on the exit code;
scheduling itself stays outside the tool. Assertion runs record actor,
outcome and violations, and `pipeline health` totals runs, failures and
violations per kind across that lineage.
Retry safety comes from idempotency keys on mutations and from bundle
exchange, which validates every row against the declared schema, refuses
privileged-actor and audit-history rows, applies rows under savepoints
and reports partial application with exit code 1 instead of silently
skipping bad data.

## Quick start

Requires Python 3.10 or newer on Linux, macOS or Windows (CI tests
3.10/3.11/3.12 on all three), or Docker. The image builds from the
locked dependencies and stores the database on a named volume; the
first run must initialise that database and bootstrap an admin actor
before `health` can answer (an uninitialised volume exits 2 with
`db_missing`, by design — the tool never auto-creates a factory):

```bash
docker compose build
docker compose run --rm stitchledger init --actor-name amina --name Amina --factory-name "Example Factory"
docker compose run --rm stitchledger health
docker compose run --rm stitchledger buyer create --actor amina --code B-01 --name "Northwind Apparel" --country DE --currency USD
```

```bash
uv sync --locked
uv run stitchledger --db factory.db init --actor-name amina --name Amina --factory-name "Example Factory"
uv run stitchledger --db factory.db buyer create --actor amina \
    --code B-01 --name "Northwind Apparel" --country DE --currency USD
uv run stitchledger --db factory.db style create --actor amina \
    --code ST-100 --name "Crew tee" --category knit_top --smv-minutes 12.5
uv run stitchledger --db factory.db health
```

Add `--json` before the command group for machine-readable output. Exit codes
are a contract: `0` answered, `1` negative or partial answer (for example a
refused reservation or an AQL rejection), `2` unusable input or environment.

## What it tracks

- **Orders and styles** — buyers, purchase orders with colour/size matrices,
  delivery windows and late penalties; tech packs with bills of material,
  per-garment consumption plus wastage, size grading and operation bulletins
  with standard minute values (SMV).
- **Fabric and trims** — rolls and lots with shade batching, width and GSM,
  four-point inspection scoring, shrinkage and colourfastness results,
  reservations against orders, issue to cutting and remnant returns.
  Over-issue is refused, never silently clamped.
- **Cutting** — lay plans with marker efficiency, plies and lay length, cut
  bundles by colour and size with ticket numbers, and cut-to-ship
  reconciliation so shortages surface before packing. Floor-flow
  calculators price marker-ratio overcut, lay-height splits, end loss,
  roll yield, shade bundles, spreader and cutter queues; floor-flow
  reports state cut fabric metres, bundle stage pieces and WIP by order.
- **Sewing lines** — line balancing from SMV, operator skills, hourly
  production, bundle WIP movement, efficiency and defects per hundred units
  (DHU), bottleneck detection and overtime accounting. Operator earning,
  absentee cover, learning curves, needle and thread rhythms, pressing,
  folding, steam, rework, assortment cartons and packing-station load
  are exact calculators, with roster cover, productivity, finishing age,
  carton density and packing-remaining reports over the same records.
- **Quality** — inline and endline inspection, AQL sampling plans with
  accept/reject numbers, a defect taxonomy with Pareto reporting, rework
  loops, final audit and buyer compliance findings with corrective actions.
  Laboratory assurance calculators cover proficiency z-scores, detection
  limits, spike and reference-material recovery, restricted-substance
  screening sums, colour strength, opacity, UPF and thermal resistance,
  content claims and audit-evidence coverage; laboratory and compliance
  insight reports state failed and open fabric tests, retests, reject
  share, overdue CAPA, expiring certificates and declaration gaps.
- **Costing and finance** — exact Decimal cost per garment across fabric,
  trims, labour and overhead; CMT versus FOB comparison, margin, buyer
  invoicing and letter-of-credit payment milestones. Money is integer
  cents and fractional cents are refused. Buyer-linked cents (order
  price, invoice, LC milestone, penalty, debit note, price amendment)
  are denominated in the buyer's currency (USD/EUR/GBP): records carry
  `currency` with `*_amount` companions, and cross-buyer invoice/order
  reports group by currency so EUR and USD never sum together.
  Factory money (costs, rates, payouts, stock value) is USD and keeps
  its `*_usd` companions.
- **Planning** — line capacity from SMV, time-and-action (TNA) critical-path
  calendars, material lead times, shipment scheduling and late-risk flags.
- **Compliance** — chemical-restriction checks, fibre-composition labelling,
  country-of-origin rules and audit-certificate expiry tracking.
- **Suppliers and stock value** — supplier scorecards ranked by roll
  rejection and lab-test record; fabric, trim and remnant inventory
  valued at BOM cost with unpriced metres named, never valued at zero;
  committed fabric value per order as a share of order value.
  Shade-lot continuity risk flags lots too small or too old for
  the next lay; a tech-pack check names missing BOM, bulletin,
  grading or target-cost gaps before cutting starts.
- **Scheduling and penalties** — shipment bookings with cutoff/ETD/ETA
  discipline, a late-risk board over open orders, freight-quote comparison
  against the ship date, weekly late-penalty accrual capped by contract,
  debit notes settled against accrued weeks, and order amendments
  (quantity, price, ship date) proposed, approved and applied with
  produced-piece and invoiced-price floors.
- **Samples and labels** — proto/fit/PP/size-set/shipment sample stages
  with stage-order prerequisites, fit comments blocking approval while
  critical ones are open, an approval gate that can hold cutting, GS1
  barcode registration with check-digit validation, and label serial
  allocation with overlap refusal and gap audit.
- **Washing and incentives** — wash recipes with liquor, chemical and
  heat arithmetic, batch shrinkage verdicts against recipe target,
  operator incentive schemes gated by efficiency and DHU with capped
  payouts, attendance impact priced in lost pieces, skill-matrix
  single-cover risk, training plans and operator certifications with
  expiry boards.
- **Factory services** — machine maintenance jobs with MTBF/MTTR and
  preventive-due boards, utility meters whose consumption and cost are
  derived from successive readings (rollbacks refused), energy cost per
  produced piece, subcontract orders tracked piece by piece with
  payable on accepted quantity, order margin and buyer profitability,
  cost-of-quality, fabric ageing value at risk and trim cover.
- **Shipment paper** — packing-list linking, a documents check naming
  every missing piece (cartons, final audit, invoice, LC claim,
  tracking), buyer concentration over the open order book, cash
  forecasting by week, and audited CSV export of any insight report.
  Cross-entity `search` finds records by code or name; validated
  settings (four-point limit, default AQL, overhead, certificate
  warning window, penalty cap, PP-approval gate) are wired into the
  commands that use them. The declared surface is 509 leaf commands
  over 52 entities, 1,468 calculators and 664 insight reports.

## Health checks and observability

`stitchledger health` reports database reachability, schema version and
aggregate record counts; it never dumps catalogue rows. `stitchledger
metrics` prints Prometheus text format counters. Structured logs go to
stderr via structlog; set `SENTRY_DSN` in the environment to enable opt-in
error tracking through sentry-sdk. The Docker image wires
`HEALTHCHECK CMD stitchledger health` and runs as a non-root user.

## Data safety

The database, backups and bundle exports are created with `0600`
permissions and written atomically. `backup create` / `backup restore` move
the whole factory; `bundle export` / `bundle import` exchange a
schema-versioned JSON contract validated with JSON Schema before any row is
applied. Imports refuse privileged-actor rows and caller-supplied audit
history, report per-row refusals, and exit `1` on partial application.
Mutations accept an idempotency key: a replay returns the original outcome
without double-applying, and a conflicting reuse is refused.

## Troubleshooting

- Missing `--actor` on a mutation is an argument error (exit 2, no
  error code); `actor_required` (exit 1) is the typed refusal when a
  write reaches the store with no actor bound. Every mutation needs
  `--actor <code>`; the actor is attribution for the audit trail, not
  authentication — see `SECURITY.md` for the trust model.
- `insufficient_fabric` (exit 1): the reservation or issue exceeds inspected,
  unreserved metres on that roll or lot; check `report fabric-position`.
- `aql_reject` (exit 1): the inspection lot exceeded its accept number;
  the shipment cannot be released until re-inspection passes.
- `guarded_field` / `guarded_transition` (exit 2/1): the field or status
  is owned by a domain command (inspection result, invoice payment,
  fabric-test verdict, LC claim); generic update refuses it — use the
  named domain command so its invariant checks run.
- Database locked: another process holds the write lock; Stitchledger uses
  `BEGIN IMMEDIATE` transactions, so retry once the other command finishes.

## Documentation

- `docs/commands.md` — generated command reference, pinned by tests.
- `docs/architecture.md` — layering, transaction and duplication rules.
- `docs/runbook.md` — backup, restore, upgrade and incident procedures.
- `SECURITY.md` — trust model, permissions and data handling.
- `CONTRIBUTING.md` — development setup and quality gates.
- `CHANGELOG.md` — released changes and known limitations.

## Contributing

```bash
uv sync --locked
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
python3 scripts/duplication.py --ratchet
```

Tests assert outcomes through the real CLI (text, JSON and exit codes).
Coverage floor, duplication ceilings and the command reference are gated in
CI and ratchet in one direction only: coverage up, duplication down. The
duplication ceilings are not yet met (see the changelog known
limitations); CI ratchets the measured baseline down only, and the
ceilings were not raised to hide the debt.

## Licence

MIT. See `LICENSE`.
