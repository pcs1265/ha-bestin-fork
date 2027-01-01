"""Fan platform for BESTIN"""

from __future__ import annotations

from typing import Any, Optional

from homeassistant.components.fan import (
    DOMAIN as FAN_DOMAIN,
    FanEntity,
    FanEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_OFF, ATTR_STATE, WIND_SPEED
from homeassistant.core import callback, HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from .const import (
    CONF_VERSION,
    SMART_HOME_2,
    UNITE3_VERSION,
    SPEED_STR_LOW,
    NEW_FAN,
)
from .device import BestinDevice
from .hub import BestinHub


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> bool:
    """Setup fan platform."""
    hub: BestinHub = BestinHub.get_hub(hass, entry)
    hub.entity_groups[FAN_DOMAIN] = set()

    @callback
    def async_add_fan(devices=None):
        if devices is None:
            devices = hub.api.get_devices_from_domain(FAN_DOMAIN)

        entities = [
            BestinFan(device, hub) 
            for device in devices 
            if device.unique_id not in hub.entity_groups[FAN_DOMAIN]
        ]

        if entities:
            async_add_entities(entities)

    entry.async_on_unload(
        async_dispatcher_connect(
            hass, hub.async_signal_new_device(NEW_FAN), async_add_fan
        )
    )
    async_add_fan()


class BestinFan(BestinDevice, FanEntity):
    """Defined the Fan."""
    TYPE = FAN_DOMAIN

    def __init__(self, device, hub) -> None:
        """Initialize the fan."""
        super().__init__(device, hub)
        # 모든 게이트웨이가 dict state 를 보냅니다 (controller / center 는 원래
        # 부터, iparkapp 는 v1.4.6 부터 — 그 전에는 normalize_status 로 bool
        # 만 넘어와 fan 플랫폼이 통째로 깨졌습니다). isinstance 가드는 잠재적
        # 비-dict state 에 대한 cheap insurance 로 유지.
        # All gateways emit dict state for ventil now (controller / center
        # always have; iparkapp from v1.4.6 — earlier versions passed bare
        # bool from normalize_status which broke the entire fan platform).
        # Keep the isinstance guard as cheap insurance against future
        # regressions.
        self._version_exists = getattr(hub.api, CONF_VERSION, False)
        self._is_v2 = self._version_exists in (SMART_HOME_2, UNITE3_VERSION)

        self._supported_features = (
            FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
        )
        state = self._device_info.state
        if isinstance(state, dict):
            self._speed_list = state.get("speed_list")
            if self._speed_list:
                self._supported_features |= FanEntityFeature.SET_SPEED
        else:
            # iparkapp: simple on/off ventil, no speed levels / presets.
            self._speed_list = None

    @property
    def is_on(self) -> bool:
        """Return true if fan is on."""
        state = self._device_info.state
        if isinstance(state, dict):
            return state[ATTR_STATE]
        return bool(state)

    @property
    def supported_features(self) -> FanEntityFeature:
        """Flag supported features."""
        return self._supported_features

    @property
    def percentage(self) -> Optional[int]:
        """Return the current speed percentage."""
        # A stopped fan can still report its previous speed.
        if not self.is_on:
            return 0
        if not self._speed_list:
            return 100
        speed = self._device_info.state[WIND_SPEED]
        # 로컬 RS-485 는 꺼진 팬의 속도를 문자열 "off" 가 아닌 숫자 0 으로 보냅니다.
        # 목록에 없는 값이면 ValueError 대신 0 을 돌려줍니다.
        # (pjb5592 님 포크에서 찾은 문제)
        # Local RS-485 reports a stopped fan's speed as the number 0, not "off".
        # A value outside the speed list returns 0 instead of raising ValueError.
        # (Found in pjb5592's fork.)
        if speed == STATE_OFF or speed not in self._speed_list:
            return 0
        return ordered_list_item_to_percentage(self._speed_list, speed)

    @property
    def speed_count(self) -> int:
        """Return the number of speeds the fan supports."""
        return len(self._speed_list) if self._speed_list else 1

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        if percentage == 0:
            await self.enqueue_command(STATE_OFF if self._version_exists else False)
        else:
            percentage = percentage_to_ordered_list_item(self._speed_list, percentage)
            if not self._version_exists:
                # RS-485 power-on resets the speed, so apply the requested level last.
                if not self.is_on:
                    await self.enqueue_command(True)
                await self.enqueue_command(set_percentage=percentage)
                return
            # Smart Home 2.0 은 공식 앱처럼 꺼진 상태에서도 풍량을 그대로 보냅니다.
            # On Smart Home 2.0 the official app sends the speed even when off.
            if percentage == SPEED_STR_LOW and self.is_on is False and not self._is_v2:
                await self.enqueue_command(STATE_ON)
            else:
                await self.enqueue_command(set_percentage=percentage)

    async def async_turn_on(
        self,
        speed: Optional[str] = None,
        percentage: Optional[int] = None,
        preset_mode: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        """Turn on fan."""
        # Matter bridges can include the requested speed in turn_on.
        if (self._is_v2 or not self._version_exists) and percentage is not None and self._speed_list:
            await self.async_set_percentage(percentage)
            return
        await self.enqueue_command(STATE_ON if self._version_exists else True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off fan."""
        await self.enqueue_command(STATE_OFF if self._version_exists else False)
