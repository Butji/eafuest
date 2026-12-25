"""Überwacht den Abruf des Postfachs."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entitaet import EafuestEntitaet
from .zentrale import EafuestEintrag, Zentrale


async def async_setup_entry(
    hass: HomeAssistant, entry: EafuestEintrag, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Sensor anlegen."""
    async_add_entities([Verbunden(entry.runtime_data)])


class Verbunden(EafuestEntitaet, BinarySensorEntity):
    """An, wenn das Einsatz-Postfach gelesen werden kann."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, zentrale: Zentrale) -> None:
        super().__init__(zentrale, "postfach")

    @property
    def is_on(self) -> bool | None:
        """None, solange kein Postfach eingerichtet ist."""
        return self._z.postfach["ok"] if self._z.postfach["aktiv"] else None
