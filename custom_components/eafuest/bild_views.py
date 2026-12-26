"""Bilder hochladen und abrufen: für angemeldete HA-Benutzer und für Links."""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from .bilder import MAX_DATEI
from .const import ART_BF, ART_EXTERN, DOMAIN
from .extern_seite import COOKIE, KOPF
from .ws import zentrale
from .zentrale import Fehler, Zentrale, Zugriff

_ARTEN = {"image/jpeg", "image/png", "image/webp"}
_BILD_KOPF = {
    "Cache-Control": "private, max-age=86400",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'",
    "Referrer-Policy": "no-referrer",
}


def _fehler(text: str, status: HTTPStatus) -> web.Response:
    return web.json_response({"fehler": text}, status=status, headers=KOPF)


async def _daten(request: web.Request) -> bytes | web.Response:
    if request.content_type not in _ARTEN:
        return _fehler("Nur Bilder sind erlaubt", HTTPStatus.BAD_REQUEST)
    if (request.content_length or 0) > MAX_DATEI:
        return _fehler("Das Bild ist zu groß", HTTPStatus.BAD_REQUEST)
    try:
        return await request.read()
    except web.HTTPRequestEntityTooLarge:
        return _fehler("Das Bild ist zu groß", HTTPStatus.BAD_REQUEST)


async def _aufnehmen(
    request: web.Request, z: Zentrale, einsatz: str, von: str, einheit: str | None, extern: bool
) -> web.Response | dict[str, Any]:
    daten = await _daten(request)
    if isinstance(daten, web.Response):
        return daten
    try:
        return await z.bild_aufnehmen(
            einsatz[:64],
            daten,
            von,
            einheit=einheit,
            zeit=request.query.get("zeit", "")[:40] or None,
            kennung=request.query.get("kennung", "")[:64] or None,
            extern=extern,
        )
    except Fehler as err:
        return _fehler(str(err), HTTPStatus.CONFLICT)


async def _ausliefern(z: Zentrale, einsatz: str, bild: str, groesse: str) -> web.StreamResponse:
    pfad = z.bilder.pfad(einsatz, bild, groesse)
    if pfad is None or not await z.hass.async_add_executor_job(pfad.is_file):
        return _fehler("Dieses Bild gibt es nicht mehr", HTTPStatus.NOT_FOUND)
    return web.FileResponse(pfad, headers={**_BILD_KOPF, "Content-Type": "image/jpeg"})


class HaHochladenView(HomeAssistantView):
    """Hochladen von Tablet und EAFüSt."""

    url = f"/api/{DOMAIN}_bild/{{einsatz}}"
    name = f"api:{DOMAIN}:bild_hochladen"

    async def post(self, request: web.Request, einsatz: str) -> web.Response:
        """Bild zu einem Einsatz ablegen."""
        if (z := zentrale(request.app[KEY_HASS])) is None:
            return _fehler("Die EAFüSt-Integration läuft gerade nicht", HTTPStatus.SERVICE_UNAVAILABLE)
        benutzer = request["hass_user"]
        einheit = request.query.get("einheit") or None
        if not z.ist_dispo(benutzer):
            wer = z.einheit_oder_nichts(einheit or "")
            if wer is None or wer["art"] in (ART_BF, ART_EXTERN):
                return _fehler("Bilder ohne Einheit legt nur die EAFüSt ab", HTTPStatus.FORBIDDEN)
        antwort = await _aufnehmen(request, z, einsatz, benutzer.name or "HA", einheit, False)
        return antwort if isinstance(antwort, web.Response) else self.json(antwort)


class HaBildView(HomeAssistantView):
    """Bild für angemeldete HA-Benutzer."""

    url = f"/api/{DOMAIN}_bild/{{einsatz}}/{{bild}}/{{groesse}}"
    name = f"api:{DOMAIN}:bild"

    async def get(self, request: web.Request, einsatz: str, bild: str, groesse: str) -> web.StreamResponse:
        """Bild ausliefern."""
        if (z := zentrale(request.app[KEY_HASS])) is None:
            return _fehler("Die EAFüSt-Integration läuft gerade nicht", HTTPStatus.SERVICE_UNAVAILABLE)
        return await _ausliefern(z, einsatz, bild, groesse)


def _angemeldet(request: web.Request, link: str) -> tuple[Zentrale, Zugriff] | None:
    z = zentrale(request.app[KEY_HASS])
    wer = z.zugriff(link) if z and len(link) < 100 else None
    if z is None or wer is None or not z.sitzung_pruefen(wer, request.cookies.get(COOKIE)):
        return None
    return z, wer


class ExternHochladenView(HomeAssistantView):
    """Hochladen über den Link einer Einheit."""

    url = f"/api/{DOMAIN}/{{link}}/bild/{{einsatz}}"
    name = f"api:{DOMAIN}:extern_hochladen"
    requires_auth = False
    cors_allowed = False

    async def post(self, request: web.Request, link: str, einsatz: str) -> web.Response:
        """Bild zu einem zugewiesenen Einsatz ablegen."""
        # Den eigenen Kopf kann keine fremde Seite mitschicken.
        if request.headers.get("X-EAFueSt") != "1":
            return _fehler("Anfrage nicht lesbar", HTTPStatus.BAD_REQUEST)
        if (da := _angemeldet(request, link)) is None:
            return web.json_response(
                {"fehler": "Bitte anmelden", "anmelden": True}, status=HTTPStatus.UNAUTHORIZED, headers=KOPF
            )
        z, wer = da
        if wer.lesen:
            return _fehler("Über diesen Link lassen sich keine Bilder hochladen", HTTPStatus.CONFLICT)
        einheit = wer.einheit
        antwort = await _aufnehmen(request, z, einsatz, f"{einheit['name']} (extern)", einheit["id"], True)
        if isinstance(antwort, web.Response):
            return antwort
        return web.json_response(z.fuer_extern(wer), headers=KOPF)


class ExternBildView(HomeAssistantView):
    """Eigene Bilder einer Einheit über ihren Link."""

    url = f"/api/{DOMAIN}/{{link}}/bild/{{einsatz}}/{{bild}}/{{groesse}}"
    name = f"api:{DOMAIN}:extern_bild"
    requires_auth = False
    cors_allowed = False

    async def get(
        self, request: web.Request, link: str, einsatz: str, bild: str, groesse: str
    ) -> web.StreamResponse:
        """Bild ausliefern, wenn die Einheit es selbst aufgenommen hat."""
        if (da := _angemeldet(request, link)) is None:
            return _fehler("Bitte anmelden", HTTPStatus.UNAUTHORIZED)
        z, wer = da
        if not z.eigenes_bild(einsatz, bild, wer.einheit["id"]):
            return _fehler("Dieses Bild gibt es nicht mehr", HTTPStatus.NOT_FOUND)
        return await _ausliefern(z, einsatz, bild, groesse)


def anmelden(hass: HomeAssistant) -> None:
    """Adressen einmalig anmelden."""
    for view in (HaHochladenView, HaBildView, ExternHochladenView, ExternBildView):
        hass.http.register_view(view())
