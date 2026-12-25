"""EAFüSt: nicht zeitkritische Einsätze verteilen und verfolgen."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.start import async_at_started

from . import bild_views, extern_seite, ws
from .const import CONF_SERVER, DOMAIN
from .postfach import Postfach
from .zentrale import EafuestEintrag, Zentrale

PLATTFORMEN = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Befehle und Adressen einmalig anmelden."""
    ws.anmelden(hass)
    await extern_seite.anmelden(hass)
    bild_views.anmelden(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EafuestEintrag) -> bool:
    """Zentrale starten, Postfach abrufen."""
    zentrale = Zentrale(hass, entry)
    await zentrale.laden()
    entry.runtime_data = zentrale
    await hass.config_entries.async_forward_entry_setups(entry, PLATTFORMEN)
    if entry.data.get(CONF_SERVER):
        postfach = Postfach(hass, zentrale, dict(entry.data))
        zentrale.nachlesen = postfach.abrufen
        zentrale.postfach_ende = postfach.beenden
        postfach.starten()
    # Die Geräte der Companion-App melden sich erst an, wenn HA ganz gestartet ist.
    entry.async_on_unload(async_at_started(hass, zentrale.bereit))
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    return True


async def _neu_laden(hass: HomeAssistant, entry: EafuestEintrag) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EafuestEintrag) -> bool:
    """Anhalten und den letzten Stand schreiben, bevor neu geladen wird."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATTFORMEN):
        return False
    await entry.runtime_data.beenden()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: EafuestEintrag) -> None:
    """Mit der Integration verschwinden auch alle Einsätze und Zugänge."""
    await Zentrale(hass, entry).entfernen()
