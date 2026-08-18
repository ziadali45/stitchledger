# Architecture

Stitchledger is layered so each kind of knowledge has one home:

1. **Declarations** (`spec_types`, `spec_parse`, `specs_*` family
   modules gathered by `specs`) — entity fields, choices, status
   transitions, roles,
   permissions and guarded fields/transitions owned by domain
   commands. Specs drive validation and generic record commands;
   they never generate DDL. Generic create/update/transition refuses
   guarded writes with a typed code naming the domain path.
2. **Persistence** (`migrations` over `migration_ddl`, `store`
   with `store_decimal`, `sql_fragments`, `validate`, `records`
   with `record_checks`, `record_coerce`) — frozen literal DDL applied atomically and
   contiguity-checked; one audited write choke point whose audit
   detail states old-to-new values; `BEGIN IMMEDIATE` transactions
   with savepoint nesting; bound parameters everywhere; identifiers
   only through closed allowlists; exact-decimal SQL functions
   (`dec_sum` and friends) instead of float casts. Bundle exchange
   (`bundle`) and backup/restore (`commands_data`) validate shape,
   foreign keys and actor before any file replaces the ledger, and
   file outputs refuse the live database path.
3. **Domain rules** (`domain_*`, one module per concern: fabric,
   quality, orders, production, finance, grading, materials, cutting,
   balancing, finishing, trade, compliance, capacity, schedule,
   rework, trim, people, route, assurance, WIP, supplier, inventory,
   documents, export) — cross-entity invariants: inspected-metres
   reservations, AQL shipment release, size-matrix balance, bundle
   stage order, invoice overpayment refusal, CAPA closure, carton
   linking. Check-then-write rules re-read inside the write
   transaction; aggregations are set-based SQL with named verdicts.
4. **Declared engines** (`engine`, `calc_expr` arithmetic with
   the `calc_model_expr` evaluator, `calc_*` families, `insights_*`
   report families over `report_types`, `boards` with
   `board_helpers`, `pipeline_watches` families) — calculators, reports, boards and
   data-quality assertions are declared rows (parameters plus one
   distinct function, or literal set-based SQL) over shared runners.
   New arithmetic is a row, not a copied module; templated modules
   with substituted nouns are treated as duplication, not depth.
   Report, search and audit totals are real counts, not page sizes.
5. **Thin CLI** (`cli`, `render`, `config`, `observability`,
   `command_types`, `commands_common` plus the `commands_*` family
   tables) — command rows declare
   path, arguments, permission, mutation flag and verdict policy over
   one adapter (`domain_row`/`adapt`); a row carries only what differs
   between commands. Parsing, actor checks, idempotency replay,
   rendering, exit codes and the typed database/file error envelope
   live in the dispatcher once.

## Invariants

- Money is integer USD cents; decimal quantities are exact `Decimal`
  stored as text. Fractional cents are refused.
- Exit codes: 0 answered, 1 negative/partial, 2 unusable input.
  Partial bundle imports report per-row refusals and exit 1.
- No queries in loops on hot paths: aggregations are set-based SQL,
  reference checks are single probes, report SQL aggregates in the
  database. Query-count tests pin the paths that matter.
- Every mutation is audited in the same transaction with a required
  actor. Settings writes use the same choke point.
- Database, backups and bundle exports are `0600` and atomic.
- Bundle imports validate the JSON Schema contract and stamp before
  applying rows, refuse privileged-actor and audit-history rows, and
  validate every field value per row with stable refusal codes.
- Duplication is measured by `scripts/duplication.py` (raw/filtered
  duplicate lines, repeated six-line blocks, near-duplicate functions,
  duplicate-extra absolute) and gated in CI with ceilings that only
  ratchet down. Filtered lines exclude imports, docstrings, comments
  and trivial punctuation; frozen migration DDL stays measured.

## Data model notes

Decimal columns (`smv_minutes`, `length_m`, `metres`, `consumption`,
`gross_weight_kg`) are TEXT. Status fields carry declared transition
maps; generic update cannot change code or status. Reference fields
accept a numeric id or business code and resolve inside the transaction.

Entity, calculator and report declarations are compact rows parsed by
one grammar each (`spec_types.Field.parse`, the engine parameter
grammar, declared SQL report rows): adding an entity or calculator is
adding a row, and the registry refuses duplicate names at import.
Domain-owned fields and transitions are declared guarded on the
entity; generic create/update/transition never offers them, and the
domain command that owns them re-checks its invariant inside the
write transaction (amendment floors, receipt totals, reading order).
Migrations are append-only frozen DDL, hash-pinned in tests; specs
never generate DDL.
