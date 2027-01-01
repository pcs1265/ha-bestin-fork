"""Import daily electricity readings into long-term statistics."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN

STAT_ELECTRICITY = f"{DOMAIN}:electricity_daily"


def with_sums(
    values: list[tuple[datetime, float]], base: float
) -> list[tuple[datetime, float, float]]:
    """누적 합을 붙여요 / Add the running sum, starting from ``base``."""
    out = []
    total = base
    for start, value in values:
        total = round(total + value, 3)
        out.append((start, value, total))
    return out


def daily_electricity(rows: Any) -> dict[date, float]:
    """서버의 일별 행에서 날짜별 전기 / Electricity per day from the
    server's daily rows (01 is electricity, as in the monthly rows)."""
    days: dict[date, float] = {}
    if not isinstance(rows, list):
        return days
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            day = date(
                int(row["ENERGY_YEAR"]), int(row["ENERGY_MONTH"]), int(row["ENERGY_DAY"])
            )
            value = float(row["ENERGY_USE01"])
        except (KeyError, TypeError, ValueError):
            continue
        days[day] = value
    return days


def _metadata(statistic_id: str, name: str, unit: str, unit_class: str) -> dict:
    meta: dict[str, Any] = {
        "has_sum": True,
        "name": name,
        "source": DOMAIN,
        "statistic_id": statistic_id,
        "unit_class": unit_class,
        "unit_of_measurement": unit,
    }
    try:
        from homeassistant.components.recorder.models import StatisticMeanType

        meta["mean_type"] = StatisticMeanType.NONE
    except ImportError:
        meta["has_mean"] = False
    return meta


async def _sum_before(
    hass: HomeAssistant, statistic_id: str, before: datetime, days: int
) -> float:
    """``before`` 바로 전 행의 누적 합 / The sum of the last row before
    ``before`` within ``days``, or 0 when there is none."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period

    def _load() -> float:
        rows = statistics_during_period(
            hass, before - timedelta(days=days), before, {statistic_id}, "hour",
            None, {"sum"},
        ).get(statistic_id, [])
        return float(rows[-1].get("sum") or 0.0) if rows else 0.0

    return await get_instance(hass).async_add_executor_job(_load)


def _write(
    hass: HomeAssistant, meta: dict, points: list[tuple[datetime, float, float]]
) -> None:
    from homeassistant.components.recorder.statistics import async_add_external_statistics

    if points:
        async_add_external_statistics(
            hass, meta,
            [{"start": start, "state": value, "sum": total} for start, value, total in points],
        )


def recorder_ready(hass: HomeAssistant) -> bool:
    return "recorder" in hass.config.components


async def async_import_electricity(hass: HomeAssistant, days: dict[date, float]) -> None:
    """날짜별 전기를 통계로 / Write electricity per day as statistics.

    One row per day at local midnight, holding that day's use, so a daily
    "change" is that day's use. Days the server left out get no row.
    """
    from homeassistant.util import dt as dt_util

    if not days or not recorder_ready(hass):
        return
    ordered = sorted(days)
    starts = [
        (dt_util.start_of_local_day(day), days[day]) for day in ordered
    ]
    # 서버가 며칠씩 빠뜨리기도 해서 넉넉히 거슬러 봐요.
    # The server sometimes leaves out days, so look well back.
    base = await _sum_before(hass, STAT_ELECTRICITY, starts[0][0], 62)
    _write(
        hass,
        _metadata(STAT_ELECTRICITY, "BESTIN electricity per day", "kWh", "energy"),
        with_sums(starts, base),
    )
