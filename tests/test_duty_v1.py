"""Offline tests for direct heating on Smart Home 1.0 and 2.0."""
import asyncio
import importlib.util
import logging
import os
import sys
import types

REPO = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "custom_components",
    "bestin",
)


class _Permissive:
    def __getattr__(self, name):
        return _Permissive()

    def __call__(self, *a, **kw):
        return _Permissive()

    def __iter__(self):
        return iter(())


def _fake(name, **attrs):
    mod = types.ModuleType(name)
    mod.__getattr__ = lambda attr: _Permissive()
    mod.__dict__.update(attrs)
    sys.modules[name] = mod
    return mod


for _name in (
    "xmltodict",
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.climate",
    "homeassistant.components.light",
    "homeassistant.config_entries",
    "homeassistant.helpers",
    "homeassistant.helpers.event",
):
    _fake(_name)
_fake(
    "homeassistant.components.climate.const",
    SERVICE_SET_TEMPERATURE="set_temperature",
    ATTR_HVAC_MODE="hvac_mode",
    ATTR_CURRENT_TEMPERATURE="current_temperature",
    HVACMode=types.SimpleNamespace(HEAT="heat", OFF="off"),
)
_fake("homeassistant.const")
for _key in ("CONF_IP_ADDRESS", "CONF_USERNAME", "CONF_PASSWORD", "CONF_UUID",
             "CONF_SCAN_INTERVAL", "CONF_URL"):
    setattr(sys.modules["homeassistant.const"], _key, _key.lower().removeprefix("conf_"))
_fake("homeassistant.core", callback=lambda func: func)
_fake("homeassistant.util")
_fake("homeassistant.util.dt")

pkg = types.ModuleType("bst")
pkg.__path__ = [REPO]
sys.modules["bst"] = pkg
for _name in ("bst.controller", "bst.until"):
    _fake(_name)
_fake(
    "bst.const",
    LOGGER=logging.getLogger("test"),
    CONF_SESSION="session",
    BRAND_PREFIX="bestin",
    SMART_HOME_1="Smart Home 1.0",
    V2_USER_AGENT="test",
    DOMAIN="bestin",
)


def _load(modname, filename):
    spec = importlib.util.spec_from_file_location(modname, f"{REPO}/{filename}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


center = _load("bst.center", "center.py")

failures = []


def check(name, got, want):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got {got!r}, want {want!r}")
    if not ok:
        failures.append(name)


def make(version, division=0):
    api = object.__new__(center.BestinCenterAPI)
    api.version = version
    api.thermostat_division = division
    api.thermostat_ignored = set()
    api.devices = {}
    api.hass = None
    api.sent = []
    api.reads = []
    api.states = {}

    async def request_home_device(device_type, room_id, unit, value):
        api.sent.append((device_type, room_id, unit, value))

    async def fetch_device_status(device_type, device_number=1):
        api.reads.append((device_type, device_number))

    def set_device(device_type, unit, sub, state):
        api.states[(device_type, str(unit))] = state
        api.devices[f"bestin_{device_type}_{unit}"] = types.SimpleNamespace(
            info=types.SimpleNamespace(state=state)
        )

    api.request_home_device = request_home_device
    api.fetch_device_status = fetch_device_status
    api.set_device = set_device
    return api


V1 = "Smart Home 1.0"
api = make(V1)
api._parse_temper_status(1, "1", "on/22/21.0")
st = api.states[("temper", "1")]
check("1.0 has no presets", "preset_modes" in st or "preset_mode" in st, False)
asyncio.run(api.enqueue_command("bestin_temper_1", None, preset_mode="duty_cycle"))
check("legacy preset ignored", api.sent, [])
asyncio.run(api.enqueue_command("bestin_temper_1", None, room="off/22"))
check("direct off", api.sent, [("temper", 1, "room1", "off/22")])
v2 = make("Smart Home 2.0")
v2._parse_thermostat_status(1, "1", "on/22/21.0")
check("2.0 no presets", "preset_modes" in v2.states[("thermostat", "1")], False)
v2d = make("Smart Home 2.0", division=4)

print()
if failures:
    print(f"{len(failures)} failure(s): {failures}")
    sys.exit(1)
print("all ok")
