"""Defect Pareto forecast and DHU trend projection.

Forecast mode buckets stored defect records by inspection date and
projects each code's count trend, so a code small today but climbing
every bucket is visible before it becomes the vital few. Beside it,
production entries give the DHU (defects per hundred units) series
over the identical buckets, against a caller-stated limit if given.
The two series are different universes and are never merged:
inspection records count what inspectors coded, production defects
what lines reported against pieces made. Each forecast is an
exact-Decimal least-squares trend over bucket index, reported raw --
a projection below zero is flagged, never clamped. Nothing writes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from stitchledger import validate as v
from stitchledger.domain_quality import defect_pareto
from stitchledger.errors import fail, out_of_range
from stitchledger.render import Payload
from stitchledger.store import Session, row_int

# Declared verdict policy: a forecast bucket a quarter above the
# observed mean bucket is a surge; a tenth above, DHU climbing a
# tenth, one code forecast at half of all defects, or a vital-few
# code gaining five share points are each watch-worthy.
_SURGE_RATIO = Decimal("1.25")
_WATCH_RATIO = Decimal("1.10")
_DHU_WATCH_CHANGE_PCT = Decimal(10)
_CONCENTRATION_SHARE_PCT = Decimal(50)
_SHARE_GAIN_WATCH_PP = Decimal(5)
_VITAL_FEW_SHARE_PCT = Decimal(80)
_INTERVAL_Z = Decimal("1.96")
_MIN_DHU_BUCKETS = 3


def _q4(value: Decimal) -> str:
    return str(v.quantize(value, "0.0001"))


def _q2(value: Decimal) -> str:
    return str(v.quantize(value))


@dataclass(frozen=True)
class _Fit:
    """One bucket series' least-squares trend and projection."""

    slope: Decimal
    intercept: Decimal
    r_squared: Decimal
    residual_rmse: Decimal
    max_abs_residual: Decimal
    forecasts: tuple[tuple[Decimal, Decimal, Decimal], ...]

    @property
    def direction(self) -> str:
        if self.slope > 0:
            return "rising"
        if self.slope < 0:
            return "falling"
        return "flat"

    def summary(self) -> Payload:
        return {
            "slope_per_bucket": _q4(self.slope),
            "intercept": _q4(self.intercept),
            "r_squared": _q4(self.r_squared),
            "residual_rmse": _q4(self.residual_rmse),
            "max_abs_residual": _q4(self.max_abs_residual),
            "direction": self.direction,
        }


def _fit(xs: list[int], ys: list[Decimal], future_xs: list[int]) -> _Fit:
    """Least-squares trend over bucket index, exact Decimal.

    ``xs`` need not be contiguous: a DHU bucket with no production
    is absent, keeping neighbours at their true distance.
    """
    n = len(xs)
    with localcontext() as ctx:
        ctx.prec = 50
        x_mean = Decimal(sum(xs)) / n
        y_mean = sum(ys, Decimal(0)) / n
        sxx = sum(((Decimal(x) - x_mean) ** 2 for x in xs), Decimal(0))
        sxy = sum(
            ((Decimal(x) - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True)), Decimal(0)
        )
        slope = sxy / sxx
        intercept = y_mean - slope * x_mean
        residuals = [y - (intercept + slope * x) for x, y in zip(xs, ys, strict=True)]
        ss_res = sum((residual**2 for residual in residuals), Decimal(0))
        ss_tot = sum(((y - y_mean) ** 2 for y in ys), Decimal(0))
        # A constant series is fitted perfectly; R-squared is declared
        # 1 there rather than dividing by a zero total variance.
        r_squared = Decimal(1) - ss_res / ss_tot if ss_tot else Decimal(1)
        std_error = (ss_res / (n - 2)).sqrt() if n > 2 else Decimal(0)
        forecasts: list[tuple[Decimal, Decimal, Decimal]] = []
        for x in future_xs:
            point = intercept + slope * x
            leverage = (Decimal(1) + Decimal(1) / n + (Decimal(x) - x_mean) ** 2 / sxx).sqrt()
            half = _INTERVAL_Z * std_error * leverage
            forecasts.append((point, point - half, point + half))
        return _Fit(
            slope=slope,
            intercept=intercept,
            r_squared=r_squared,
            residual_rmse=(ss_res / n).sqrt(),
            max_abs_residual=max(abs(residual) for residual in residuals),
            forecasts=tuple(forecasts),
        )


def _bucket_index(day: date, as_of: date, bucket_days: int, buckets: int) -> int:
    """Bucket holding ``day``; buckets end at ``as_of``, newest last.

    Bucket ``i`` covers ``(as_of-(buckets-i)*bucket_days,
    as_of-(buckets-i-1)*bucket_days]``; boundary dates go to the
    older bucket. Callers only pass days inside the window.
    """
    return buckets - 1 - (as_of - day).days // bucket_days


def _vital_few(ranked: list[tuple[str, Decimal]], total: Decimal) -> list[str]:
    """Codes, in ranked order, up to and including the 80% crossing."""
    if total <= 0:
        return []
    vital: list[str] = []
    cumulative = Decimal(0)
    for code, amount in ranked:
        vital.append(code)
        cumulative += amount
        if cumulative * 100 >= _VITAL_FEW_SHARE_PCT * total:
            break
    return vital


def defect_pareto_forecast(
    session: Session,
    po_id: int | None = None,
    *,
    mode: str = "pareto",
    as_of: str = "",
    bucket_days: int = 7,
    buckets: int = 6,
    horizon_buckets: int = 3,
    dhu_limit: str = "",
) -> Payload:
    """Defect Pareto by code, optionally with forecast and DHU trend.

    ``mode=pareto`` (default) is the stored Pareto, unchanged.
    ``mode=forecast`` buckets defect records and production entries
    into ``buckets`` buckets of ``bucket_days`` ending at ``as_of``
    (today when unstated) and projects ``horizon_buckets`` ahead;
    ``dhu_limit`` is the caller's DHU ceiling, judged only when
    stated because no table stores one for this scope.
    """
    chosen = v.require_choice(mode, "mode", ("pareto", "forecast"))
    if chosen == "pareto":
        # Forecast inputs without forecast mode would otherwise be
        # silently ignored; refuse so the caller sees the mismatch.
        supplied = [
            name
            for name, raw, default in (
                ("as_of", as_of, ""),
                ("bucket_days", bucket_days, 7),
                ("buckets", buckets, 6),
                ("horizon_buckets", horizon_buckets, 3),
                ("dhu_limit", dhu_limit, ""),
            )
            if raw != default and str(raw).strip() != str(default)
        ]
        if supplied:
            fail(
                "forecast_requires_mode",
                "bucket, horizon, as-of and DHU limit need mode=forecast",
                fields=supplied,
            )
        return defect_pareto(session, po_id)

    width = v.require_range(v.parse_int(bucket_days, "bucket_days"), "bucket_days", 1, 31)
    count = v.require_range(v.parse_int(buckets, "buckets"), "buckets", 3, 26)
    horizon = v.require_range(
        v.parse_int(horizon_buckets, "horizon_buckets"), "horizon_buckets", 1, 12
    )
    end = v.parse_date(as_of, "as_of") if str(as_of).strip() else date.today()
    limit: Decimal | None = None
    if str(dhu_limit).strip():
        limit = v.parse_decimal(dhu_limit, "dhu_limit")
        if limit < 0 or limit > 1000:
            raise out_of_range(
                f"dhu_limit must be between 0 and 1000, got {limit}", field="dhu_limit"
            )
    window_start = end - timedelta(days=width * count)
    future_xs = list(range(count, count + horizon))

    defect_rows = session.fetchall(
        "SELECT d.defect_code AS defect_code, d.category AS category,"
        " COALESCE(NULLIF(i.inspected_date, ''), substr(i.created_at, 1, 10))"
        "   AS defect_day,"
        " SUM(d.count) AS total,"
        " SUM(CASE WHEN d.severity = 'critical' THEN d.count ELSE 0 END) AS critical"
        " FROM defect_records d JOIN inspections i ON i.id = d.inspection_id"
        " WHERE (? IS NULL OR i.po_id = ?)"
        " AND COALESCE(NULLIF(i.inspected_date, ''), substr(i.created_at, 1, 10)) > ?"
        " AND COALESCE(NULLIF(i.inspected_date, ''), substr(i.created_at, 1, 10)) <= ?"
        " GROUP BY d.defect_code, d.category, defect_day",
        (po_id, po_id, window_start.isoformat(), end.isoformat()),
    )
    # Zero-filled bucket counts per code: inside the window, a bucket
    # with no record for a code is a recorded zero, not missing data.
    series: dict[tuple[str, str], list[int]] = {}
    critical_by_key: dict[tuple[str, str], int] = {}
    for row in defect_rows:
        key = (str(row["defect_code"]), str(row["category"]))
        counts = series.setdefault(key, [0] * count)
        day = v.parse_date(row["defect_day"], "defect_day")
        counts[_bucket_index(day, end, width, count)] += row_int(row, "total")
        critical_by_key[key] = critical_by_key.get(key, 0) + row_int(row, "critical")

    production_rows = session.fetchall(
        "SELECT entry_date, SUM(produced) AS produced, SUM(defects) AS defects"
        " FROM production_entries"
        " WHERE (? IS NULL OR po_id = ?) AND entry_date > ? AND entry_date <= ?"
        " GROUP BY entry_date",
        (po_id, po_id, window_start.isoformat(), end.isoformat()),
    )
    produced_by_bucket = [0] * count
    defects_by_bucket = [0] * count
    for row in production_rows:
        index = _bucket_index(v.parse_date(row["entry_date"], "entry_date"), end, width, count)
        produced_by_bucket[index] += row_int(row, "produced")
        defects_by_bucket[index] += row_int(row, "defects")

    with localcontext() as ctx:
        ctx.prec = 50
        rows: list[Payload] = []
        forecast_totals: dict[tuple[str, str], Decimal] = {}
        observed_totals: dict[tuple[str, str], int] = {}
        for (code, category), counts in series.items():
            fit = _fit(list(range(count)), [Decimal(c) for c in counts], future_xs)
            forecast_total = sum((point for point, _, _ in fit.forecasts), Decimal(0))
            forecast_totals[(code, category)] = forecast_total
            observed_totals[(code, category)] = sum(counts)
            rows.append(
                {
                    "defect_code": code,
                    "category": category,
                    "observed_counts": counts,
                    "observed_total": sum(counts),
                    "critical": critical_by_key[(code, category)],
                    "critical_share_pct": v.percent_text(
                        critical_by_key[(code, category)], sum(counts)
                    ),
                    **fit.summary(),
                    "forecasts": [
                        {
                            "bucket_offset": offset,
                            "forecast": _q4(point),
                            "lower_95": _q4(lower),
                            "upper_95": _q4(upper),
                        }
                        for offset, (point, lower, upper) in enumerate(fit.forecasts, start=1)
                    ],
                    "forecast_total": _q4(forecast_total),
                    "forecast_per_bucket": _q4(forecast_total / horizon),
                    "negative_forecast": any(point < 0 for point, _, _ in fit.forecasts),
                }
            )
        total_observed = sum(observed_totals.values())
        total_forecast = sum(forecast_totals.values(), Decimal(0))
        observed_ranked = sorted(observed_totals.items(), key=lambda item: (-item[1], item[0]))
        forecast_ranked = sorted(forecast_totals.items(), key=lambda item: (-item[1], item[0]))
        forecast_rank = {key: rank for rank, (key, _) in enumerate(forecast_ranked, 1)}
        cumulative_forecast = Decimal(0)
        cumulative_share: dict[tuple[str, str], Decimal | None] = {}
        for key, amount in forecast_ranked:
            cumulative_forecast += amount
            cumulative_share[key] = (
                cumulative_forecast * 100 / total_forecast if total_forecast > 0 else None
            )
        for rank, (key, observed) in enumerate(observed_ranked, 1):
            row = next(r for r in rows if (r["defect_code"], r["category"]) == key)
            share = Decimal(observed * 100) / total_observed if total_observed else Decimal(0)
            forecast_share = (
                forecast_totals[key] * 100 / total_forecast if total_forecast > 0 else None
            )
            row["rank"] = rank
            row["share_pct"] = _q2(share)
            row["forecast_rank"] = forecast_rank[key]
            row["forecast_share_pct"] = _q2(forecast_share) if forecast_share is not None else None
            row["share_change_pp"] = (
                _q2(forecast_share - share) if forecast_share is not None else None
            )
            cumulative = cumulative_share[key]
            row["forecast_cumulative_pct"] = _q2(cumulative) if cumulative is not None else None
        rows.sort(key=lambda r: int(str(r["rank"])))
        vital_observed = _vital_few(
            [(key[0], Decimal(amount)) for key, amount in observed_ranked], Decimal(total_observed)
        )
        vital_forecast = _vital_few(
            [(key[0], amount) for key, amount in forecast_ranked], total_forecast
        )
        for row in rows:
            row["vital_few_observed"] = row["defect_code"] in vital_observed
            row["vital_few_forecast"] = row["defect_code"] in vital_forecast

        bucket_totals = [sum(c[index] for c in series.values()) for index in range(count)]
        total_fit = (
            _fit(list(range(count)), [Decimal(c) for c in bucket_totals], future_xs)
            if series
            else None
        )
        observed_mean = Decimal(total_observed) / count
        forecast_per_bucket = total_forecast / horizon if series else Decimal(0)

        dhu_payload, dhu_fit, last_dhu = _dhu_projection(
            produced_by_bucket, defects_by_bucket, end, width, future_xs, limit
        )
        verdict, reasons = _verdict(
            total_observed=total_observed,
            observed_mean=observed_mean,
            forecast_per_bucket=forecast_per_bucket,
            total_fit=total_fit,
            rows=rows,
            dhu_fit=dhu_fit,
            last_dhu=last_dhu,
            limit=limit,
            produced_buckets=sum(1 for produced in produced_by_bucket if produced),
        )

    return {
        "verdict": verdict,
        "mode": "forecast",
        "po_id": po_id,
        "as_of": end.isoformat(),
        "bucket_days": width,
        "buckets": count,
        "horizon_buckets": horizon,
        "window_start_exclusive": window_start.isoformat(),
        "bucket_ends": [
            (end - timedelta(days=width * (count - 1 - index))).isoformat()
            for index in range(count)
        ],
        "total_defects_observed": total_observed,
        "observed_counts": bucket_totals,
        "observed_mean_per_bucket": _q4(observed_mean),
        "forecast_total_defects": _q4(total_forecast),
        "forecast_defects_per_bucket": _q4(forecast_per_bucket),
        "total_trend": total_fit.summary() if total_fit else None,
        "vital_few_observed": vital_observed,
        "vital_few_forecast": vital_forecast,
        "rising_codes": [r["defect_code"] for r in rows if r["direction"] == "rising"],
        "negative_forecast_codes": [r["defect_code"] for r in rows if r["negative_forecast"]],
        "reasons": reasons,
        "dhu": dhu_payload,
        "rows": rows,
    }


def _dhu_projection(
    produced_by_bucket: list[int],
    defects_by_bucket: list[int],
    end: date,
    width: int,
    future_xs: list[int],
    limit: Decimal | None,
) -> tuple[Payload, _Fit | None, Decimal | None]:
    """DHU per bucket and its projection; gaps stay gaps."""
    count = len(produced_by_bucket)
    readings: list[tuple[int, Decimal]] = []
    bucket_rows: list[Payload] = []
    for index in range(count):
        produced = produced_by_bucket[index]
        defects = defects_by_bucket[index]
        dhu = Decimal(defects * 100) / produced if produced else None
        if dhu is not None:
            readings.append((index, dhu))
        bucket_rows.append(
            {
                "bucket": index,
                "bucket_end": (end - timedelta(days=width * (count - 1 - index))).isoformat(),
                "produced": produced,
                "defects": defects,
                "dhu": _q4(dhu) if dhu is not None else None,
            }
        )
    payload: Payload = {
        "limit": _q4(limit) if limit is not None else None,
        "buckets": bucket_rows,
        "observed_buckets": len(readings),
        "state": "projected" if len(readings) >= _MIN_DHU_BUCKETS else "insufficient_history",
        "last_dhu": _q4(readings[-1][1]) if readings else None,
        "trend": None,
        "forecasts": [],
        "forecast_end": None,
        "change_vs_last_pct": None,
        "already_over_limit": False,
        "buckets_to_limit": None,
    }
    if len(readings) < _MIN_DHU_BUCKETS:
        return payload, None, readings[-1][1] if readings else None
    fit = _fit([index for index, _ in readings], [dhu for _, dhu in readings], future_xs)
    last_dhu = readings[-1][1]
    mean_produced = Decimal(sum(produced_by_bucket)) / len(readings)
    forecast_end = fit.forecasts[-1][0]
    payload["trend"] = fit.summary()
    payload["forecasts"] = [
        {
            "bucket_offset": offset,
            "bucket_end": (end + timedelta(days=width * offset)).isoformat(),
            "forecast_dhu": _q4(point),
            "lower_95": _q4(lower),
            "upper_95": _q4(upper),
            # At the mean produced volume of the observed buckets:
            # a scale for the DHU, not a production forecast.
            "expected_defects_at_mean_produced": _q4(point * mean_produced / 100),
            "negative_forecast": point < 0,
        }
        for offset, (point, lower, upper) in enumerate(fit.forecasts, start=1)
    ]
    payload["forecast_end"] = _q4(forecast_end)
    payload["change_vs_last_pct"] = (
        _q2((forecast_end - last_dhu) * 100 / last_dhu) if last_dhu else None
    )
    if limit is not None:
        already_over = last_dhu > limit or fit.forecasts[0][0] > limit
        payload["already_over_limit"] = already_over
        if not already_over and fit.slope > 0:
            # First future bucket whose point forecast strictly
            # exceeds the limit, solved from the fitted line.
            crossing = (limit - fit.intercept) / fit.slope
            payload["buckets_to_limit"] = max(1, int(crossing - (count - 1)) + 1)
    return payload, fit, last_dhu


def _verdict(
    *,
    total_observed: int,
    observed_mean: Decimal,
    forecast_per_bucket: Decimal,
    total_fit: _Fit | None,
    rows: list[Payload],
    dhu_fit: _Fit | None,
    last_dhu: Decimal | None,
    limit: Decimal | None,
    produced_buckets: int,
) -> tuple[str, list[str]]:
    """Declared thresholds over the two projections; reasons named."""
    if not total_observed and not produced_buckets:
        return "no_data", ["no_defect_or_production_history"]
    risk: list[str] = []
    watch: list[str] = []
    if limit is not None and dhu_fit is not None and dhu_fit.forecasts[-1][0] > limit:
        risk.append("dhu_forecast_over_limit")
    if observed_mean and forecast_per_bucket >= observed_mean * _SURGE_RATIO:
        risk.append("defect_surge_forecast")
    if (
        dhu_fit is not None
        and last_dhu
        and (dhu_fit.forecasts[-1][0] - last_dhu) * 100 / last_dhu >= _DHU_WATCH_CHANGE_PCT
    ):
        watch.append("dhu_rising")
    if observed_mean and forecast_per_bucket >= observed_mean * _WATCH_RATIO:
        watch.append("defect_volume_rising")
    # Concentration is judged on the forecast leader, whoever it is.
    leader_share = max(
        (Decimal(str(r["forecast_share_pct"])) for r in rows if r["forecast_share_pct"]),
        default=None,
    )
    if leader_share is not None and leader_share >= _CONCENTRATION_SHARE_PCT:
        watch.append("forecast_concentration")
    if any(
        r["vital_few_forecast"]
        and r["direction"] == "rising"
        and r["share_change_pp"] is not None
        and Decimal(str(r["share_change_pp"])) >= _SHARE_GAIN_WATCH_PP
        for r in rows
    ):
        watch.append("vital_few_share_gaining")
    if risk:
        return "defect_risk", risk + watch
    if watch:
        return "defect_watch", watch
    total_falling = total_fit is not None and total_fit.slope < 0
    dhu_falling = dhu_fit is not None and dhu_fit.slope < 0
    if (
        (total_falling or dhu_falling)
        and (total_falling or not total_observed)
        and (dhu_falling or dhu_fit is None)
    ):
        return "improving", ["trends_falling"]
    return "stable", []
