# Contributing

## Setup

```bash
pip install -e ".[dev]"
stitchledger --db /tmp/factory.db init --actor dev
```

Python 3.10+ is supported; CI tests 3.10, 3.11 and 3.12.

## Quality gates

All of these must pass before a change lands:

```bash
pytest
ruff check . && ruff format --check .
mypy
python3 scripts/duplication.py --ratchet
pip-audit
python3 scripts/generate_docs.py   # then commit docs/commands.md if changed
```

- Tests assert outcomes through the real CLI: text, JSON and exit codes.
  Seed through domain creators where feasible, not raw inserts.
- Coverage floor sits at the measured level and only ratchets up.
- Duplication ceilings only ratchet down. A red gate is reported red;
  consolidate shapes instead of raising a ceiling or excluding files.
- New arithmetic is a declared calculator row; new reports are declared
  SQL rows; new entities are spec declarations. Templated modules with
  substituted nouns count as duplication.
- Migrations are append-only frozen literals. Never regenerate shipped
  DDL from specs; add a new migration and hash-pin it in tests.
- Every mutation is audited with an actor and permission-checked.
  Settings writes use the same choke point as record writes.

## Commits

Small, logical, green commits at real seams with conventional prefixes
(`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`). Refactors
delete replaced code in the same commit. No internal notes, credentials,
logs, caches or build artifacts are ever committed; a hygiene test
guards the tracked tree.
