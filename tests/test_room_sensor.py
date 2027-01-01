"""Test direct iPark heating commands."""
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

pkg = types.ModuleType("bst")
pkg.__path__ = [REPO]
sys.modules["bst"] = pkg
const = types.ModuleType("bst.const")
const.LOGGER = logging.getLogger("test")
sys.modules["bst.const"] = const

failures = []


def check(name, got, want):
    ok = got == want
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got={got!r} want={want!r}")
    if not ok:
        failures.append(name)


# --- iparkapp: sensor state parsing -----------------------------------------
class _Permissive:
    def __getattr__(self, name):
        return _Permissive()

    def __call__(self, *a, **kw):
        return _Permissive()

    def __iter__(self):
        return iter(())


def _fake(name):
    mod = types.ModuleType(name)
    mod.__getattr__ = lambda attr: _Permissive()
    sys.modules[name] = mod
    return mod


for _name in (
    "aiohttp",
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.climate",
    "homeassistant.components.climate.const",
    "homeassistant.components.fan",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.event",
):
    _fake(_name)
sys.modules["homeassistant.const"].ATTR_UNIT_OF_MEASUREMENT = "unit_of_measurement"
sys.modules["homeassistant.const"].UnitOfTemperature = types.SimpleNamespace(
    FAHRENHEIT="°F", CELSIUS="°C"
)
sys.modules["homeassistant.core"].callback = lambda func: func
_cc = sys.modules["homeassistant.components.climate.const"]
_cc.ATTR_HVAC_MODE = "hvac_mode"
_cc.HVACMode = types.SimpleNamespace(OFF="off", HEAT="heat")
_cc.SERVICE_SET_TEMPERATURE = "set_temperature"
for _name in ("bst.notify", "bst.errors"):
    _fake(_name)
const.__getattr__ = lambda attr: _Permissive()   # rest of bst.const

_spec = importlib.util.spec_from_file_location(
    "bst.iparkapp_const", f"{REPO}/iparkapp_const.py"
)
ipc = importlib.util.module_from_spec(_spec)
sys.modules["bst.iparkapp_const"] = ipc
_spec.loader.exec_module(ipc)

spec = importlib.util.spec_from_file_location("bst.iparkapp", f"{REPO}/iparkapp.py")
ip = importlib.util.module_from_spec(spec)
sys.modules["bst.iparkapp"] = ip
spec.loader.exec_module(ip)


class _Api:
    def __init__(self):
        self.sent, self.optimistic = [], []

    def _wake_thermostat_poll(self, room):
        pass

    def _snapshot_state(self, uid):
        return None

    def _check_accepted(self, *a):
        pass

    def _optimistic_temper_state(self, room, **fields):
        self.optimistic.append(fields)

    async def send_temper_raw_command(self, room, ctrl):
        self.sent.append(ctrl)
        return True


async def direct_controls():
    api = _Api()
    for command in ("off/22", "on/21"):
        await ip.BestinIparkAppAPI.enqueue_command(api, "bestin_temper_2", None, room=command)
    check("direct heating commands", api.sent, ["off/22", "on/21"])
    await ip.BestinIparkAppAPI.enqueue_command(api, "bestin_temper_2", None, preset_mode="eco")
    check("legacy presets ignored", api.sent, ["off/22", "on/21"])


asyncio.run(direct_controls())


async def plain_heat_goes_to_wallpad():
    api = _Api()
    await ip.BestinIparkAppAPI.enqueue_command(api, "bestin_temper_2", None, room="on/22")
    check("no preset: heat goes to the wallpad", api.sent, ["on/22"])


asyncio.run(plain_heat_goes_to_wallpad())


print()
print("FAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)
