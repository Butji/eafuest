"""Kritische Meldungen auf die Tablets, bis die Besatzung geantwortet hat.

Gesendet wird über die Companion-App. Die Meldung bleibt stehen, ist auch bei
stummgeschaltetem Tablet zu hören und kommt jede Minute wieder. Die Antwort
über die Knöpfe landet direkt beim Einsatz.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    ART_FAHRZEUG,
    MELDUNG_ALLE_SEKUNDEN,
    MELDUNG_HOECHSTENS,
    MELDUNG_ZIEL,
    UEBUNG_VORSATZ,
)

if TYPE_CHECKING:
    from .zentrale import Zentrale

_LOGGER = logging.getLogger(__name__)

_APP = "mobile_app_"
_KNOPF = re.compile(r"^EAFUEST_(JA|DREI|NEIN|TEST)_([0-9a-f]+)_([0-9a-f]+)$")
_FUNKNUMMER = re.compile(r"\b(\d{1,2})/(\d{1,2})\b")


class Melder:
    """Sendet, wiederholt und nimmt Antworten entgegen."""

    def __init__(self, hass: HomeAssistant, zentrale: Zentrale) -> None:
        self.hass = hass
        self._z = zentrale
        self._sperre = asyncio.Lock()
        self._ab: list[Callable[[], None]] = []

    @callback
    def starten(self) -> None:
        """Antworten abonnieren und Wiederholung einschalten."""
        self._ab = [
            self.hass.bus.async_listen("mobile_app_notification_action", self._antwort),
            async_track_time_interval(self.hass, self._takt, timedelta(seconds=15), cancel_on_shutdown=True),
        ]
        self.anstossen()

    @callback
    def beenden(self) -> None:
        """Anhalten."""
        while self._ab:
            self._ab.pop()()

    # --- Empfänger -----------------------------------------------------------------

    @callback
    def geraete(self) -> list[str]:
        """Alle Geräte mit Companion-App."""
        return sorted(
            name.removeprefix(_APP)
            for name in self.hass.services.async_services_for_domain("notify")
            if name.startswith(_APP)
        )

    @callback
    def ziel(self, einheit: dict[str, Any]) -> str | None:
        """Gerät einer Einheit: fest gewählt, sonst am Funkrufnamen erkannt."""
        geraete = self.geraete()
        if (fest := einheit.get("geraet")) is not None:
            return fest if fest in geraete else None
        if einheit["art"] != ART_FAHRZEUG or not (nummer := _FUNKNUMMER.search(einheit["name"])):
            return None
        passend = [g for g in geraete if g.endswith(f"_{nummer.group(1)}_{nummer.group(2)}")]
        return passend[0] if len(passend) == 1 else None

    async def _sende(self, geraet: str, text: str, titel: str | None = None, **daten: Any) -> bool:
        inhalt: dict[str, Any] = {"message": text, "data": daten}
        if titel:
            inhalt["title"] = titel
        try:
            await self.hass.services.async_call("notify", f"{_APP}{geraet}", inhalt, blocking=True)
        except (HomeAssistantError, ValueError) as err:
            _LOGGER.warning("Meldung an %s nicht zustellbar: %s", geraet, err)
            return False
        return True

    async def _alarm(
        self, geraet: str, titel: str, text: str, tag: str, knoepfe: list[tuple[str, str]]
    ) -> bool:
        return await self._sende(
            geraet,
            text,
            titel,
            ttl=0,
            priority="high",
            channel="alarm_stream",
            importance="high",
            visibility="public",
            tag=tag,
            persistent=True,
            sticky="true",
            color="#c62828",
            notification_icon="mdi:fire-truck",
            vibrationPattern="0, 500, 200, 500, 200, 500",
            clickAction=MELDUNG_ZIEL,
            actions=[{"action": a, "title": t} for a, t in knoepfe],
        )

    async def _ansage(self, geraet: str, text: str) -> None:
        await self._sende(
            geraet, "TTS", ttl=0, priority="high", media_stream="alarm_stream_max", tts_text=text
        )

    # --- Senden und Wiederholen -------------------------------------------------------

    @callback
    def anstossen(self) -> None:
        """Gleich nachsehen, ob etwas zu senden ist."""
        self._z.eintrag.async_create_background_task(self.hass, self._takt(), "eafuest Meldungen")

    async def _takt(self, _zeit: Any = None) -> None:
        async with self._sperre:
            jetzt = dt_util.utcnow()
            faellig: dict[str, list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]] = {}
            for e in self._z.daten["einsaetze"].values():
                if e["bf"] and self._z.daten["bf"]["pause"]:
                    continue  # unterbrochene Übung: kein Tablet ruft
                for z in e["zuweisungen"] if not e["erledigt"] else ():
                    if not self._z.wartet(z):
                        continue
                    m = z.get("meldung") or {"anzahl": 0, "zuletzt": None}
                    zuletzt = dt_util.parse_datetime(m["zuletzt"]) if m["zuletzt"] else None
                    if m["anzahl"] >= MELDUNG_HOECHSTENS or (
                        zuletzt and jetzt - zuletzt < timedelta(seconds=MELDUNG_ALLE_SEKUNDEN - 3)
                    ):
                        continue
                    einheit = self._z.einheit_oder_nichts(z["e"])
                    if einheit and (geraet := self.ziel(einheit)):
                        faellig.setdefault(geraet, []).append((e, z, einheit))
            for geraet, liste in faellig.items():
                await self._senden(geraet, liste)

    async def _senden(
        self, geraet: str, liste: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]
    ) -> None:
        for e, z, _ in liste:
            nr = f"{e['id']}_{z['e']}"
            anzahl = (z.get("meldung") or {"anzahl": 0})["anzahl"] + 1
            ok = await self._alarm(
                geraet,
                f"{UEBUNG_VORSATZ if e['bf'] else 'EAFüSt: '}{e['stichwort']}",
                "\n".join(
                    t for t in (e["adresse"], e["alarmtext"] if e["alarmtext"] != e["stichwort"] else "") if t
                )[:400]
                or "Neuer Einsatz",
                f"eafuest_{nr}",
                [
                    (f"EAFUEST_JA_{nr}", "Verstanden"),
                    (f"EAFUEST_DREI_{nr}", "Status 3"),
                    (f"EAFUEST_NEIN_{nr}", "Nicht möglich"),
                ],
            )
            if not self._z.wartet(z) or z not in e["zuweisungen"]:
                # Während des Sendens wurde geantwortet oder abgezogen.
                await self._sende(geraet, "clear_notification", tag=f"eafuest_{nr}")
                continue
            self._z.meldung_vermerken(
                e,
                z,
                {
                    "anzahl": anzahl,
                    "zuletzt": dt_util.utcnow().isoformat(timespec="seconds"),
                    "ok": ok,
                    "geraet": geraet,
                },
            )
        if len(liste) == 1:
            e = liste[0][0]
            ort = re.sub(r"\b\d{5}\s+", "", e["adresse"])
            art = "Übung" if e["bf"] else "Nicht zeitkritischer Einsatz"
            await self._ansage(geraet, f"{art}. {e['stichwort']}. {ort}. Bitte antworten.")
        elif all(e["bf"] for e, _, _ in liste):
            await self._ansage(geraet, f"{len(liste)} Übungseinsätze warten auf Antwort.")
        else:
            await self._ansage(geraet, f"{len(liste)} nicht zeitkritische Einsätze warten auf Antwort.")

    @callback
    def weg(self, e: dict[str, Any], z: dict[str, Any], zurueckgezogen: bool = False) -> None:
        """Meldung vom Bildschirm nehmen, bei zurückgezogenem Einsatz kurz Bescheid geben."""
        if not (m := z.get("meldung")) or not m.get("geraet"):
            return
        tag = f"eafuest_{e['id']}_{z['e']}"
        if zurueckgezogen:
            aufgabe = self._sende(
                m["geraet"],
                f"{e['stichwort']}, {e['adresse']}".strip(", "),
                f"{UEBUNG_VORSATZ if e['bf'] else 'EAFüSt: '}Einsatz zurückgezogen",
                tag=tag,
                channel="EAFüSt",
                importance="high",
                priority="high",
                ttl=0,
                clickAction=MELDUNG_ZIEL,
            )
        else:
            aufgabe = self._sende(m["geraet"], "clear_notification", tag=tag)
        self.hass.async_create_background_task(aufgabe, "eafuest Meldung entfernen")

    async def test(self, einheit: dict[str, Any]) -> str:
        """Testmeldung mit Ton, Ansage und Antwortknopf."""
        if not (geraet := self.ziel(einheit)):
            raise HomeAssistantError(f"Für „{einheit['name']}“ ist kein Gerät gefunden")
        nr = f"0_{einheit['id']}"
        if not await self._alarm(
            geraet,
            "EAFüSt: Testmeldung",
            "Bitte auf „Verstanden“ tippen.",
            f"eafuest_{nr}",
            [(f"EAFUEST_TEST_{nr}", "Verstanden")],
        ):
            raise HomeAssistantError(f"Die Meldung an {geraet} ließ sich nicht senden")
        await self._ansage(geraet, "Testmeldung. Bitte bestätigen.")
        return geraet

    # --- Antworten -----------------------------------------------------------------------

    @callback
    def _antwort(self, ereignis: Event) -> None:
        if not (treffer := _KNOPF.match(str(ereignis.data.get("action") or ""))):
            return
        art, einsatz, einheit_id = treffer.groups()
        einheit = self._z.einheit_oder_nichts(einheit_id)
        if einheit is None:
            return
        if art == "TEST":
            if geraet := self.ziel(einheit):
                self.hass.async_create_background_task(
                    self._sende(geraet, "clear_notification", tag=f"eafuest_0_{einheit_id}"), "eafuest Test"
                )
            self._z.hinweis_senden(f"{einheit['name']} hat die Testmeldung bestätigt")
            return
        try:
            self._z.melden(
                einheit_id,
                f"{einheit['name']} (Benachrichtigung)",
                einsatz=einsatz,
                antwort="nein" if art == "NEIN" else "ja",
                status=3 if art == "DREI" else None,
            )
        except HomeAssistantError as err:
            # Einsatz inzwischen abgezogen oder gelöscht: nur aufräumen.
            _LOGGER.info("Antwort von %s nicht mehr zuzuordnen: %s", einheit["name"], err)
            if geraet := self.ziel(einheit):
                self.hass.async_create_background_task(
                    self._sende(geraet, "clear_notification", tag=f"eafuest_{einsatz}_{einheit_id}"),
                    "eafuest Meldung entfernen",
                )
