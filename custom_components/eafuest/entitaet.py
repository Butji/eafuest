"""Gemeinsames der Entitäten."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME, SIGNAL, VERSION
from .zentrale import Zentrale


class EafuestEntitaet(Entity):
    """Aktualisiert sich bei jeder Änderung."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, zentrale: Zentrale, schluessel: str) -> None:
        self._z = zentrale
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{DOMAIN}_{schluessel}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, DOMAIN)}, name=NAME, sw_version=VERSION, entry_type=DeviceEntryType.SERVICE
        )

    async def async_added_to_hass(self) -> None:
        """Änderungen abonnieren."""
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL, self._neu))

    @callback
    def _neu(self) -> None:
        self.async_write_ha_state()
