"""Audit chain: entry hashing, list/export filter, chain verification.

Pure functions over audit-row values, split from the session core in
``store``: the session appends chained rows inside its write
transaction, while hashing, filtering and verification need no
database handle and are tested directly.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import TypeGuard

from stitchledger.errors import fail, out_of_range


def audit_value(value: object) -> str:
    """One audit-detail value, quoted and bounded.

    Long text (a waiver reason, a note) truncates with its length
    stated, so one update cannot flood the trail; the row itself
    still carries the full current value.
    """
    text = repr(value)
    return text if len(text) <= 82 else f"{text[:79]}...({len(text)} chars)"


# The first chained row anchors to this genesis value, whether the
# log was empty or held only legacy (pre-v15, empty-hash) rows. The
# legacy segment is reported as such and never backfilled: minting
# hashes at migration time would claim protection the rows never had.
AUDIT_GENESIS_HASH = "0" * 64

# The audit columns every reader selects, in chain order; list, verify
# and backup-verify append only their own WHERE/ORDER tail.
AUDIT_SELECT = (
    "SELECT id, actor, action, entity, entity_id, detail, created_at,"
    " prev_hash, entry_hash FROM audit_log"
)
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def audit_hash_valid(value: object) -> TypeGuard[str]:
    """Whether a stored hash is a well-formed chained-entry hash."""
    return isinstance(value, str) and bool(_HASH_RE.match(value))


_AUDIT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_AUDIT_STAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def audit_entry_hash(
    *,
    prev_hash: str,
    actor: str,
    action: str,
    entity: str,
    entity_id: int,
    detail: str,
    created_at: str,
) -> str:
    """Canonical SHA-256 of one audit entry and its predecessor.

    The field list is JSON-encoded under a versioned domain prefix,
    so no field content (a detail carrying separators, quotes or
    newlines) can shift a boundary and alias another entry. The row
    id is not an input: it is assigned by the insert itself, and
    the prev-hash link already fixes the entry's position.
    """
    canonical = json.dumps(
        [prev_hash, actor, action, entity, entity_id, detail, created_at],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(f"stitchledger/audit/v1\n{canonical}".encode()).hexdigest()


def _audit_bound(value: str, field: str, *, end: bool) -> str:
    """One since/until bound as a half-open ``created_at`` limit.

    A date names the whole UTC day; a ``...Z`` timestamp names that
    second. Both become an exclusive upper bound for ``until`` by
    stepping one unit past, so comparisons stay exact string
    comparisons against the stored second-precision stamps.
    """
    if not value:
        return ""
    try:
        if _AUDIT_DATE_RE.match(value):
            moment = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            step = timedelta(days=1)
        elif _AUDIT_STAMP_RE.match(value):
            moment = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            step = timedelta(seconds=1)
        else:
            fail("bad_date", f"{field} must be YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ", field=field)
        if end:
            moment += step
    except (ValueError, OverflowError):
        fail("bad_date", f"{field} is not a real date or timestamp", field=field)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def audit_filter(
    *,
    actor: str = "",
    entity: str = "",
    action: str = "",
    entity_id: int | None = None,
    since: str = "",
    until: str = "",
) -> tuple[str, tuple[str | int | None, ...]]:
    """The shared audit-list/export WHERE fragment and bound values.

    One home for the filter set so list and export cannot drift:
    every value travels as a bound parameter, empty text and a
    ``None`` entity id mean "no constraint", and since/until are
    the half-open bounds :func:`_audit_bound` states.
    """
    since_bound = _audit_bound(since, "since", end=False)
    until_bound = _audit_bound(until, "until", end=True)
    if since_bound and until_bound and since_bound >= until_bound:
        raise out_of_range("since must not be after until", field="since")
    where = (
        " WHERE (? = '' OR actor = ?) AND (? = '' OR entity = ?)"
        " AND (? = '' OR action = ?) AND (? IS NULL OR entity_id = ?)"
        " AND (? = '' OR created_at >= ?) AND (? = '' OR created_at < ?)"
    )
    params: tuple[str | int | None, ...] = (
        actor,
        actor,
        entity,
        entity,
        action,
        action,
        entity_id,
        entity_id,
        since_bound,
        since_bound,
        until_bound,
        until_bound,
    )
    return where, params


def verify_audit_rows(rows: Iterable[dict[str, object]]) -> dict[str, object]:
    """Verify the hash chain over audit rows in id order.

    Leading empty-hash rows are the legacy pre-chain segment. From
    the first chained row on, every row must carry both hashes,
    link to its predecessor (the genesis value first) and hash to
    its stored entry hash; the first row that does not is the
    broken link, and verification stops there rather than
    reporting downstream rows whose links fail only in cascade.
    Counts state rows examined: ``chained_rows`` is verified
    chained rows before any break, ``total_rows`` every row seen.
    """
    total = 0
    legacy = 0
    chained = 0
    expected_prev = AUDIT_GENESIS_HASH
    head_hash = ""

    def broken(row_id: object, reason: str, **extra: object) -> dict[str, object]:
        return {
            "valid": False,
            "total_rows": total,
            "legacy_rows": legacy,
            "chained_rows": chained,
            "head_hash": head_hash,
            "broken_link": {"id": row_id, "reason": reason, **extra},
        }

    for row in rows:
        total += 1
        row_id = row.get("id")
        prev_hash = row.get("prev_hash")
        entry_hash = row.get("entry_hash")
        if prev_hash == "" and entry_hash == "":
            if chained or head_hash:
                return broken(row_id, "legacy_after_chain")
            legacy += 1
            continue
        actor = row.get("actor")
        action = row.get("action")
        entity = row.get("entity")
        entity_id = row.get("entity_id")
        detail = row.get("detail")
        created_at = row.get("created_at")
        if (
            not isinstance(row_id, int)
            or isinstance(row_id, bool)
            or not isinstance(entity_id, int)
            or isinstance(entity_id, bool)
            or not all(
                isinstance(value, str)
                for value in (prev_hash, entry_hash, actor, action, entity, detail, created_at)
            )
        ):
            return broken(row_id, "malformed_row")
        # Narrowed by the malformed-row check above.
        prev_hash, entry_hash, actor, action, entity, detail, created_at = (
            str(prev_hash),
            str(entry_hash),
            str(actor),
            str(action),
            str(entity),
            str(detail),
            str(created_at),
        )
        if not prev_hash or not entry_hash:
            return broken(row_id, "missing_hash")
        if not audit_hash_valid(prev_hash) or not audit_hash_valid(entry_hash):
            return broken(row_id, "malformed_hash")
        if prev_hash != expected_prev:
            return broken(
                row_id, "prev_mismatch", expected_prev_hash=expected_prev, prev_hash=prev_hash
            )
        recomputed = audit_entry_hash(
            prev_hash=prev_hash,
            actor=actor,
            action=action,
            entity=entity,
            entity_id=entity_id,
            detail=detail,
            created_at=created_at,
        )
        if entry_hash != recomputed:
            return broken(
                row_id, "entry_hash_mismatch", expected_entry_hash=recomputed, entry_hash=entry_hash
            )
        chained += 1
        expected_prev = entry_hash
        head_hash = entry_hash
    return {
        "valid": True,
        "total_rows": total,
        "legacy_rows": legacy,
        "chained_rows": chained,
        "head_hash": head_hash,
        "broken_link": None,
    }
