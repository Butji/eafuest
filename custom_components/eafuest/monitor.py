"""Ansicht für die Alarmmonitore: öffnen, schließen und immer dem echten Alarm den Vortritt lassen.

Der Alarmmonitor-PC zeigt dauerhaft AMweb. Die Ansicht der EAFüSt liegt als Fenster
darüber (HASS.Agent). Kommt ein echter Alarm, wird sie geschlossen und so lange
nachgefasst, bis sie wirklich weg ist. Bis dahin zeigt sie selbst den Alarm an.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import hashlib
import json
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .const import ART_BF, DOMAIN, EREIGNIS_ECHTER_ALARM, FERTIG
from .datenschutz import ohne_melder
from .netz import lokale_adresse

if TYPE_CHECKING:
    from .zentrale import Zentrale

_LOGGER = logging.getLogger(__name__)

LAEUFT = timedelta(seconds=15)
ALARM_SICHTBAR = timedelta(minutes=10)
GROSS_SEKUNDEN = 60


class Monitor:
    """Zustand der Ansicht und ihre Daten."""

    def __init__(self, hass: HomeAssistant, zentrale: Zentrale) -> None:
        self.hass = hass
        self._z = zentrale
        self._ab: Callable[[], None] | None = None
        self._gesehen: datetime | None = None
        self._echt: dict[str, Any] | None = None
        self._wache: Callable[[], None] | None = None

    @property
    def _stand(self) -> dict[str, Any]:
        return self._z.daten["monitor"]

    @property
    def token(self) -> str:
        """Schlüssel im Link."""
        return self._stand["token"]

    @callback
    def starten(self) -> None:
        """Auf echte Alarme achten."""
        self._ab = self.hass.bus.async_listen(EREIGNIS_ECHTER_ALARM, self._echter_alarm)
        # Nach einem Neustart prüfen, ob die Ansicht wirklich noch offen ist.
        self._wache = async_call_later(self.hass, 45, self._nachsehen)

    @callback
    def beenden(self) -> None:
        """Anhalten."""
        if self._ab:
            self._ab()
            self._ab = None
        if self._wache:
            self._wache()
            self._wache = None

    # --- Öffnen und Schließen ---------------------------------------------------------

    @property
    def laeuft(self) -> bool:
        """Ob die Seite auf dem Alarmmonitor-PC gerade offen ist."""
        return self._gesehen is not None and dt_util.utcnow() - self._gesehen < LAEUFT

    def echt(self) -> dict[str, Any] | None:
        """Echter Alarm der letzten Minuten."""
        if self._echt and dt_util.utcnow() - self._echt["wann"] < ALARM_SICHTBAR:
            return {k: v for k, v in self._echt.items() if k != "wann"}
        return None

    def zustand(self) -> dict[str, Any]:
        """Für die Karten der EAFüSt."""
        ein = self._z.einstellungen
        return {
            "offen": self._stand["offen"],
            "bereich": self._stand["bereich"],
            "laeuft": self.laeuft,
            "eingerichtet": bool(ein["monitor_auf"] and ein["monitor_zu"]),
            "echt": self.echt(),
        }

    async def link(self) -> str:
        """Lokale Adresse für den PC. Ohne „?pc=1“ ist es dieselbe Ansicht zum Mitschauen."""
        return f"{await lokale_adresse(self.hass)}/{DOMAIN}-monitor/{self.token}?pc=1"

    async def _druecken(self, entitaet: str) -> None:
        z = self.hass.states.get(entitaet)
        if z is None or z.state == "unavailable":
            raise HomeAssistantError("Der Alarmmonitor-PC ist nicht erreichbar")
        dienst = ("button", "press") if entitaet.startswith("button.") else ("script", "turn_on")
        await self.hass.services.async_call(*dienst, {"entity_id": entitaet}, blocking=True)

    async def bildschirme_an(self) -> None:
        """Monitore einschalten, falls sie sich wegen fehlender Bewegung abgeschaltet haben."""
        aus = [
            m
            for m in self._z.einstellungen["bildschirme"]
            if (s := self.hass.states.get(m)) and s.state in ("off", "standby")
        ]
        if aus:
            try:
                await self.hass.services.async_call(
                    "media_player", "turn_on", {"entity_id": aus}, blocking=True
                )
            except HomeAssistantError as err:
                _LOGGER.warning("Alarmmonitore nicht eingeschaltet: %s", err)

    async def auf(self, bereich: str, trotzdem: bool = False) -> None:
        """Ansicht öffnen oder eine offene umschalten.

        Kurz nach einem echten Alarm nur, wenn es jemand ausdrücklich bestätigt hat.
        Damit gilt der Alarm als erledigt.
        """
        if self.echt() and not trotzdem:
            raise HomeAssistantError(
                "Gerade läuft ein echter Alarm. Die Ansicht würde AMweb verdecken, bitte ausdrücklich bestätigen."
            )
        knopf = self._z.einstellungen["monitor_auf"]
        # Ohne Befehl zum Schließen bliebe AMweb bei einem echten Alarm verdeckt.
        if not knopf or not self._z.einstellungen["monitor_zu"]:
            raise HomeAssistantError(
                "Für den Alarmmonitor-PC müssen die Befehle zum Öffnen und zum Schließen eingestellt sein"
            )
        self._echt = None
        # Ist sie schon offen, wechselt nur der Inhalt. Sonst lädt ein weiterer Druck neu.
        if not (self.laeuft and self._stand["offen"] and self._stand["bereich"] != bereich):
            await self._druecken(knopf)
        self._stand.update(offen=dt_util.utcnow().isoformat(timespec="seconds"), bereich=bereich)
        self._z.monitor_neu()
        if self._wache is None:
            self._wache = async_call_later(self.hass, 20, self._nachsehen)
        await self.bildschirme_an()

    async def zu(self) -> None:
        """Ansicht schließen."""
        knopf = self._z.einstellungen["monitor_zu"]
        if knopf:
            await self._druecken(knopf)
        self._stand["offen"] = None
        self._z.monitor_neu()
        if not knopf:
            raise HomeAssistantError("Zum Schließen ist noch kein Befehl eingestellt")

    @callback
    def alarmiert(self, einsatz: dict[str, Any]) -> None:
        """Bei einer Alarmierung müssen die Monitore an sein."""
        if self._stand["offen"] and (self._stand["bereich"] == ART_BF) == einsatz["bf"]:
            self._z.eintrag.async_create_background_task(
                self.hass, self.bildschirme_an(), "eafuest Monitore einschalten"
            )

    @callback
    def _echter_alarm(self, ereignis: Event) -> None:
        d = ereignis.data
        self._echt = {
            "wann": dt_util.utcnow(),
            "zeit": dt_util.utcnow().isoformat(timespec="seconds"),
            "stichwort": str(d.get("stichwort") or d.get("keyword") or "Alarm")[:200],
            "adresse": str(d.get("adresse") or d.get("address") or "")[:200],
        }
        self._z.bf_unterbrechen("Echter Alarm", nur_wenn_aktiv=True)
        # Auch schließen, wenn sie nicht als offen gilt: Ein Fenster, dessen Seite nicht lädt, meldet
        # sich nie und würde AMweb sonst verdecken.
        if self._z.einstellungen["monitor_zu"] or self.laeuft:
            war_offen = bool(self._stand["offen"] or self.laeuft)
            self._stand["offen"] = None
            self._z.eintrag.async_create_background_task(
                self.hass, self._raeumen(war_offen), "eafuest Monitor räumen"
            )
        self._z.monitor_neu()

    async def _raeumen(self, war_offen: bool) -> None:
        """Schließen und nachfassen, solange die Seite noch abgefragt wird."""
        knopf = self._z.einstellungen["monitor_zu"]
        for _ in range(12):
            gedrueckt = dt_util.utcnow()
            if knopf:
                try:
                    await self._druecken(knopf)
                except HomeAssistantError as err:
                    _LOGGER.log(
                        logging.WARNING if war_offen else logging.DEBUG,
                        "Alarmmonitor-Ansicht nicht geschlossen: %s",
                        err,
                    )
            await asyncio.sleep(5)
            if self._gesehen is None or self._gesehen < gedrueckt + timedelta(seconds=2):
                if war_offen:
                    self._z.hinweis_senden("Echter Alarm: Ansicht auf dem Alarmmonitor geschlossen")
                return
        self._z.hinweis_senden(
            "Echter Alarm: Die Ansicht auf dem Alarmmonitor ließ sich nicht schließen. Bitte am PC schließen.",
            rot=True,
        )

    # --- Daten der Seite --------------------------------------------------------------

    @callback
    def gesehen(self) -> None:
        """Die Seite auf dem Alarmmonitor-PC hat nachgefragt."""
        lief = self.laeuft
        self._gesehen = dt_util.utcnow()
        if not lief:
            self._z.monitor_neu()
        if self._wache is None:
            self._wache = async_call_later(self.hass, 20, self._nachsehen)

    @callback
    def _nachsehen(self, _zeit: datetime) -> None:
        """Merken, wenn jemand das Fenster am PC geschlossen hat."""
        self._wache = None
        frist = timedelta(seconds=60)
        weg = frist if self._gesehen is None else dt_util.utcnow() - self._gesehen
        offen = dt_util.parse_datetime(self._stand["offen"]) if self._stand["offen"] else None
        if weg < frist or (offen and dt_util.utcnow() - offen < frist):
            # läuft noch oder wurde eben erst geöffnet
            self._wache = async_call_later(self.hass, 20, self._nachsehen)
        elif offen:
            self._stand["offen"] = None
            if self._gesehen is None or self._gesehen < offen:
                # Das Fenster ist auf, aber die Seite darin hat sich nie gemeldet: nicht stehen lassen.
                self._z.eintrag.async_create_background_task(
                    self.hass, self._leeres_fenster(), "eafuest leeres Fenster schließen"
                )
        if weg >= LAEUFT:
            self._z.monitor_neu()

    async def _leeres_fenster(self) -> None:
        """Fenster schließen, das nichts anzeigt und AMweb verdecken würde."""
        if knopf := self._z.einstellungen["monitor_zu"]:
            try:
                await self._druecken(knopf)
            except HomeAssistantError as err:
                _LOGGER.warning("Alarmmonitor-Ansicht nicht geschlossen: %s", err)
        self._z.hinweis_senden(
            "Die Seite auf dem Alarmmonitor-PC hat sich nicht gemeldet, das Fenster wird geschlossen. "
            "Bitte in HASS.Agent die Adresse prüfen: Mehr, Alarmmonitor und Durchsage einrichten.",
            rot=True,
        )

    def daten(self) -> dict[str, Any]:
        """Alles für die Ansicht, ohne Melder und Telefonnummern."""
        z = self._z
        bf = self._stand["bereich"] == ART_BF
        namen = {u["id"]: u["name"] for u in z.daten["einheiten"]}
        # Eigene Fahrzeuge, die gerade in einer Übung gebunden sind
        in_uebung = {
            x["e"]
            for e in z.daten["einsaetze"].values()
            if e["bf"] and not e["erledigt"] and not e["plan"]
            for x in e["zuweisungen"]
            if x["status"] != FERTIG and not z.abgelehnt(x) and namen.get(x["e"])
        }
        einheiten = [
            u for u in z.daten["einheiten"] if (u["art"] == ART_BF) == bf or (bf and u["id"] in in_uebung)
        ]
        heute = dt_util.start_of_local_day()
        offen, erledigt, andere = [], 0, 0
        for e in z.daten["einsaetze"].values():
            stand = z.stand(e)
            if e["bf"] != bf:
                andere += stand not in ("erledigt", "geplant")
                continue
            if stand == "erledigt":
                wann = dt_util.parse_datetime(e["erledigt"])
                erledigt += bool(wann and wann >= heute)
            elif stand != "geplant":
                offen.append(e)
        offen.sort(key=lambda e: e["zeit"])
        nummer = {e["id"]: e["nr"] for e in offen}
        aus = {
            "bf": bf,
            "pause": z.daten["bf"]["pause"] if bf else None,
            "echt": self.echt(),
            "erledigt": erledigt,
            "andere": andere,
            "mitte": [self.hass.config.latitude, self.hass.config.longitude],
            "gross": GROSS_SEKUNDEN,
            "einsaetze": [
                {
                    "id": e["id"],
                    "nr": e["nr"],
                    "stichwort": ohne_melder(e["stichwort"]) or "Einsatz",
                    "adresse": ohne_melder(e["adresse"]),
                    "text": ohne_melder(e["alarmtext"])[:300] if e["alarmtext"] != e["stichwort"] else "",
                    "zeit": e["zeit"],
                    "alarm": e["alarm"],
                    "stand": z.stand(e),
                    "geo": e["geo"],
                    "einheiten": [
                        {
                            "name": namen.get(x["e"]) or x.get("name", "?"),
                            "status": x["status"],
                            "wartet": z.wartet(x),
                        }
                        for x in e["zuweisungen"]
                        if x["status"] != FERTIG and not z.abgelehnt(x)
                    ],
                }
                for e in offen
            ],
            "einheiten": [
                {
                    "name": u["name"],
                    "info": u["info"],
                    "status": u["status"],
                    "wunsch": u["sprechwunsch"]["status"] if u["sprechwunsch"] else None,
                    "uebung": not bf and u["id"] in in_uebung,
                    "nr": sorted(
                        nummer[e["id"]]
                        for e in offen
                        if any(
                            x["e"] == u["id"] and x["status"] != FERTIG and not z.abgelehnt(x)
                            for x in e["zuweisungen"]
                        )
                    ),
                }
                for u in einheiten
                if u["art"] != "extern" or any(x["e"] == u["id"] for e in offen for x in e["zuweisungen"])
            ],
        }
        aus["summe"] = hashlib.sha256(json.dumps(aus, sort_keys=True).encode()).hexdigest()[:16]
        aus["jetzt"] = dt_util.utcnow().isoformat(timespec="seconds")
        return aus
