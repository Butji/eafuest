"""Was nur im eigenen Netz erreichbar sein darf."""

from __future__ import annotations

from ipaddress import ip_address

from aiohttp import web

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.util.network import is_local

# Jeder Umweg über einen Proxy (Tailscale Funnel und Serve, Fernzugriff) setzt solche Köpfe.
_UMWEG = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-IP")


def ist_lokal(request: web.Request) -> bool:
    """Nur direkte Aufrufe von privaten Adressen, nie über einen Proxy."""
    if any(k in request.headers for k in _UMWEG) or any(
        k.lower().startswith("tailscale-") for k in request.headers
    ):
        return False
    try:
        return is_local(ip_address(request.remote or ""))
    except ValueError:
        return False


def lokale_adresse(hass: HomeAssistant) -> str:
    """Adresse von Home Assistant im eigenen Netz, mit dem Port, auf dem es wirklich läuft."""
    api = hass.config.api
    if api is not None and not api.use_ssl and api.local_ip not in ("", "0.0.0.0", "127.0.0.1"):
        return f"http://{api.local_ip}" + ("" if api.port == 80 else f":{api.port}")
    try:
        return get_url(hass, allow_external=False, allow_cloud=False).rstrip("/")
    except NoURLAvailableError as err:
        raise HomeAssistantError("Für Home Assistant ist keine interne Adresse eingetragen") from err
