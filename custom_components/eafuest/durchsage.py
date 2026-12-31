"""Alarmtext vorlesen: Gong und Sprache als eine Tondatei auf Lautsprecher in Home Assistant."""

from __future__ import annotations

import array
import asyncio
import io
import logging
import math
import re
import secrets
import time
from typing import TYPE_CHECKING, Any
import wave

from homeassistant.components import tts
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import language as language_util

from .const import DOMAIN
from .datenschutz import ohne_melder
from .netz import lokale_adresse

if TYPE_CHECKING:
    from .zentrale import Zentrale

_LOGGER = logging.getLogger(__name__)

RATE = 22050
_LOKAL = ("wyoming", "piper")
_GUELTIG = 180


def _aufzaehlen(namen: list[str]) -> str:
    return namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} und {namen[-1]}"


def sprechbar(text: str) -> str:
    """Schreibweisen, die eine Sprachausgabe falsch liest."""
    text = re.sub(r"\b\d{5}\s+(?=[A-ZÄÖÜ])", "", text)  # Postleitzahl
    text = re.sub(r"(?i)(?<=\w)str\.", "straße", text)
    text = re.sub(r"\bStr\.", "Straße", text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})\b", r"\1 \2", text)  # Funkrufname 40/1
    return re.sub(r"\s*\n+\s*", ". ", text).strip()


def ansagetext(e: dict[str, Any], vorspann: str, namen: list[str] | None = None) -> str:
    """Was vorgelesen wird: eigener Text oder Stichwort, Ort, Alarmtext und Einheiten."""
    if e.get("ansage"):
        teile = [vorspann, e["ansage"]]
    else:
        text = ohne_melder(e["alarmtext"]) if e["alarmtext"] != e["stichwort"] else ""
        teile = [vorspann, ohne_melder(e["stichwort"]), ohne_melder(e["adresse"]), text[:300]]
        if namen:
            teile.append(f"Alarmiert: {_aufzaehlen(namen)}")
    return " ".join(f"{t.rstrip(' .,;:')}." for t in (sprechbar(x) for x in teile if x) if t.strip(" .,;:"))


def _gong() -> bytes:
    """Dreiklang, selbst erzeugt."""
    toene = ((0.0, 783.99), (0.55, 659.25), (1.1, 523.25))
    laenge = 2.7
    aus = array.array("h", bytes(2 * int(RATE * laenge)))
    for i in range(len(aus)):
        t = i / RATE
        wert = 0.0
        for ab, hz in toene:
            if t >= ab:
                d = t - ab
                huelle = min(1.0, d / 0.01) * math.exp(-2.6 * d)
                wert += huelle * (math.sin(math.tau * hz * d) + 0.35 * math.sin(2 * math.tau * hz * d))
        aus[i] = int(max(-1.0, min(1.0, wert * 0.42)) * 32000)
    return aus.tobytes()


def zusammensetzen(sprache: bytes, gong: bool) -> tuple[bytes, float]:
    """Gong vor die Sprache setzen. Rückgabe: WAV und Dauer in Sekunden."""
    with wave.open(io.BytesIO(sprache), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("Unerwartetes Tonformat")
        ton = w.readframes(w.getnframes())
    ton = ton[: len(ton) // 2 * 2]
    if gong:
        ton = _gong() + ton
    ton += bytes(2 * int(RATE * 0.4))
    ziel = io.BytesIO()
    with wave.open(ziel, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(ton)
    return ziel.getvalue(), len(ton) / 2 / RATE


class Durchsage:
    """Eine Ansage nach der anderen."""

    def __init__(self, hass: HomeAssistant, zentrale: Zentrale) -> None:
        self.hass = hass
        self._z = zentrale
        self._sperre = asyncio.Lock()
        self._wartend = 0
        self.ablage: dict[str, tuple[bytes, float]] = {}

    @callback
    def stimme(self) -> str | None:
        """Gewählte Sprachausgabe, sonst eine lokale. Nie von selbst eine im Internet."""
        fest = self._z.einstellungen["stimme"]
        if fest:
            return fest if self.hass.states.get(fest) else None
        reg = er.async_get(self.hass)
        for zustand in self.hass.states.async_all("tts"):
            if (e := reg.async_get(zustand.entity_id)) and e.platform in _LOKAL:
                return zustand.entity_id
        return None

    @callback
    def bereit(self) -> str | None:
        """None, wenn eine Durchsage möglich ist, sonst was fehlt."""
        if not self._z.einstellungen["ziele"]:
            return "Es ist noch kein Lautsprecher für Durchsagen eingestellt"
        if self.stimme() is None:
            return "Es ist keine lokale Sprachausgabe eingerichtet (App Piper)"
        return None

    @callback
    def im_hintergrund(self, text: str) -> None:
        """Durchsage starten, ohne darauf zu warten; ein Fehler steht als Hinweis bei der EAFüSt."""
        if self.bereit() or self._wartend >= 5:
            return

        async def los() -> None:
            try:
                await self.sprechen(text)
            except HomeAssistantError as err:
                self._z.hinweis_senden(str(err), rot=True)

        self._z.eintrag.async_create_background_task(self.hass, los(), "eafuest Durchsage")

    async def _ton(self, text: str) -> tuple[bytes, float]:
        stimme = self.stimme()
        if stimme is None:
            raise HomeAssistantError(self.bereit() or "Keine Sprachausgabe")
        entitaet = self.hass.data[tts.DATA_COMPONENT].get_entity(stimme)
        sprachen = list(entitaet.supported_languages) if entitaet else []
        passend = language_util.matches(self.hass.config.language, sprachen, self.hass.config.country)
        optionen = {
            tts.ATTR_PREFERRED_FORMAT: "wav",
            tts.ATTR_PREFERRED_SAMPLE_RATE: RATE,
            tts.ATTR_PREFERRED_SAMPLE_CHANNELS: 1,
            tts.ATTR_PREFERRED_SAMPLE_BYTES: 2,
        }
        try:
            strom = tts.async_create_stream(
                self.hass, stimme, language=passend[0] if passend else None, options=optionen
            )
            strom.use_file_cache = False  # Einsatztexte nicht dauerhaft auf der Platte ablegen
            strom.async_set_message(text)
            async with asyncio.timeout(60):
                roh = b"".join([s async for s in strom.async_stream_result()])
            return await self.hass.async_add_executor_job(zusammensetzen, roh, self._z.einstellungen["gong"])
        except (HomeAssistantError, TimeoutError, ValueError, EOFError, wave.Error, OSError) as err:
            _LOGGER.warning("Durchsage nicht erzeugt (%s): %s", stimme, err)
            raise HomeAssistantError("Durchsage nicht möglich: Die Sprachausgabe antwortet nicht") from err

    async def sprechen(self, text: str) -> None:
        """Durchsage erzeugen und abspielen. Wartet, bis eine laufende zu Ende ist."""
        if fehlt := self.bereit():
            raise HomeAssistantError(fehlt)
        ziele = [z for z in self._z.einstellungen["ziele"] if self._da(z)]
        if not ziele:
            raise HomeAssistantError("Der Lautsprecher für Durchsagen ist nicht erreichbar")
        self._wartend += 1
        try:
            async with self._sperre:
                ton, dauer = await self._ton(text)
                basis = await lokale_adresse(self.hass)
                jetzt = time.monotonic()
                self.ablage = {k: v for k, v in self.ablage.items() if v[1] > jetzt}
                name = secrets.token_urlsafe(24)
                self.ablage[name] = (ton, jetzt + _GUELTIG)
                await self.hass.services.async_call(
                    "media_player",
                    "play_media",
                    {
                        "entity_id": ziele,
                        "media_content_id": f"{basis}/api/{DOMAIN}_ansage/{name}.wav",
                        "media_content_type": "music",
                        "announce": True,
                    },
                    blocking=True,
                )
                await asyncio.sleep(dauer + 1)
        finally:
            self._wartend -= 1

    def ton(self, name: str) -> bytes | None:
        """Abgelegte Tondatei, solange sie gilt."""
        da = self.ablage.get(name)
        return da[0] if da and da[1] > time.monotonic() else None

    def _da(self, entitaet: str) -> bool:
        z = self.hass.states.get(entitaet)
        return z is not None and z.state != "unavailable"
