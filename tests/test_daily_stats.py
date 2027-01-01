"""Offline tests for daily electricity statistics."""
import asyncio
import importlib.util
import logging
import os
import sys
import types
from datetime import date, datetime, timedelta, timezone

REPO = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "custom_components",
    "bestin",
)
KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 13, 14, 30, tzinfo=KST)

# Stub the few Home Assistant names daily_stats imports.
for name in ("homeassistant", "homeassistant.core", "homeassistant.util"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["homeassistant.core"].HomeAssistant = object
dt = types.ModuleType("homeassistant.util.dt")
dt.now = lambda: NOW


def _start_of_local_day(day=None):
    if day is None:
        day = NOW
    if isinstance(day, datetime):
        day = day.astimezone(KST).date()
    return datetime(day.year, day.month, day.day, tzinfo=KST)


dt.start_of_local_day = _start_of_local_day
dt.utc_from_timestamp = lambda ts: datetime.fromtimestamp(ts, timezone.utc)
sys.modules["homeassistant.util.dt"] = dt
sys.modules["homeassistant.util"].dt = dt

pkg = types.ModuleType("bst")
pkg.__path__ = [REPO]
sys.modules["bst"] = pkg
const = types.ModuleType("bst.const")
const.DOMAIN = "bestin"
const.LOGGER = logging.getLogger("test")
sys.modules["bst.const"] = const
spec = importlib.util.spec_from_file_location("bst.daily_stats", f"{REPO}/daily_stats.py")
ds = importlib.util.module_from_spec(spec)
sys.modules["bst.daily_stats"] = ds
spec.loader.exec_module(ds)

failures = []


def check(label, got, want):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {label}: got {got!r}, want {want!r}")
    if not ok:
        failures.append(label)


def at(h, m=0, day=13):
    return datetime(2026, 12, day, h, m, tzinfo=KST)


# Daily electricity rows: 01 is electricity; bad rows are skipped.
rows = [
    {"ENERGY_YEAR": "2026", "ENERGY_MONTH": "12", "ENERGY_DAY": "13", "ENERGY_USE01": 6.6},
    {"ENERGY_YEAR": "2026", "ENERGY_MONTH": "12", "ENERGY_DAY": "08", "ENERGY_USE01": 7.4},
    {"ENERGY_YEAR": "2026", "ENERGY_MONTH": "11", "ENERGY_DAY": "30", "ENERGY_USE01": 8.2},
    {"ENERGY_MONTH": "12"},
    "junk",
]
days = ds.daily_electricity(rows)
check("daily rows parsed", days,
      {date(2026, 12, 13): 6.6, date(2026, 12, 8): 7.4, date(2026, 11, 30): 8.2})
check("not a list", ds.daily_electricity({"error": 1}), {})

# Writing electricity: one row per day at local midnight, gaps have no row,
# the sum carries on from the row before.
written = []


async def fake_sum_before(hass, stat_id, before, days):
    written.append(("base", stat_id, before, days))
    return 100.0


ds._sum_before = fake_sum_before
ds._write = lambda hass, meta, points: written.append(("write", meta, points))


class FakeHass:
    class config:
        components = {"recorder"}


asyncio.run(ds.async_import_electricity(FakeHass(), days))
base = written[0]
check("base looked up before the first day", (base[2], base[3]), (at(0, day=30).replace(month=11), 62))
meta, points = written[1][1], written[1][2]
check("electricity statistic id", meta["statistic_id"], "bestin:electricity_daily")
check("kWh, energy class", (meta["unit_of_measurement"], meta["unit_class"]), ("kWh", "energy"))
check("one row per day, gap days have none", [p[0] for p in points],
      [at(0, day=30).replace(month=11), at(0, day=8), at(0, day=13)])
check("sums carry on over the gap", [p[2] for p in points], [108.2, 115.6, 122.2])

written.clear()


class NoRecorder:
    class config:
        components = set()


asyncio.run(ds.async_import_electricity(NoRecorder(), days))
check("no recorder: nothing written", written, [])

if failures:
    print(f"\n{len(failures)} failure(s): {failures}")
    sys.exit(1)
print("\nFAILURES: none")
