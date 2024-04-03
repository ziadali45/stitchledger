"""Runtime configuration, injected into handlers rather than read ad hoc."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from stitchledger.errors import unusable

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass(frozen=True)
class Settings:
    db_path: Path = Path("stitchledger.db")
    json_output: bool = False
    log_level: str = "INFO"
    sentry_dsn: str = ""

    @classmethod
    def from_env(cls, db: str | None = None, json_output: bool = False) -> Settings:
        level = os.environ.get("STITCHLEDGER_LOG_LEVEL", "INFO").upper()
        if level not in LOG_LEVELS:
            raise unusable("bad_log_level", f"STITCHLEDGER_LOG_LEVEL must be one of {LOG_LEVELS}")
        path = db or os.environ.get("STITCHLEDGER_DB") or "stitchledger.db"
        return cls(
            db_path=Path(path),
            json_output=json_output,
            log_level=level,
            sentry_dsn=os.environ.get("SENTRY_DSN", ""),
        )
