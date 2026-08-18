"""Typed errors with stable codes and the documented exit-code contract.

Exit codes: 0 answered, 1 negative/partial answer, 2 unusable input or
environment. Handlers raise :class:`StitchError`; the CLI boundary renders
it and returns its exit code. Nothing is silently clamped or skipped.
"""

from __future__ import annotations

from typing import NoReturn


class StitchError(Exception):
    """An expected, user-facing failure with a stable machine code."""

    def __init__(
        self, code: str, message: str, exit_code: int = 1, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
        self.details = details or {}

    def payload(self) -> dict[str, object]:
        body: dict[str, object] = {"error": self.code, "message": self.message}
        if self.details:
            body["details"] = self.details
        return body


def unusable(code: str, message: str, **details: object) -> StitchError:
    """Build an exit-2 error: the input or environment cannot be used."""
    return StitchError(code, message, exit_code=2, details=dict(details) or None)


def refused(code: str, message: str, **details: object) -> StitchError:
    """Build an exit-1 error: a valid request with a negative answer."""
    return StitchError(code, message, exit_code=1, details=dict(details) or None)


def refuse(code: str, message: str, **details: object) -> NoReturn:
    """Raise an exit-1 refusal: a valid request, a negative answer."""
    raise refused(code, message, **details)


def fail(code: str, message: str, **details: object) -> NoReturn:
    """Raise an exit-2 failure: the input or environment is unusable."""
    raise unusable(code, message, **details)


def not_found(entity: str, key: object) -> StitchError:
    return refused("not_found", f"{entity} {key!r} does not exist", entity=entity, key=str(key))


def duplicate(entity: str, key: object) -> StitchError:
    return refused(
        "duplicate_code", f"{entity} {key!r} already exists", entity=entity, key=str(key)
    )


def out_of_range(message: str, **details: object) -> StitchError:
    """Exit-2 refusal for a value outside its stated range.

    The most common calculator/domain refusal; naming it once keeps
    the stable code in one home instead of repeated at every site.
    """
    return unusable("out_of_range", message, **details)


def bad_transition(message: str, **details: object) -> StitchError:
    """Exit-1 refusal for a status transition the ledger forbids."""
    return refused("bad_transition", message, **details)
