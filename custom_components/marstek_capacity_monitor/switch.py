"""The switch "Connect to EMS" (2.0.0): off by default, one for the whole installation.

It is set up by the first real battery (see ``ems.owner_id``), on a device of its own, and only shows and changes the setting of the hub; the hub keeps it. Turning it on or off reloads the
batteries, so the shared sensors come or go with it (and the switch comes back with its new state).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .ems import EmsHub, get_hub, owner_id

SWITCH_ENTITY_ID = f"switch.{DOMAIN}_ems_aansluiten"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Any,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    hub = get_hub(hass)
    if hub is not None and entry.entry_id == owner_id(hass.config_entries.async_entries(DOMAIN)):
        async_add_entities([EmsSwitch(hub, entry)])


class EmsSwitch(SwitchEntity):
    """Connect to EMS. The state is the setting of the hub; no state of its own."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "ems_aansluiten"
    _attr_icon = "mdi:lan-connect"

    def __init__(self, hub: EmsHub, entry: Any) -> None:
        self._hub = hub
        self._attr_unique_id = "ems_aansluiten"
        self.entity_id = SWITCH_ENTITY_ID
        # A device of its own (not of one battery), so the name has no battery in it: "Capacity Monitor Aansluiten op EMS". The entity id stays as it was.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "ems")},
            name="Capacity Monitor",
            manufacturer="Marstek Capacity Monitor",
            model="EMS connection",
        )

    async def async_added_to_hass(self) -> None:
        # What the hub found changes now and then: the card next to the monitor shows it
        self.async_on_remove(self._hub.add_listener(self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        return self._hub.aan

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """For the card: what was found (another app or shared data) and whether the question was answered."""
        f = self._hub.gevonden
        return {"gevonden": bool(f.get("gevonden")), "apps": list(f.get("apps") or []), "ems_namen": int(f.get("ems_namen") or 0), "gevraagd": self._hub.gevraagd}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._hub.async_set(aan=True, gevraagd=True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._hub.async_set(aan=False, gevraagd=True)
        self.async_write_ha_state()
