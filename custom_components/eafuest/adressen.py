"""Adresse zu Koordinaten und zurück.

Zuerst aus der lokalen Adressdatei (www/karte/adressen*.csv, siehe adressen_lokal).
Nur wenn dort nichts steht und es eingeschaltet ist, beim freien Dienst Photon im Internet.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Iterable
import logging
from pathlib import Path
import time
from typing import Any

from aiohttp import ClientError, ClientTimeout

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.location import distance

from . import adressen_lokal
from .const import DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)

DIENST = "https://photon.komoot.io"
UMKREIS = 40_000  # Meter; weiter entfernte Treffer stehen hinten
SENSOR = "sensor.adressen_lokal"  # nennt im Attribut „datei“ die gültige Datei, falls vorhanden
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


def passt(treffer: dict[str, Any], adresse: str) -> bool:
    """Ob ein Treffer aus dem Internet ohne Nachfrage übernommen werden darf: Straße und Ort müssen stimmen."""
    a = adresse.casefold().replace("str.", "straße")
    if treffer["art"] == "ort":
        return False
    strasse = treffer["adresse"].split(",")[0].casefold().rstrip("0123456789 abcdefgh-/").strip()
    return strasse[:6] in a and (
        bool(treffer["plz"] and treffer["plz"] in a) or any(o.casefold() in a for o in treffer["orte"])
    )


class Adressen:
    """Sucht lokal und, wenn erlaubt, im Internet."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._merker: OrderedDict[tuple[Any, ...], list[dict[str, Any]]] = OrderedDict()
        self._bestand: adressen_lokal.Bestand | None = None
        self._stand: tuple[str, float] | None = None
        self._geprueft = 0.0
        self.geaendert: Callable[[], None] | None = None  # wird gerufen, wenn eine andere Datei gilt

    # --- lokal ---------------------------------------------------------------------------

    @property
    def anzahl(self) -> int | None:
        """Wie viele Adressen lokal vorliegen; None ohne Datei."""
        return self._bestand.anzahl if self._bestand else None

    def _laden(self, bevorzugt: str | None) -> tuple[tuple[str, float] | None, adressen_lokal.Bestand | None]:
        datei = adressen_lokal.finde_datei(Path(self.hass.config.path("www", "karte")), bevorzugt)
        if datei is None:
            return None, None
        stand = (datei.name, datei.stat().st_mtime)
        if stand == self._stand:
            return stand, self._bestand
        bestand = adressen_lokal.lies(datei.read_text(encoding="utf-8", errors="replace"))
        return stand, bestand if bestand.anzahl else None

    async def lokal(self) -> adressen_lokal.Bestand | None:
        """Adressdatei, höchstens einmal je Minute auf Änderungen geprüft."""
        if time.monotonic() - self._geprueft > 60 or self._geprueft == 0.0:
            self._geprueft = time.monotonic()
            sensor = self.hass.states.get(SENSOR)
            alt = self._stand
            try:
                self._stand, self._bestand = await self.hass.async_add_executor_job(
                    self._laden, sensor.attributes.get("datei") if sensor else None
                )
            except OSError as err:
                _LOGGER.warning("Lokale Adressdatei nicht lesbar: %s", err)
            if self._stand != alt and self.geaendert:
                self.geaendert()
        return self._bestand

    # --- Internet --------------------------------------------------------------------------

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
            _LOGGER.info("Adresssuche im Internet nicht erreichbar: %s", type(err).__name__)
            raise HomeAssistantError(
                "Die Adresssuche im Internet ist gerade nicht erreichbar. Den Pin bitte von Hand setzen."
            ) from err
        self._merker[schluessel] = treffer
        while len(self._merker) > 200:
            self._merker.popitem(last=False)
        return treffer

    # --- beides ------------------------------------------------------------------------------

    async def suchen(
        self, text: str, orte: Iterable[str] = (), internet: bool = False
    ) -> tuple[list[dict[str, Any]], str]:
        """Treffer zur Adresse, die in der Nähe zuerst, und woher sie kommen."""
        mitte = self.hass.config.latitude, self.hass.config.longitude
        bestand = await self.lokal()
        if bestand is not None:
            treffer = await self.hass.async_add_executor_job(adressen_lokal.suche, bestand, text, mitte)
            if treffer:
                return treffer, "lokal"
        if not internet:
            return [], "lokal" if bestand is not None else "keine"
        roh = await self._hole("api/", q=text, limit=8, lat=round(mitte[0], 3), lon=round(mitte[1], 3))
        orte = list(orte)
        aus: list[dict[str, Any]] = []
        for x in roh:
            t = lies_treffer(x, orte)
            if t and not any(t["adresse"] == a["adresse"] and t["name"] == a["name"] for a in aus):
                aus.append({**t, "sicher": passt(t, text), "lokal": False})
        aus.sort(key=lambda t: (distance(*mitte, t["lat"], t["lon"]) or 0) > UMKREIS)
        return aus[:6], "internet"

    async def zu_punkt(
        self, lat: float, lon: float, orte: Iterable[str] = (), internet: bool = False
    ) -> dict[str, Any] | None:
        """Nächste Adresse zu einem Punkt."""
        bestand = await self.lokal()
        if bestand is not None and (t := adressen_lokal.zu_punkt(bestand, lat, lon)):
            return t
        if not internet:
            return None
        roh = await self._hole("reverse", lat=round(lat, 6), lon=round(lon, 6), limit=1)
        t = lies_treffer(roh[0], orte) if roh else None
        return {**t, "sicher": False, "lokal": False} if t else None
