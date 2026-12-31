"""Die Seite für Kräfte ohne HA-Anmeldung.

Jede Einheit hat einen eigenen, nicht erratbaren Link und ein Passwort. Hinter
diesen Adressen gibt es nur die der Einheit zugewiesenen Einsätze, Status und
Rückmeldungen. Mit Home Assistant selbst ist die Anmeldung nicht verbunden.
"""

from __future__ import annotations

import asyncio
from http import HTTPStatus
import logging
from pathlib import Path
import re
import time
from typing import Any

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from . import monitor_seite
from .const import DOMAIN, VERSION
from .ws import zentrale
from .zentrale import Fehler, Zentrale, Zugriff

_LOGGER = logging.getLogger(__name__)

COOKIE = "eafuest"
_FEHLVERSUCHE = 5
_FEHLVERSUCHE_LINK = 40
KOPF = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data: blob:; manifest-src 'self'; worker-src 'self'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
}
_ARTEN = {
    "seite.js": "text/javascript",
    "seite.css": "text/css",
    "monitor.js": "text/javascript",
    "monitor.css": "text/css",
    "symbol.png": "image/png",
    "symbol2.png": "image/png",
    "sw.js": "text/javascript",
}
_BILDER = {"symbol.png": "icon.png", "symbol2.png": "icon@2x.png"}
# So sehen die Links aus, die die EAFüSt vergibt. Nur solche kommen in die Seite und in die App-Angaben.
_LINK = re.compile(r"[A-Za-z0-9_-]{20,64}")


class Bremse:
    """Begrenzt Anmeldeversuche je Link und Gegenstelle und je Link insgesamt."""

    def __init__(self) -> None:
        self._versuche: dict[tuple[str, str], tuple[int, float]] = {}

    def wartezeit(self, link: str, adresse: str) -> int:
        """Sekunden, bis wieder ein Versuch erlaubt ist."""
        jetzt = time.monotonic()
        rest = 0.0
        for schluessel, erlaubt in (((link, adresse), _FEHLVERSUCHE), ((link, "*"), _FEHLVERSUCHE_LINK)):
            anzahl, zuletzt = self._versuche.get(schluessel, (0, 0.0))
            if anzahl >= erlaubt:
                sperre = min(60 * 2 ** (anzahl - erlaubt), 900)
                rest = max(rest, zuletzt + sperre - jetzt)
        return max(0, round(rest + 0.49)) if rest > 0 else 0

    def fehler(self, link: str, adresse: str) -> None:
        """Falsches Passwort zählen."""
        jetzt = time.monotonic()
        self._versuche = {k: v for k, v in self._versuche.items() if jetzt - v[1] < 3600}
        if len(self._versuche) > 2000:
            self._versuche = {k: v for k, v in self._versuche.items() if k[1] == "*"}
        for schluessel in ((link, adresse), (link, "*")):
            self._versuche[schluessel] = (self._versuche.get(schluessel, (0, 0.0))[0] + 1, jetzt)

    def erfolg(self, link: str, adresse: str) -> None:
        """Richtiges Passwort setzt die Zählung der Gegenstelle zurück."""
        self._versuche.pop((link, adresse), None)


def _dateien() -> dict[str, bytes]:
    ordner = Path(__file__).parent / "extern"
    aus = {
        name: (ordner / name).read_bytes()
        for name in ("seite.html", "monitor.html", *_ARTEN)
        if name not in _BILDER
    }
    for name, datei in _BILDER.items():
        aus[name] = (Path(__file__).parent / "brand" / datei).read_bytes()
    return aus


class SeiteView(HomeAssistantView):
    """Die leere Seite. Sie enthält keine Daten, nur den Verweis auf die App-Angaben zum eigenen Link."""

    url = f"/{DOMAIN}/{{link}}"
    name = f"{DOMAIN}:seite"
    requires_auth = False

    def __init__(self, dateien: dict[str, bytes]) -> None:
        self._seite = dateien["seite.html"].replace(b"__VERSION__", VERSION.encode())

    async def get(self, request: web.Request, link: str) -> web.Response:
        """Seite ausliefern."""
        app = (
            f'<link rel="manifest" href="/{DOMAIN}/{link}/app.webmanifest">'.encode()
            if _LINK.fullmatch(link)
            else b""
        )
        return web.Response(
            body=self._seite.replace(b"__APP__", app), content_type="text/html", charset="utf-8", headers=KOPF
        )


class AppView(HomeAssistantView):
    """Angaben, mit denen sich die Seite auf den Startbildschirm legen lässt.

    Das iPhone liefert Benachrichtigungen nur an Seiten, die so abgelegt sind. Die Antwort
    ist für jeden Link gleich aufgebaut und verrät nicht, ob es ihn gibt.
    """

    url = f"/{DOMAIN}/{{link}}/app.webmanifest"
    name = f"{DOMAIN}:app"
    requires_auth = False

    async def get(self, request: web.Request, link: str) -> web.Response:
        """App-Angaben ausliefern."""
        if not _LINK.fullmatch(link):
            raise web.HTTPNotFound
        start = f"/{DOMAIN}/{link}"
        return web.json_response(
            {
                "name": "EAFüSt Einsätze",
                "short_name": "EAFüSt",
                "lang": "de",
                "id": start,
                "start_url": start,
                "scope": start,
                "display": "standalone",
                "background_color": "#111317",
                "theme_color": "#111317",
                "icons": [
                    {"src": f"/{DOMAIN}-datei/symbol.png", "sizes": "256x256", "type": "image/png"},
                    {"src": f"/{DOMAIN}-datei/symbol2.png", "sizes": "512x512", "type": "image/png"},
                ],
            },
            content_type="application/manifest+json",
            headers=KOPF,
        )


class DateiView(HomeAssistantView):
    """Programm und Aussehen der Seite."""

    url = f"/{DOMAIN}-datei/{{name}}"
    name = f"{DOMAIN}:datei"
    requires_auth = False

    def __init__(self, dateien: dict[str, bytes]) -> None:
        self._dateien = dateien

    async def get(self, request: web.Request, name: str) -> web.Response:
        """Datei ausliefern."""
        if name not in _ARTEN:
            raise web.HTTPNotFound
        kopf = {**KOPF, "Cache-Control": "public, max-age=3600"}
        if name == "sw.js":
            # Der Service Worker zeigt die Benachrichtigungen. Er liegt hier, gilt aber für die Seite des Links.
            kopf |= {"Cache-Control": "no-cache", "Service-Worker-Allowed": f"/{DOMAIN}/"}
        return web.Response(body=self._dateien[name], content_type=_ARTEN[name], headers=kopf)


class ApiView(HomeAssistantView):
    """Anmelden, Daten holen, melden."""

    url = f"/api/{DOMAIN}/{{link}}/{{aktion}}"
    name = f"api:{DOMAIN}:extern"
    requires_auth = False
    cors_allowed = False

    def __init__(self) -> None:
        self._bremse = Bremse()

    @staticmethod
    def _antwort(inhalt: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> web.Response:
        return web.json_response(inhalt, status=status, headers=KOPF)

    async def post(self, request: web.Request, link: str, aktion: str) -> web.Response:
        """Alle Aufrufe der Seite."""
        # Nur JSON: Damit kann keine fremde Seite ein Formular hierher schicken.
        if request.content_type != "application/json" or (request.content_length or 0) > 16384:
            return self._antwort({"fehler": "Anfrage nicht lesbar"}, HTTPStatus.BAD_REQUEST)
        try:
            daten = await request.json()
        except ValueError:
            daten = None
        if not isinstance(daten, dict):
            return self._antwort({"fehler": "Anfrage nicht lesbar"}, HTTPStatus.BAD_REQUEST)

        if (z := zentrale(request.app[KEY_HASS])) is None:
            return self._antwort(
                {"fehler": "Die EAFüSt ist gerade nicht erreichbar"}, HTTPStatus.SERVICE_UNAVAILABLE
            )
        wer = z.zugriff(link) if len(link) < 100 else None
        if wer is None:
            await asyncio.sleep(0.5)
            return self._antwort(
                {
                    "fehler": "Dieser Link ist nicht (mehr) gültig. Bitte bei der EAFüSt nachfragen.",
                    "link": False,
                },
                HTTPStatus.NOT_FOUND,
            )
        if aktion == "anmelden":
            return await self._anmelden(request, z, wer, link, daten)
        schluessel = request.cookies.get(COOKIE)
        if not z.sitzung_pruefen(wer, schluessel):
            return self._antwort({"fehler": "Bitte anmelden", "anmelden": True}, HTTPStatus.UNAUTHORIZED)
        if aktion == "daten":
            stand = z.fuer_extern(wer)
            if daten.get("summe") == stand["summe"]:
                return self._antwort({"unveraendert": True})
            return self._antwort(stand)
        # Benachrichtigungen aufs Handy ein- und ausschalten, auch über Nur-Lese-Links.
        if aktion == "push_an":
            try:
                z.push_an(wer, daten.get("abo"))
            except Fehler as err:
                return self._antwort({"fehler": str(err)}, HTTPStatus.CONFLICT)
            return self._antwort({"ok": True})
        if aktion == "push_aus":
            z.push_aus(wer, str(daten.get("endpunkt"))[:1000])
            return self._antwort({"ok": True})
        if aktion in ("melden", "bild_loeschen") and wer.lesen:
            return self._antwort({"fehler": "Über diesen Link lässt sich nichts melden"}, HTTPStatus.CONFLICT)
        if aktion == "melden":
            return self._melden(z, wer, daten)
        if aktion == "bild_loeschen":
            try:
                await z.bild_loeschen(
                    str(daten.get("einsatz"))[:64],
                    str(daten.get("bild"))[:64],
                    f"{wer.einheit['name']} (extern)",
                    einheit=wer.einheit["id"],
                )
            except Fehler as err:
                return self._antwort({"fehler": str(err)}, HTTPStatus.CONFLICT)
            return self._antwort(z.fuer_extern(wer))
        if aktion == "abmelden":
            z.sitzung_beenden(schluessel)
            antwort = self._antwort({"ok": True})
            antwort.del_cookie(COOKIE, path=f"/api/{DOMAIN}/{link}")
            return antwort
        return self._antwort({"fehler": "Unbekannt"}, HTTPStatus.NOT_FOUND)

    async def _anmelden(
        self, request: web.Request, z: Zentrale, wer: Zugriff, link: str, daten: dict[str, Any]
    ) -> web.Response:
        adresse = request.remote or "?"
        if warten := self._bremse.wartezeit(link, adresse):
            minuten = f"{warten} Sekunden" if warten < 90 else f"{round(warten / 60)} Minuten"
            return self._antwort(
                {"fehler": f"Zu viele Versuche. Bitte {minuten} warten."}, HTTPStatus.TOO_MANY_REQUESTS
            )
        passwort = daten.get("passwort")
        # Schon vor der Prüfung zählen, sonst ließe sich gleichzeitig beliebig oft raten.
        self._bremse.fehler(link, adresse)
        if not isinstance(passwort, str) or not await z.passwort_stimmt(wer, passwort):
            _LOGGER.warning(
                "Falsches Passwort auf der externen Seite „%s“ von %s", wer.einheit["name"], adresse
            )
            return self._antwort({"fehler": "Das Passwort stimmt nicht"}, HTTPStatus.FORBIDDEN)
        self._bremse.erfolg(link, adresse)
        antwort = self._antwort({"ok": True})
        antwort.set_cookie(
            COOKIE,
            z.sitzung_beginnen(wer),
            path=f"/api/{DOMAIN}/{link}",
            max_age=72 * 3600,
            httponly=True,
            samesite="Strict",
            secure=request.secure or request.headers.get("X-Forwarded-Proto") == "https",
        )
        return antwort

    def _melden(self, z: Zentrale, wer: Zugriff, daten: dict[str, Any]) -> web.Response:
        einheit = wer.einheit

        def text(name: str, laenge: int) -> str | None:
            wert = daten.get(name)
            return wert[:laenge] if isinstance(wert, str) and wert else None

        status = daten.get("status")
        if status is not None and (type(status) is not int or not 0 <= status <= 6):
            return self._antwort({"fehler": "Diesen Status gibt es nicht"}, HTTPStatus.BAD_REQUEST)
        antwort = daten.get("antwort")
        if antwort is not None and antwort not in ("ja", "nein"):
            return self._antwort({"fehler": "Diese Antwort gibt es nicht"}, HTTPStatus.BAD_REQUEST)
        try:
            z.melden(
                einheit["id"],
                f"{einheit['name']} (extern)",
                einsatz=text("einsatz", 64),
                status=status,
                fertig=daten.get("fertig") is True,
                text=text("text", 1000),
                zeit=text("zeit", 40),
                kennung=text("kennung", 64),
                antwort=antwort,
                nur_zugewiesen=True,
            )
        except Fehler as err:
            return self._antwort({"fehler": str(err)}, HTTPStatus.CONFLICT)
        return self._antwort(z.fuer_extern(wer))


async def anmelden(hass: HomeAssistant) -> None:
    """Adressen einmalig anmelden."""
    dateien = await hass.async_add_executor_job(_dateien)
    hass.http.register_view(SeiteView(dateien))
    hass.http.register_view(AppView())
    hass.http.register_view(DateiView(dateien))
    hass.http.register_view(ApiView())
    monitor_seite.anmelden(hass, dateien)
