# Changelog

All notable changes to Stitchledger are recorded here. Versions follow
semantic versioning; the package version has one source of truth in
`src/stitchledger/__init__.py`.

## Unreleased

## 0.1.0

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
