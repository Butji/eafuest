"""Was nur im eigenen Netz erreichbar sein darf."""

from __future__ import annotations

from ipaddress import ip_address, ip_network

from aiohttp import web
from yarl import URL

from homeassistant.components.http import KEY_HASS
from homeassistant.components.network import async_get_source_ip
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.util.network import is_local, is_loopback, is_private

# Jeder Umweg über einen Proxy (Tailscale Funnel und Serve, Fernzugriff) setzt solche Köpfe.
_UMWEG = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "Forwarded", "X-Real-IP")
# „Access Control“ nimmt alle Anfragen im eigenen Netz an und reicht sie auf demselben Gerät weiter.
_VORGESCHALTET = "ha_rbac"
# Private Adressen, die trotzdem nicht das Netz im Gerätehaus sind
_TAILSCALE = ip_network("fd7a:115c:a1e0::/48")
_DOCKER = ip_network("172.30.32.0/23")


def _im_haus(adresse: str) -> bool:
    """Eine Adresse aus dem eigenen Netz, also weder dieses Gerät selbst noch Tailscale."""
    try:
        ip = ip_address(adresse)
    except ValueError:
        return False
    return is_private(ip) and ip not in _TAILSCALE and ip not in _DOCKER


def _weitergereicht(request: web.Request) -> bool:
    """Ob „Access Control“ die Anfrage eines Geräts aus dem eigenen Netz weiterreicht.

    Es trägt genau eine Adresse ein: die des Geräts, das bei ihm anfragt. Kommt die Anfrage
    von weiter her, verrät sie sich: Der Funnel trägt die Adresse aus dem Internet und den
    Namen des Tailscale-Netzes ein, ein weiterer Proxy davor eine zweite Adresse oder seinen Namen.
    """
    config = request.app[KEY_HASS].config
    if _VORGESCHALTET not in config.components:
        return False
    eigen = URL(config.internal_url or "").host
    k = request.headers
    if "Forwarded" in k or "X-Real-IP" in k or k.getall("X-Forwarded-Proto", []) != ["http"]:
        return False
    von, ziel = k.getall("X-Forwarded-For", []), k.getall("X-Forwarded-Host", [])
    if len(von) != 1 or len(ziel) != 1:
        return False
    peer = request.transport.get_extra_info("peername") if request.transport else None
    try:
        return (
            peer is not None
            and is_loopback(ip_address(peer[0]))
            and _im_haus(von[0].strip())
            and ((host := URL(f"http://{ziel[0]}").host or "") == eigen or _im_haus(host))
        )
    except ValueError:
        return False


def ist_lokal(request: web.Request) -> bool:
    """Nur Aufrufe von Geräten im eigenen Netz, nie über Funnel, Serve oder Fernzugriff."""
    if any(k.lower().startswith("tailscale-") for k in request.headers):
        return False
    if any(k in request.headers for k in _UMWEG):
        return _weitergereicht(request)
    try:
        ip = ip_address(request.remote or "")
    except ValueError:
        return False
    return is_local(ip) and ip not in _TAILSCALE


def _nur_auf_diesem_geraet(hass: HomeAssistant) -> bool:
    """Ob Home Assistant selbst nur auf 127.0.0.1 lauscht und etwas anderes davor sitzt."""
    lauscht = getattr(hass.http, "server_host", None) or []
    try:
        return bool(lauscht) and all(is_loopback(ip_address(h)) for h in lauscht)
    except ValueError:
        return False


def _erreichbar(url: URL) -> bool:
    """Eine Adresse, mit der andere Geräte etwas anfangen können. Namen gelten als brauchbar."""
    try:
        ip = ip_address(url.host or "")
    except ValueError:
        return bool(url.host) and url.host != "localhost"
    return not is_loopback(ip) and ip not in _DOCKER


async def lokale_adresse(hass: HomeAssistant) -> str:
    """Adresse von Home Assistant im eigenen Netz, wie andere Geräte sie erreichen.

    Die beim Start gemerkte Adresse taugt dafür nicht: Startet Home Assistant, bevor das
    Netz da ist, steht dort die interne Adresse von Docker. Deshalb wird jetzt nachgesehen.
    """
    api = hass.config.api
    davor = _nur_auf_diesem_geraet(hass)
    intern = URL(hass.config.internal_url) if hass.config.internal_url else None
    if davor and intern and _erreichbar(intern):
        return str(intern.origin())
    try:
        ip = await async_get_source_ip(hass)
    except HomeAssistantError:
        ip = ""
    if _im_haus(ip) and api is not None and not api.use_ssl:
        # Sitzt etwas davor, zählt dessen Port. „Access Control“ trägt ihn als interne Adresse ein.
        port = (intern.port if intern else None) or 80 if davor else api.port
        return str(URL.build(scheme="http", host=ip, port=port))
    try:
        url = URL(get_url(hass, allow_external=False, allow_cloud=False))
    except NoURLAvailableError:
        url = None
    if url is None or not _erreichbar(url):
        raise HomeAssistantError(
            "Home Assistant kennt seine Adresse im eigenen Netz nicht. "
            "Bitte unter Einstellungen > System > Netzwerk die Adresse für das lokale Netzwerk eintragen."
        )
    return str(url.origin())
