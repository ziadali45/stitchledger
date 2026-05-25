# Security and trust model

## Attribution, not authentication

Every mutation requires `--actor CODE` naming a registered, active actor,
and the actor's role is checked against the command's permission
(`read`, `write`, `approve`, `finance`, `fabric`, `production`,
`quality`, `admin`). The audit trail records who the operator claimed to
be. Stitchledger does **not** authenticate that claim: anyone with shell
access to the database file can act as any actor. Treat the database file
and its backups as the security boundary — `0600` permissions, encrypted
disk, and operating-system accounts per operator. This is a deliberate
single-factory CLI trust model, documented rather than disguised.

Reads follow the same gates as writes. An entity's list/show (and
its codes in cross-entity search) require its read permission:
derived from the create permission, so finance, fabric, production,
quality and admin entities read under that permission and only
write-default entities (buyers, styles, orders) read as plain
`read`. Insight reports carry their family gate (finance, quality,
fabric, production, or `write` for the mixed order-book families);
the audit-activity report, `audit list` and `settings get` are
admin-only. A `viewer` actor therefore reads the order book but
never invoices, audit rows, settings or finance reports.

## Data handling

- Database, backups and bundle exports are created `0600` and written
  atomically (temporary file, fsync-free rename, permission re-applied).
- Health and metrics expose aggregate counts only. They are
  unauthenticated because the CLI has no server; do not expose them
  through a wrapper without adding authentication there.
- Secrets come from the environment only (`SENTRY_DSN`); nothing secret
  is stored in the database, bundle or repository. `.env` files are
  gitignored; `.env.example` carries no values.
- All SQL values are bound parameters. Identifiers pass closed
  allowlists. LIKE search text is escaped so wildcards match literally.
- Bundle imports validate a JSON Schema contract and content stamp
  before applying rows, refuse privileged-actor rows
  (`bundle_privileged_actor`) and caller-supplied audit history
  (`bundle_audit_history`), and validate every field value per row.
  A forged audit trail cannot be imported as native history.
- Idempotency keys reserve before the handler runs; a crash leaves a
  pending reservation that refuses replay (`idempotency_pending`) rather
  than double-applying a mutation.
- Error tracking through sentry-sdk is opt-in via `SENTRY_DSN` and sends
  no default PII. Structured logs go to stderr and carry command names
  and outcomes, not record contents.

## Known limitations

- No encryption at rest beyond filesystem controls.
- No multi-user server, sessions or password authentication.
- Audit rows are tamper-evident only to the extent the database file is
  protected; a writer with file access can rewrite history. Ship audit
  exports or backups off-machine for evidence.
- Dependency audit runs in CI (`pip-audit`); the local package itself is
  skipped there because it is not published to PyPI.
