"""Structured logging, health check, error tracking and metrics.

Health and metrics expose aggregate counts only, never catalogue rows.
Sentry is initialised only when a DSN is supplied through the environment.
"""

from __future__ import annotations

import logging
import sys

import sentry_sdk
import structlog
from prometheus_client import CollectorRegistry, Counter, Gauge, generate_latest

from stitchledger.errors import fail

_registry = CollectorRegistry()
COMMANDS = Counter(
    "stitchledger_commands_total", "CLI commands by outcome", ["outcome"], registry=_registry
)
_configured = False


def configure_logging(level: str = "INFO") -> None:
    global _configured
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        fail("bad_log_level", f"log level {level!r} is not a known level")
    logging.basicConfig(level=getattr(logging, level), stream=sys.stderr, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level)),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str = "stitchledger") -> structlog.stdlib.BoundLogger:
    if not _configured:
        configure_logging()
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger


def init_sentry(dsn: str) -> bool:
    """Enable error tracking when a DSN is configured; report whether on."""
    if not dsn:
        return False
    # PII collection is off explicitly, not by SDK default: factory
    # records, actor codes and file paths never leave with an error.
    # sentry-sdk 2 spells that send_default_pii=False; 3 removed the
    # option for data_collection categories, so an unknown-option
    # TypeError retries with every category off.
    try:
        sentry_sdk.init(  # type: ignore[call-arg]
            dsn=dsn, traces_sample_rate=0.0, send_default_pii=False
        )
    except TypeError:
        try:
            sentry_sdk.init(
                dsn=dsn,
                traces_sample_rate=0.0,
                data_collection={  # type: ignore[arg-type]
                    "user_info": False,
                    "cookies": {"mode": "off"},
                    "http_bodies": [],
                    "url_query_params": {"mode": "off"},
                    "stack_frame_variables": False,
                    "frame_context_lines": 0,
                    "database_query_data": False,
                },
            )
        except Exception as exc:  # SDK raises its own BadDsn family
            fail("bad_sentry_dsn", f"SENTRY_DSN is not usable: {exc}")
    except Exception as exc:  # SDK raises its own BadDsn family
        fail("bad_sentry_dsn", f"SENTRY_DSN is not usable: {exc}")
    return True


def record_command(outcome: str) -> None:
    COMMANDS.labels(outcome=outcome).inc()


def metrics_text(counts: dict[str, int], schema_version: int) -> str:
    """Render aggregate gauges plus the command counter in Prometheus text."""
    registry = CollectorRegistry()
    gauge = Gauge(
        "stitchledger_records",
        "Record count by table (aggregate only)",
        ["table"],
        registry=registry,
    )
    for table in sorted(counts):
        gauge.labels(table=table).set(counts[table])
    version = Gauge("stitchledger_schema_version", "Applied schema version", registry=registry)
    version.set(schema_version)
    body = generate_latest(registry).decode("utf-8")
    return body + generate_latest(_registry).decode("utf-8")


def health_check(
    counts: dict[str, int],
    schema_version: int,
    latest_schema: int,
    version: str,
    factory_name: str | None,
) -> dict[str, object]:
    """Aggregate health payload for the ``health`` command and probes.

    The container HEALTHCHECK and any external cron probe read this
    one shape: database reachability is implied by the counts having
    been read, schema drift is visible against the latest migration,
    and only aggregate record counts are exposed, never catalogue
    rows or actor details.
    """
    return {
        "status": (
            "ok"
            if schema_version == latest_schema
            else "schema_behind"
            if schema_version < latest_schema
            else "schema_ahead"
        ),
        "version": version,
        "schema_version": schema_version,
        "latest_schema": latest_schema,
        "factory_name": factory_name,
        "records": sum(counts.values()),
        "tables": counts,
    }
