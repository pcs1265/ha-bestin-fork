"""Climate platform for BESTIN"""

from __future__ import annotations

from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN, ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    ATTR_CURRENT_TEMPERATURE,
    ATTR_HVAC_ACTION,
    SERVICE_SET_TEMPERATURE,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    STATE_ON,
    STATE_OFF,
    ATTR_TEMPERATURE,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_VERSION, NEW_CLIMATE
from .aircon import BestinAircon
from .device import BestinDevice
from .hub import BestinHub
from .iparkapp_const import SMART_HOME_APP


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> bool:
    """Setup climate platform."""
    hub: BestinHub = BestinHub.get_hub(hass, entry)
    hub.entity_groups[CLIMATE_DOMAIN] = set()

    @callback
    def async_add_climate(devices=None):
        if devices is None:
            devices = hub.api.get_devices_from_domain(CLIMATE_DOMAIN)

        # 베스틴 3.0 의 시스템 에어컨은 따로예요. / The 3.0 system AC has its own entity.
        entities = [
            (BestinAircon if device.info.device_type == "sysaircon" else BestinClimate)(device, hub)
            for device in devices 
            if device.unique_id not in hub.entity_groups[CLIMATE_DOMAIN]
        ]

        if entities:
            async_add_entities(entities)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass, hub.async_signal_new_device(NEW_CLIMATE), async_add_climate
        )
    )
    async_add_climate()


class BestinClimate(BestinDevice, ClimateEntity):
    """Control room heating directly through the wall thermostat."""
    TYPE = CLIMATE_DOMAIN

    _attr_translation_key = "thermostat"
    # HA 2026.11 부터는 단위와 온도를 native_ 이름으로 읽습니다. 옛 이름은
    # 2027.11 에 없어지므로, 새 이름이 없는 옛 HA 에서만 옛 이름을 씁니다.
    # HA 2026.11 reads the unit and temperatures under native_ names; the old
    # names go away in 2027.11, so they are set only on older HA.
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    if not hasattr(ClimateEntity, "native_temperature_unit"):
        _attr_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, device, hub: BestinHub):
        """Initialize the climate."""
        super().__init__(device, hub)
        feats = (
            ClimateEntityFeature.TARGET_TEMPERATURE |
            ClimateEntityFeature.TURN_ON |
            ClimateEntityFeature.TURN_OFF
        )
        self._supported_features = feats
        self._hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
        self._version_exists = getattr(hub.api, CONF_VERSION, False)

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the list of supported features."""
        return self._supported_features

    @property
    def hvac_mode(self) -> HVACMode:
        return self._device_info.state[ATTR_HVAC_MODE]

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the list of available hvac operation modes."""
        return self._hvac_modes

    # TURN_ON / TURN_OFF 를 지원한다고 알리면서 아무것도 하지 않았습니다.
    # 난방 켜기와 끄기로 보냅니다 (laz- 의 포크).
    # These were advertised via TURN_ON / TURN_OFF but did nothing; they now
    # set heat or off (from laz-'s fork).
    async def async_turn_on(self) -> None:
        """Turn the entity on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        """Turn the entity off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_hvac_mode(self, hvac_mode: str) -> None:
        """Set new target hvac mode."""
        if hvac_mode not in self.hvac_modes:
            raise ValueError(f"Unsupported HVAC mode {hvac_mode}")
        
        if self._version_exists:
            state = STATE_ON if hvac_mode == HVACMode.HEAT else STATE_OFF
            temp_payload = "{}/{}".format(state, self.native_target_temperature)
            await self.enqueue_command(room=temp_payload)
        else:
            await self.enqueue_command(mode=hvac_mode == HVACMode.HEAT)

    @property
    def hvac_action(self):
        return self._device_info.state.get(ATTR_HVAC_ACTION)

    @property
    def native_current_temperature(self) -> float:
        """Return the current temperature."""
        return self._device_info.state[ATTR_CURRENT_TEMPERATURE]

    @property
    def native_target_temperature(self) -> float:
        """Return the target temperature."""
        return self._device_info.state[SERVICE_SET_TEMPERATURE]

    # 옛 HA (2026.11 이전) 는 native_ 이름을 모르므로 옛 이름으로도 줍니다.
    # Older HA (before 2026.11) has no native_ names, so give the old ones too.
    if not hasattr(ClimateEntity, "native_current_temperature"):
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    async def async_set_temperature(self, **kwargs) -> None:
        """Set new target temperature."""
        if ATTR_TEMPERATURE not in kwargs:
            raise ValueError(f"Expected attribute {ATTR_TEMPERATURE}")
        temperature = float(kwargs[ATTR_TEMPERATURE])
        
        if self._version_exists:
            temp_payload = "{}/{}/{}".format(STATE_ON, temperature, self.native_current_temperature)
            await self.enqueue_command(room=temp_payload)
        else:
            await self.enqueue_command(set_temperature=temperature)

    @property
    def max_temp(self) -> int:
        """Max tempreature (the heating controller's own limit when it has reported one)."""
        return self._heating_limit("max_temp", 40)

    @property
    def min_temp(self) -> int:
        """Min tempreature (the heating controller's own limit when it has reported one)."""
        return self._heating_limit("min_temp", 5)

    def _heating_limit(self, key: str, default: int) -> int:
        """Read a limit from the RS-485 0x81 device info.

        The controller reports it every 5 minutes; until then (and on gateways that
        never do) the old fixed 5-40 C range stands.
        """
        info = getattr(getattr(self.hub, "api", None), "heating_info", None)
        value = info.get(key) if isinstance(info, dict) else None
        return value if isinstance(value, int) and not isinstance(value, bool) else default

    @property
    def target_temperature_step(self) -> float:
        """Step temperature.

        iparkapp 게이트웨이의 클라우드 서버는 정수 setpoint 만 받습니다 (live
        probe 로 확인됨: 22.5 를 보내도 22 로 echo). 사용자에게 사용할 수 없는
        해상도를 노출하지 않도록 1.0 으로 고정합니다. RS-485/HDC 경로는 영향
        없습니다.
        The iparkapp cloud server stores integer setpoints only (verified by
        live probe — sending 22.5 echoes back as 22). Advertising 1.0 here
        keeps the HA UI honest. RS-485 / HDC paths are unaffected. The HDC API
        also has a ``version``, so ``_version_exists`` cannot tell them apart.
        """
        # 2.0 은 단지가 알려 준 단위를 따라요 (center.py thermostat_step).
        # 2.0 follows the step the complex reports (center.py thermostat_step).
        step = getattr(getattr(self.hub, "api", None), "thermostat_step", None)
        if isinstance(step, (int, float)) and not isinstance(step, bool) and step > 0:
            return float(step)
        return 1.0 if self.hub.cntr_version == SMART_HOME_APP else 0.5
