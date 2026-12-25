# Changelog

## 1.0.1 — 2026-08-12

Conversion: shared analysis, mode, validation and envelope helpers;
declared command, report, comparison and shorthand calculator rows;
seed and assert tables in tests. Duplication extra fell from 7,558
to 6,481 and repeated blocks from 39 to 24; the 800 extra ceiling
remains red and the baseline was never raised. Depth: reservation
expiry, rework repeat and TNA owner-load modes, eighty calculators
and boundary outcome tests, taking the tree past 100,000 lines.

## 1.0.0 — 2026-03-20

Final depth: risk, forecast, ageing, lifetime, health, profit,
carbon, efficiency, waste, payment and compliance analysis modes
on existing commands, with exact Decimal money per currency and
no writes from simulations. Modules split at real seams so every
source module is under 500 lines except the frozen migration DDL.
Duplication extra remains above the 800 ceiling and is stated
plainly; the baseline was never raised.

Calculator depth: eighty declared-row calculators appended to the
automation, laundry, embellishment, cut-order, supply, traceability,
upkeep and energy families (pick-to-light and portal throughput,
ozone and tunnel washing, rhinestone and foil embellishment, marker
plotting and recut allowance, trim booking cover, origin evidence
and recall drills, greasing and calibration upkeep, solar, demand
and heat-recovery energy), each with unique fields and summary;
the registry now states 1,548 calculators.


All notable changes to Stitchledger are recorded here. Versions follow
semantic versioning; the package version has one source of truth in
`src/stitchledger/__init__.py`.

## 0.9.0 — 2025-11-08

Depth pass on existing commands: shipment cartons are domain-owned
(the generic writer refuses them), buyer currency locks once any
purchase order exists, and declared create validators guard
cross-entity rows at write time (invoice/order buyer match, bundle
and finishing caps, defect and rework caps, LC shares, freight
routes, duplicate order lines, operations, BOM items, remnants
against roll length, active chemical restrictions). The audit log
is hash-chained and append-only (schema v15) with filtered list,
export and whole-chain verification. Money boards state totals per
currency and never sum across currencies; order margins state an
FX rate or refuse the mix. Bundle check simulates the import in a
rolled-back transaction and reports the data-quality delta.
Pipeline health answers stale, failing and flapping verdicts with
violation trends. Input validation bounds control characters,
decimal digits and date years. Conversion offset the depth:
calculator case tables, command binder runs and shared test
wrappers are declared rows with one home each; duplicate-extra
measured 3,868 with repeated blocks and near-duplicate pairs zero
against the unchanged 800 ceiling -- the gate remains red on
extra and is stated plainly.

Simulation depth on existing leaves: dispatch what-if capacity,
fabric allocation planning, trim shortage/substitution, cash FX
shock/delay/haircut scenarios, reservation-cover disruption, TNA
critical-path float with delay simulation, line-balancing
assignment optimisation, and AQL operating-characteristic analysis
(producer/consumer risk, AOQ, ATI). Backup restore gains a
read-only verify mode with live diff. Calculator families
(resource, warehouse, people, order, planning, safety, style)
converted to declared model rows with behaviour snapshots
identical. Duplicate-extra measured 4,663, repeated blocks 1,
near-duplicate pairs zero against the unchanged 800 ceiling --
the gate remains red on extra and is stated plainly. Five modules
now exceed 500 lines after the simulation depth (store, reliability,
balancing, trim, bundle); the earlier under-500 claim below was true
of that conversion pass and is superseded.

Verified-fix pass: seven insight reports (cutting progress, carton
shipment cover, invoice shipment lag, roll order allocation,
bookings by carrier, shade-lot depth, remnant recovery) pre-aggregate
child rows so two children no longer multiply parent sums; the
sewing-line skill matrix averages half-up in declared SQL and two
production ratios divide in exact Decimal text; migrations read the
schema version under the write lock and init migrates and bootstraps
in one transaction; transaction depth restores after commit or
rollback, with a failed commit rolled back; ageing reports obey the
runner limit instead of a hard-coded cap, entity lists state
`returned`, and searching an entity with no searchable field refuses
`no_search`. Seven read-only boards (certificate expiry, invoice
dunning, consolidation, subcontract, machine, freight quotes, TNA
slippage) are declared `board_row` rows; the first four now answer
their entries under the shared `rows` key. Pipeline health totals
derive from the assertion catalogue instead of a stale pin, and a
bundle quantity floor counts only live (open or in-progress) rework,
so closed rework no longer blocks an honest shrink. The planning
loading calculators and the depth data-quality assertions are their
own family modules under 500 lines each, shared SQL fragments live
in `report_types` instead of the dispatch module, calculator
registration has one path for function and model rows, and update
validators take one `UpdateCheck` value whose floor and
reassignment guards live once. Duplicate-extra fell to 3,675
(filtered 6.87%, repeated blocks and near-duplicate pairs zero)
against the unchanged 800 ceiling; the gate remains red on extra
and is stated plainly.

Conversion pass: every source module is under 500 lines -- frozen
migration DDL, Decimal SQL aggregates, board expression helpers,
the model-expression evaluator, update validators and the lab,
floor, order and style calculator families each have their own
module, with registry order and counts unchanged. Pipeline watches
are declared rows parsed and validated like report rows, the table
allowlist derives from the frozen DDL, and role names derive from
the permission table. Declared SQL fragments assemble at one choke
point (`sql_fragments`) that refuses smuggled statements, comments
and placeholders, with table identifiers checked against the DDL
allowlist; no `S608` suppressions remain in the source. Formatter
artifacts in the CLI and store are normalized. Duplicate-extra
fell to 3,664 (filtered 6.86%, repeated blocks and near-duplicate
pairs zero) against the unchanged 800 ceiling; the gate remains
red on extra and is stated plainly.

Order depth adds 30 order, buyer, style and tech-pack calculators
(ship-window load, buyer cadence, matrix balance, colourway and
size tails, amendment churn, buyer concentration, penalty and
deposit ladders, BOM cost and wastage, bulletin balance, grade
steps, sample burden, fit load, tech-pack completeness, SMV spread,
consumption variance, barcode coverage and development ageing), 18
order-book, buyer, style-pipeline and tech-pack insight reports and
10 order data-quality assertions, bringing the surface to 1,456
calculators, 664 insight reports and 124 assertions over the same
502 leaf commands and 52 entities. Duplicate-extra fell to 3,689
(filtered 6.92%, repeated blocks and near-duplicate pairs zero)
against the unchanged 800 ceiling; the gate remains red on extra
and is stated plainly.

Workplace depth adds 30 people, safety, sustainability and energy
calculators (roster gaps, tenure mix, training seats, leave clash,
overtime spread, incident trend, corrective-action ageing, PPE and
guard cover, exposure quotients, solar self-consumption, water
balance, carbon intensity, peak shaving and heat recovery), 18 crew,
safety and resource insight reports and 10 workplace data-quality
assertions, bringing the surface to 1,426 calculators, 646 insight
reports and 114 assertions over the same 502 leaf commands and 52
entities. Duplicate-extra fell to 3,825 (filtered 7.32%, repeated
blocks and near-duplicate pairs zero) against the unchanged 800
ceiling; the gate remains red on extra and is stated plainly.

Planning depth adds 30 critical-chain, capacity-loading, sequencing
and shipment-consolidation calculators, 18 TNA, capacity and booking
window reports and 10 planning data-quality assertions, bringing the
surface to 1,396 calculators, 628 insight reports and 104 assertions
over the same 502 leaf commands and 52 entities. Calculator
parameters state with semicolons so list values keep their commas,
unknown settings and status filters on status-less entities refuse
typed, decimal text states plain notation only, boolean record keys
refuse, and unused date, migration and record helpers are deleted.
Duplicate-extra fell to 3,942 (filtered 7.71%, repeated blocks and
near-duplicate pairs zero) against the unchanged 800 ceiling; the
gate remains red on extra and is stated plainly.

Data-portability hardening: bundle import refuses unknown and null
row fields and unvalidated creation stamps per row and counts
refused rows (not refusal entries); bundle export reads one
snapshot; backup restore proves schema shape, foreign keys and an
active-admin actor before swapping, keeping a pre-restore safety
copy; file outputs refuse the live database and its wal/shm
sidecars; CSV exports escape spreadsheet formulas and audit export
requires admin; audit detail states old-to-new values for updates
and settings; debit-note settlement settles only that note's own
accruals with one audit row each; report, search and audit totals
are real counts beyond the limit. Docker first-run init is
documented, Compose loads `.env`, CI gains timeouts, concurrency,
one coverage cell, a Docker smoke job and a duplication-baseline
raise guard, and Sentry PII collection is off explicitly. Supply
depth adds 25 fabric/trim booking calculators, 15 supply reports
and 8 supply data-quality assertions, bringing the surface to
1,366 calculators, 610 insight reports and 94 assertions over the
same 502 leaf commands and 52 entities. Duplicate-extra fell to
3,989 (filtered 7.96%, repeated blocks and near-duplicate pairs
zero) against the unchanged 800 ceiling; the gate remains red on
extra and is stated plainly.

Idempotency records now complete for any returned payload, so
partial bundle imports and failed data-quality runs replay their
stored answer and exit code instead of re-applying; finance and
quality command binders mutate by default with explicit read
binders. Declared per-entity update validators guard invoice,
order, roll and reassignment floors, the last active admin cannot
be suspended or demoted, init refuses an existing non-admin actor,
settings/logging/sentry setup and corrupt stored settings answer
inside the typed exit envelope, schema drift refuses typed while
health exits negative, and reported percents and basis points use
exact Decimal fragments with one half-up rounding mode. Commercial
depth adds 25 LC, freight, margin, payment-terms and FX
calculators, 15 currency/terms/margin reports and 8 finance
data-quality assertions, bringing the surface to 1,341 calculators,
595 insight reports and 86 assertions over the same 502 leaf
commands and 52 entities. Duplicate-extra fell further to 4,034
(filtered 8.18%) against the unchanged 800 ceiling; the gate
remains red on extra and is stated plainly.

Conversion pass over the calculator surface: over 700 pure-arithmetic
calculator bodies now declare as model rows over one safe Decimal
expression evaluator, pair verdicts declare through the same engine,
and the size/style mix boards, expedite rows, packing plan and
container stowage each have one shared mechanic. Dated domain
boards now declare entry fields, verdict and counts over one
board runner instead of copying the fetch/shape/count loop, and
calculator case tables declare one header row per calculator with
exact outcome rows instead of repeated dict shapes. Duplicate-extra
fell from 6,799 to 4,178 and repeated six-line blocks from 50 to 0
against ceilings of 800 and 3 that were not raised; filtered
duplication is 8.65% against 18.0. The gate remains red on extra
and is stated plainly rather than gamed. Remaining averages are exact:
the dec_avg aggregate returns the exact mean rounded once, and no
AVG( remains in source SQL. Calculator model families consolidate from 67 modules to 45
area homes (finishing, printing, dyehouse, fabric, pattern,
sewing operations, knitwear, sport kit, warehouse, flow,
workplace, channel, lab, safety, trade finance, working
capital, season, fastness and circular), each family keeping
its declared rows and registry order. Calculator families added since
0.8.0 (denim finishing, flatbed knitwear, lingerie, high-visibility,
DTG and sublimation printing, laboratory assurance, compliance
operations and floor-flow production) bring the surface to 1,316 calculators
and 580 insight reports over the same 502 leaf commands and 52 entities. Data-quality
assertions grow from 39 to 78 on the existing leaves, each with a
failing-row outcome test, and pipeline health totals runs, failures
and violations per kind across the recorded lineage. The model
expression evaluator splits into one method per node kind, runtime
dependencies carry upper bounds, aggregate queries fetch through one
typed store path instead of per-caller optional narrowing or silent
zero substitution, and dated boards bind as_of placeholders by
convention, stating params only for derived values. Probability and
queue calculators are exact: binomial coverage is rational, Poisson
and Erlang terms are Decimal recurrences, and the normal quantile and
arctangent are stated-precision Decimal approximations with pinned
error bounds, so no binary float remains in calculator arithmetic.
Declared calculator and board rows validate at registration, so a
mistyped helper, accessor or parameter refuses where the row is
declared instead of at first call. Dated boards and command families
declare as rows over one runner and one command table, status
transitions go through one guarded store helper, and shared test
seed steps are fixtures. Pipeline assertion counts and their run
records now commit in one transaction, the session actor binds once
and refuses rebinding, CI runs the README quick start as written,
and a suite pin keeps the lockfile matched to the declared runtime
dependencies.

## 0.8.0 — 2025-07-25

Data-quality and lineage depth on the existing 52 entities: pipeline
watches grow from 3 to 39 data-quality assertions over orders,
fabric, production, finance, quality, compliance and planning
records, each answering exit 1 with the violation count. Pipeline
runs record actor, assertion outcome and violations (schema v14),
bundle imports record applied/refused rows and refusal rate, and
125 new insight reports cover pipeline health, production, quality,
finance and operations aggregates. Calculator families for sport,
court and field kit, workwear, uniforms and occasion wear bring the
surface to 502 leaf commands over 52 entities, 1,135 calculators
and 526 insight reports; schema migrations reach v14 with frozen,
hash-pinned DDL, and decimal aggregates remain exact with no
`CAST AS REAL` in source SQL. Large calculator modules were split
at family seams (sport kit, court kit, thermal material, cycling
ergonomics, field safety, bridal finishing) and family case tables
now declare per-calculator specs through one flattening helper.

Known limitations: the duplication gate remains red against its
ratcheting ceilings, which were not raised: duplicate-extra 6,961
against a ceiling of 800 and 51 repeated six-line blocks against 3,
while filtered duplication (13.20% against 18.0) and near-duplicate
pairs (2 against 2) stay inside theirs. Extra rose from 6,618 at
0.7.0 despite conversion removing 585 duplicate-extra in the final
pass; every checkpoint target for extra and blocks was missed.
This is stated plainly rather than gamed.

## 0.7.0 — 2025-05-02

Calculator and board envelopes are now declared once in the engine and
renderer: calculators return a verdict with its fields, domain boards
return a verdict pair or a dated row tuple, and one wrapping path owns
the payload shape. The health check reports schema state honestly
(`schema_behind` when the database lags the latest migration) through
a named `health_check` helper. Large board modules were split at real
seams (quality boards, schedule risk, dispatch, cutting stock, risk
boards, quality analytics, trade risk, balancing).

Depth on the existing 52 entities: twelve new boards (buyer
collections, inspection backlog, GSM variance, size mix, efficiency
spread, rework repeat, cut efficiency, reservation expiry, AQL pass
rate, shipment-invoice gap, style mix, TNA owner load), calculator
families for pattern and sewing operations, cloth finishing, dyehouse,
fastness, fire safety, laboratory testing, cut order, circularity,
freight, warehouse, trade finance, working capital, embellishment,
tax, metrology, traceability, automation, insurance, ergonomics,
season planning and sourcing, and 144 insight reports across ageing,
velocity, concentration, extremes, joins, status pipelines, calendar
buckets, averages and bands. Pipeline watches gain data-quality
assertions (matrix sums, packed quantities, defect counts) that answer
exit 1 on failure, with rerun and bundle re-import idempotency covered
by outcome tests. The surface is 502 leaf commands over 52 entities,
727 calculators and 401 insight reports; schema migrations remain at
v13 with frozen, hash-pinned DDL, and decimal aggregates remain exact
with no `CAST AS REAL` in source SQL.

Known limitations: the duplication gate remains red against its
ratcheting ceilings, which were not raised: duplicate-extra 6,618
against a ceiling of 800 and 52 repeated six-line blocks against 3,
while filtered duplication (14.20% against 18.0) and near-duplicate
pairs (0) stay inside theirs. Envelope conversion removed idiom, but
depth families added idiom faster; extra rose from 6,345 at 0.6.0
despite conversion, and every checkpoint target for extra and blocks
was missed. This is stated plainly rather than gamed.

## 0.6.0 — 2025-02-14

Decimal quantities now aggregate exactly in SQL: the store registers
`dec_sum`/`dec_max`/`dec_min`/`dec_mul`/`dec_div`/`dec_sub`/`dec_round`
and a `DEC` collation, and every board/report `CAST(... AS REAL)` is
converted, so metres, kilograms, minutes and consumption never pass
through a binary float. Decimal report fields render as exact strings.

Depth on the existing 52 entities: cutting-stock roll planning with
exact search, CAPA closure forecast, packing integrity audit,
cumulative schedule capacity profile by ship week, defect escape
exposure in packed quantity, line rebalance planning for a target
output, and an invoice dunning action queue. Calculator families
for textile construction and testing, dyeing, sewing and finishing,
warehouse storage and flow, merchandising range and channel,
workplace and safety compliance, upkeep and energy, printing and
decoration, garment laundry, packaging materials, and laboratory
models (regain, evenness, seam and fastener strength, rub fastness,
lab-dip delta-E; calculator parameters gain a signed decimal kind
for CIELAB axes). Sixty insight reports on exposure,
yield, coverage, recovery, lag and productivity. Large calculator
modules were split at thematic seams (range/channel, upkeep/energy,
storage/flow, workplace/safety, fabric physical/surface, dye
recipe/process, sewing/finishing, yarn/fabric construction), as
were the CAPA closure forecast and packing integrity boards. The
surface is 490 leaf commands over 52 entities, 471 calculators and
257 insight reports; schema migrations remain at v13 with frozen,
hash-pinned DDL.

Known limitations: the duplication gate remains red against its
ratcheting ceilings, which were not raised: duplicate-extra 6,345
against a ceiling of 800 and 60 repeated six-line blocks against 3,
while filtered duplication (15.36% against 18.0) and near-duplicate
pairs (0) stay inside theirs. Conversion removed idiom more slowly
than depth added declared-row surface. Actor identity remains
attribution, not authentication.

## 0.5.0 — 2024-11-28

Fifth factory build, depth on the existing 52 entities with no new
entity surface: optimisation, service, forecast, capacity, people,
commercial, resource, material, compliance, logistics, finance,
operations and sustainability calculator families; risk, operations,
quality, stock, supply, trade, planning and workshop boards;
operations and risk insight reports. Declaration skeletons were
consolidated further (dated board envelope, shared calculator case
and refusal tables, generic-local renaming by area). The surface
is 483 leaf commands over 52 entities, 330 calculators and 197
insight reports; schema migrations remain at v13 with frozen,
hash-pinned DDL.

Known limitations: the duplication gate remains red against its
ratcheting ceilings. Filtered duplication fell 20.09% to 16.57%
and near-duplicate pairs stay at 0, but repeated six-line blocks
rose 60 to 87 and absolute duplicate-extra rose 5,712 to 5,900
because declared-row and refusal-table idioms in the new depth
areas outran conversion; ceilings were not raised to hide it.
Report and board aggregates still cast some decimal quantities
through SQLite REAL; an exact Decimal aggregate conversion is the
next planned change. Actor identity remains attribution, not
authentication.

## 0.4.0 — 2024-09-15

Fourth factory build, depth on the existing 52 entities with no new
entity surface: dispatch critical-ratio sequencing and expedite
planning; AQL switching-rule replay and rectifying inspection;
buyer risk, payment ageing and credit headroom; mixed-carton solver,
carton weight variance and container load planning; CAPA ageing,
repeat findings and buyer audit profile; fabric roll-end, shade
continuity and relaxation boards; skill coverage, cross-training and
absence risk; wash process, peak demand and meter freshness;
maintenance downtime Pareto, backlog ageing and replacement
candidates; subcontract vendor scorecard, exposure and process
yield; letter-of-credit exposure, certificate risk and freight-quote
staleness; defect trends, inspector calibration and rework
economics; TNA slippage, amendment queue and booking cutoffs.
Declaration skeletons were consolidated further (calculator case
tables, refused-error assertions, positional record codes, binder
defaults stated once). The surface is 451 leaf commands over 52
entities, 235 calculators and 149 insight reports; schema
migrations remain at v13 with frozen, hash-pinned DDL.

Known limitations: the duplication gate remains red against its
ratcheting ceilings. Blocks fell 128 to 60, filtered duplication
24.97% to 20.09% and near-duplicate pairs 6 to 0, but absolute
duplicate-extra rose 5,446 to 5,700 because declared-row idioms in
the new depth areas outran conversion; ceilings were not raised to
hide it. Actor identity remains attribution, not authentication.

## 0.3.0 — 2024-07-05

Third factory build: shipment scheduling with late-risk board and
freight-quote comparison; weekly penalty accrual with contractual cap,
debit notes and settlement; sample/approval stages with fit comments
and a cutting gate; barcode/UPC registration and label serial
allocation; washing recipes and batch shrinkage verdicts; operator
incentives gated by efficiency and DHU; order margin, buyer
profitability and margin bridge; cost of quality and audit readiness;
fabric ageing, trim cover and remnant planning; attendance impact,
skill matrix and training plans; order amendments with produced and
invoiced floors; machine maintenance with MTBF/MTTR; utility metering
with derived consumption; subcontract orders with payable on accepted
pieces; operator certifications with expiry boards. Calculator,
report, command-row and field-spec declarations were consolidated
(compact parameter and field grammars, family splits at domain seams)
so new areas cost declaration rows on shared skeletons. The surface is
412 leaf commands over 52 entities, 157 declared calculators and 113
insight reports; schema migrations run to v13 with frozen,
hash-pinned DDL.

Known limitations: the duplication gate remains red against its
ratcheting ceilings (declared rows dominate the exact-duplicate-line
count; ceilings were not raised to hide it, and absolute duplicate
extra grew with the declared surface); actor identity remains
attribution, not authentication.

## 0.2.0 — 2024-04-18

Second factory build: size grading charts and consumption by size,
ratio matrix allocation, fabric lab tests with derived verdicts,
shade-lot allocation, remnant returns, lay checks and bundle tickets,
line balancing and skill gaps, finishing routes and carton ratio
plans, shipment packing lists with document completeness checks,
letter-of-credit milestones, cost variance against target, buyer
scorecards and concentration, chemical-restriction checks,
composition labelling, CAPA closure guards, capacity by week and TNA
slack, shipment readiness and required output, rework aging and
first-pass yield, trim allocation queues, operator roster and absence
cover, audited CSV export, certificate expiry and buyer compliance,
cash forecasting, WIP valuation, supplier scorecards, inventory and
committed-order valuation, tech-pack completeness, shade-lot
continuity risk, validated settings, cross-entity search,
94 declared calculators and 60 insight reports over 33 entities and
262 leaf commands. Generic create/update/transition can no longer
write domain-owned fields or statuses: inspection verdicts, invoice
payments, inspected metres, fabric-test verdicts, LC amounts and
shipment creation, lay-covered cutting start, evidence-backed
CAPA verification and order close all route through domain guards.

Known limitations: the duplication gate is still red against its
ratcheting ceilings (declared command/calculator/report rows dominate
the exact-duplicate-line count; ceilings were not raised to hide it);
actor identity remains attribution, not authentication.

## 0.1.0 — 2024-02-10

First factory build: buyers, styles and tech packs, purchase orders with
colour/size matrices, fabric rolls with four-point inspection and
reservation control, cutting plans and bundles, sewing lines with hourly
production and efficiency, AQL inspections with shipment release guard,
defect Pareto and rework, cartons and guarded shipments, invoicing with
ageing, TNA calendars, compliance certificates and audit findings,
declared calculators and insight reports, schema-contract bundle
export/import with privileged-actor and audit-history refusal, audited
backup/restore, idempotency keys, pipeline run records, structured
logging, Prometheus metrics and opt-in Sentry error tracking.

Known limitations: actor identity is attribution, not authentication
(see SECURITY.md); no server/API or encryption at rest; duplication
gate numbers are reported in the repository quality checks and any red
ceiling is stated there rather than hidden.
