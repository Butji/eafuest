"""Zahlen für Automationen und Dashboards."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entitaet import EafuestEntitaet
from .zentrale import EafuestEintrag, Zentrale

_SENSOREN = {
    "neue_einsaetze": ("neu",),
    "laufende_einsaetze": ("zugewiesen", "anfahrt", "vor_ort"),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: EafuestEintrag, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Sensoren anlegen."""
    async_add_entities(Anzahl(entry.runtime_data, k, s) for k, s in _SENSOREN.items())


class Anzahl(EafuestEntitaet, SensorEntity):
    """Anzahl Einsätze in bestimmten Ständen."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, zentrale: Zentrale, schluessel: str, staende: tuple[str, ...]) -> None:
        super().__init__(zentrale, schluessel)
        self._staende = staende

    @property
    def native_value(self) -> int:
        """Anzahl."""
        return self._z.zahl(*self._staende)
