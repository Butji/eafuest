"""Adresse zu Koordinaten und zurück, über den freien Dienst Photon (OpenStreetMap)."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
import logging
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.location import distance

from .const import DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)

DIENST = "https://photon.komoot.io"
UMKREIS = 40_000  # Meter; weiter entfernte Treffer stehen hinten
_GENAU = {"house": "haus", "street": "strasse"}


def lies_treffer(merkmal: dict[str, Any], orte: Iterable[str] = ()) -> dict[str, Any] | None:
    """Ein Ergebnis von Photon als „Straße 1, 95119 Ort“ mit Koordinaten."""
    e = merkmal.get("properties") or {}
    try:
        lon, lat = (round(float(x), 6) for x in merkmal["geometry"]["coordinates"][:2])
    except KeyError, TypeError, ValueError:
        return None
    ort = e.get("city") or e.get("locality") or e.get("district") or e.get("county") or ""
    # Wie in den Protokollen steht bei den Außenorten der Ortsteil statt der Stadt.
    bekannt = {o.casefold() for o in orte}
    for teil in (e.get("district"), e.get("locality")):
        if teil and teil.casefold() in bekannt:
            ort = teil
    strasse, name = e.get("street") or "", e.get("name") or ""
    if e.get("type") == "street" and name:
        strasse, name = name, ""
    if e.get("type") in ("city", "district", "locality") and name:
        ort, name = name, ""
    vorn = " ".join(t for t in (strasse, e.get("housenumber")) if t)
    if name and name != vorn:
        vorn = vorn or name
    else:
        name = ""
    adresse = ", ".join(t for t in (vorn, " ".join(x for x in (e.get("postcode"), ort) if x)) if t)
    if not adresse:
        return None
    return {
        "adresse": adresse,
        "name": name if name != vorn else "",
        "lat": lat,
        "lon": lon,
        "art": "haus" if e.get("housenumber") else _GENAU.get(e.get("type", ""), "ort"),
        "plz": e.get("postcode") or "",
        "orte": [x for x in (e.get("city"), e.get("district"), e.get("locality")) if x],
    }


class Adressen:
    """Fragt den Dienst und merkt sich die letzten Antworten."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._merker: OrderedDict[tuple[Any, ...], list[dict[str, Any]]] = OrderedDict()

    async def _hole(self, pfad: str, **fragen: Any) -> list[dict[str, Any]]:
        schluessel = (pfad, *sorted(fragen.items()))
        if (da := self._merker.get(schluessel)) is not None:
            self._merker.move_to_end(schluessel)
            return da
        try:
            async with async_get_clientsession(self.hass).get(
                f"{DIENST}/{pfad}",
                params={**fragen, "lang": "de"},
                headers={"User-Agent": f"{DOMAIN}/{VERSION} (Home Assistant)"},
                timeout=ClientTimeout(total=6),
            ) as r:
                r.raise_for_status()
                treffer = (await r.json(content_type=None)).get("features") or []
        except (ClientError, TimeoutError, ValueError, AttributeError) as err:
            _LOGGER.info("Adresssuche nicht erreichbar: %s", type(err).__name__)
            raise HomeAssistantError(
                "Die Adresssuche ist gerade nicht erreichbar. Den Pin bitte von Hand setzen."
            ) from err
        self._merker[schluessel] = treffer
        while len(self._merker) > 200:
            self._merker.popitem(last=False)
        return treffer

    async def suchen(self, text: str, orte: Iterable[str] = ()) -> list[dict[str, Any]]:
        """Treffer zur Adresse, die in der Nähe zuerst."""
        mitte = self.hass.config.latitude, self.hass.config.longitude
        roh = await self._hole("api/", q=text, limit=8, lat=round(mitte[0], 3), lon=round(mitte[1], 3))
        orte = list(orte)
        aus: list[dict[str, Any]] = []
        for x in roh:
            t = lies_treffer(x, orte)
            if t and not any(t["adresse"] == a["adresse"] and t["name"] == a["name"] for a in aus):
                aus.append(t)
        aus.sort(key=lambda t: (distance(*mitte, t["lat"], t["lon"]) or 0) > UMKREIS)
        return aus[:6]

    async def zu_punkt(self, lat: float, lon: float, orte: Iterable[str] = ()) -> dict[str, Any] | None:
        """Nächste Adresse zu einem Punkt."""
        roh = await self._hole("reverse", lat=round(lat, 6), lon=round(lon, 6), limit=1)
        return lies_treffer(roh[0], orte) if roh else None


def passt(treffer: dict[str, Any], adresse: str) -> bool:
    """Ob ein Treffer ohne Nachfrage übernommen werden darf: Straße und Ort müssen stimmen."""
    a = adresse.casefold().replace("str.", "straße")
    if treffer["art"] == "ort":
        return False
    strasse = treffer["adresse"].split(",")[0].casefold().rstrip("0123456789 abcdefgh-/").strip()
    return strasse[:6] in a and (
        bool(treffer["plz"] and treffer["plz"] in a) or any(o.casefold() in a for o in treffer["orte"])
    )
