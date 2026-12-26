"""Seiten, die es nur im eigenen Netz gibt: Alarmmonitor-Ansicht und Ton der Durchsage."""

from __future__ import annotations

import hmac
from http import HTTPStatus

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN, VERSION
from .netz import ist_lokal
from .ws import zentrale
from .zentrale import Zentrale

_KOPF = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
        "worker-src blob:; child-src blob:; img-src 'self' data: blob:; base-uri 'none'; form-action 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
}


def _zentrale(request: web.Request, token: str) -> Zentrale | None:
    z = zentrale(request.app[KEY_HASS])
    if (
        z is None
        or not ist_lokal(request)
        or not hmac.compare_digest(z.monitor.token.encode(), token.encode())
    ):
        return None
    return z


class MonitorView(HomeAssistantView):
    """Seite ohne Daten."""

    url = f"/{DOMAIN}-monitor/{{token}}"
    name = f"{DOMAIN}:monitor"
    requires_auth = False
    cors_allowed = False

    def __init__(self, seite: bytes) -> None:
        self._seite = seite.replace(b"__VERSION__", VERSION.encode())

    async def get(self, request: web.Request, token: str) -> web.Response:
        """Seite ausliefern, außerhalb des eigenen Netzes gibt es sie nicht."""
        if not ist_lokal(request):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=self._seite, content_type="text/html", charset="utf-8", headers=_KOPF)


class MonitorDatenView(HomeAssistantView):
    """Daten der Seite, wird alle zwei Sekunden gefragt."""

    url = f"/api/{DOMAIN}_monitor/{{token}}"
    name = f"api:{DOMAIN}:monitor"
    requires_auth = False
    cors_allowed = False

    async def get(self, request: web.Request, token: str) -> web.Response:
        """Stand ausliefern."""
        if (z := _zentrale(request, token)) is None:
            return web.json_response({"fehler": "ungültig"}, status=HTTPStatus.NOT_FOUND, headers=_KOPF)
        if request.query.get("pc"):
            z.monitor.gesehen()
        d = z.monitor.daten()
        if request.query.get("summe") == d["summe"]:
            d = {"unveraendert": True, "jetzt": d["jetzt"]}
        return web.json_response(d, headers=_KOPF)


class AnsageView(HomeAssistantView):
    """Tondatei für den Lautsprecher, nur wenige Minuten abrufbar."""

    url = f"/api/{DOMAIN}_ansage/{{name}}.wav"
    name = f"api:{DOMAIN}:ansage"
    requires_auth = False
    cors_allowed = False

    async def get(self, request: web.Request, name: str) -> web.Response:
        """Ton ausliefern."""
        z = zentrale(request.app[KEY_HASS])
        ton = z.durchsage.ton(name) if z and ist_lokal(request) else None
        if ton is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=ton, content_type="audio/wav", headers={"Cache-Control": "no-store"})


def anmelden(hass: HomeAssistant, dateien: dict[str, bytes]) -> None:
    """Adressen einmalig anmelden."""
    hass.http.register_view(MonitorView(dateien["monitor.html"]))
    hass.http.register_view(MonitorDatenView())
    hass.http.register_view(AnsageView())
