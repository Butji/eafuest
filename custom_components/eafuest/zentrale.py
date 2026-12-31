"""Einsätze, Einheiten und Zugänge der EAFüSt."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import logging
import secrets
from typing import Any
import unicodedata

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .adressen import Adressen
from .bilder import Bilder, BildFehler
from .const import (
    ART_BF,
    ART_ORT,
    ARTEN,
    ARTEN_UEBUNG,
    BILDER_JE_EINSATZ,
    BILDER_JE_EXTERNER_EINHEIT,
    CONF_DISPONENTEN,
    CONF_ORGANISATION,
    DOMAIN,
    EINSTELLUNGEN_ADMIN,
    EREIGNIS_ANTWORT,
    EREIGNIS_BILD,
    EREIGNIS_NEU,
    EREIGNIS_RUECKMELDUNG,
    EREIGNIS_STATUS,
    EREIGNIS_ZUGEWIESEN,
    FERTIG,
    LESE_LINKS_JE_EINHEIT,
    SIGNAL,
    SPEICHER_VERSION,
    STANDARD_EINHEITEN,
    STANDARD_EINSTELLUNGEN,
    STANDARD_RUECKMELDUNGEN,
    STATUS_TEXT,
    UEBUNG_VORSATZ,
)
from .datenschutz import ohne_melder
from .durchsage import Durchsage, ansagetext
from .melder import Melder
from .monitor import Monitor
from .protokoll import Protokoll, lies_protokoll, ort_aus, ort_der_einheit
from .push import Push

_LOGGER = logging.getLogger(__name__)

FELDER = {
    "stichwort": 250,
    "adresse": 250,
    "beschreibung": 250,
    "zusatz": 250,
    "kategorie": 250,
    "objekt": 250,
    "alarmtext": 4000,
    "lagemeldungen": 4000,
}
FELDER_HAND = {**FELDER, "ansage": 600}  # was die EAFüSt eintragen kann
PLAN_VERPASST = timedelta(minutes=15)
PLAN_HOECHSTENS = timedelta(days=400)
SITZUNG_STUNDEN = 24
SITZUNG_HOECHSTENS = 72
PASSWORT_MINDESTENS = 8
ERLEDIGT_SICHTBAR = timedelta(hours=48)
EXTERN_ERLEDIGT_SICHTBAR = timedelta(hours=12)

type EafuestEintrag = ConfigEntry[Zentrale]


class Fehler(HomeAssistantError):
    """Eingabe passt nicht, der Text ist für den Benutzer bestimmt."""


def jetzt() -> str:
    """Zeitpunkt für den Speicher."""
    return dt_util.utcnow().isoformat(timespec="seconds")


def _vor(zeit: str | None, spanne: timedelta) -> bool:
    """Ob ein gespeicherter Zeitpunkt länger als die Spanne zurückliegt."""
    wann = dt_util.parse_datetime(zeit) if zeit else None
    return wann is None or dt_util.utcnow() - wann > spanne


def _kurz(text: Any, laenge: int) -> str:
    return str(text or "").replace("\x00", "").strip()[:laenge]


def _pruefwert(passwort: str, salz: bytes) -> str:
    # Umlaute kommen je nach Gerät unterschiedlich zusammengesetzt an.
    passwort = unicodedata.normalize("NFC", passwort)
    return hashlib.scrypt(passwort.encode(), salt=salz, n=2**14, r=8, p=1, dklen=32).hex()


@dataclass(frozen=True, slots=True)
class Zugriff:
    """Wer über einen Link kommt."""

    einheit: dict[str, Any]
    zugang: dict[str, Any]
    lesen: bool

    @property
    def offen(self) -> bool:
        """Link ohne Passwort, nur bei Einheiten eines BF-Tags."""
        return not self.zugang.get("wert")


class Zentrale:
    """Hält alle Daten und gibt Änderungen an die Karten weiter."""

    def __init__(self, hass: HomeAssistant, eintrag: ConfigEntry) -> None:
        self.hass = hass
        self.eintrag = eintrag
        self._speicher: Store[dict[str, Any]] = Store(
            hass, SPEICHER_VERSION, DOMAIN, private=True, atomic_writes=True
        )
        self.daten: dict[str, Any] = {}
        self.postfach: dict[str, Any] = {"aktiv": False, "ok": None, "geprueft": None, "fehler": None}
        self.nachlesen: Callable[[int], Awaitable[dict[str, int]]] | None = None
        self.postfach_ende: Callable[[], Awaitable[None]] | None = None
        self.melder = Melder(hass, self)
        self.push = Push(hass, self)
        self.bilder = Bilder(hass)
        self.adressen = Adressen(hass)
        self.adressen.geaendert = lambda: self._sende(
            "einstellungen", einstellungen=self.einstellungen_zeigen()
        )
        self.durchsage = Durchsage(hass, self)
        self.monitor = Monitor(hass, self)
        self._plan_ab: Callable[[], None] | None = None
        self._bei_tablets: set[str] = set()
        self._hoerer: dict[Callable[[dict[str, Any]], None], bool] = {}
        self._scrypt = asyncio.Semaphore(2)

    async def laden(self) -> None:
        """Speicher lesen oder mit den Einheiten der Wehr beginnen."""
        daten = await self._speicher.async_load()
        if daten is None:
            daten = {
                "einheiten": [self._neue_einheit(n, a) for n, a in STANDARD_EINHEITEN],
                "einsaetze": {},
                "rueckmeldungen": list(STANDARD_RUECKMELDUNGEN),
                "sitzungen": {},
                "kennungen": [],
                "geloescht": [],
                "postfach": {},
            }
        # Neu in Version 0.4
        daten.setdefault("bf", {"pause": None})
        daten.setdefault("monitor", {"token": secrets.token_urlsafe(24), "offen": None, "bereich": "echt"})
        daten["einstellungen"] = {**STANDARD_EINSTELLUNGEN, **daten.get("einstellungen", {})}
        for u in daten["einheiten"]:
            u.setdefault("lese", [])
            u.setdefault("info", "")
        for nr, e in enumerate(daten["einsaetze"].values(), 1):
            for feld, wert in (("bf", False), ("geo", None), ("plan", None), ("ansage", ""), ("alarm", None)):
                e.setdefault(feld, wert)
            e.setdefault("nr", nr)
            e.setdefault("bilder", [])
            for z in e["zuweisungen"]:
                # Vor Version 0.2 gab es keine Antwort. Dafür soll jetzt kein Tablet Alarm geben.
                z.setdefault("antwort", {"art": "ja", "zeit": z["seit"], "von": "vor dem Update"})
        # Neu in Version 0.5: Benachrichtigungen aufs Handy. Das Schlüsselpaar bleibt für immer dasselbe,
        # sonst müssten alle Geräte die Benachrichtigungen neu einschalten.
        if "push" not in daten:
            daten["push"] = Push.neu()
        self.daten = daten
        self._bei_tablets = {e["id"] for e in daten["einsaetze"].values() if self._fuer_tablets(e)}

    @callback
    def bereit(self, _hass: HomeAssistant) -> None:
        """HA ist gestartet: Meldungen einschalten und Geräte an die Karten geben."""
        self.melder.starten()
        self.monitor.starten()
        self._sende("geraete", geraete=self.melder.geraete())
        self._sende("einheiten")
        self.eintrag.async_create_background_task(self.hass, self.adressen.lokal(), "eafuest Adressen")
        # Was fällig war, während HA aus war, wird nur kurz danach noch nachgeholt.
        self._plan_verpasst(PLAN_VERPASST)
        self._plan_stellen()

    async def beenden(self) -> None:
        """Postfach schließen, sofort schreiben, Karten zum Neuverbinden auffordern."""
        self.melder.beenden()
        self.monitor.beenden()
        if self._plan_ab:
            self._plan_ab()
            self._plan_ab = None
        if self.postfach_ende:
            await self.postfach_ende()
        await self._speicher.async_save(self.daten)
        self._sende("ende")
        self._hoerer.clear()

    async def entfernen(self) -> None:
        """Alles löschen."""
        await self._speicher.async_remove()
        await self.bilder.alles_loeschen()

    @callback
    def _merken(self) -> None:
        self._speicher.async_delay_save(lambda: self.daten, 1)
        async_dispatcher_send(self.hass, SIGNAL)

    @callback
    def stand_merken(self) -> None:
        """Lesestand des Postfachs sichern."""
        self._speicher.async_delay_save(lambda: self.daten, 1)

    # --- Verbindung zu den Karten ---------------------------------------------

    @callback
    def hoeren(self, wer: Callable[[dict[str, Any]], None], dispo: bool) -> Callable[[], None]:
        """Änderungen abonnieren."""
        self._hoerer[wer] = dispo
        return lambda: self._hoerer.pop(wer, None)

    @callback
    def _sende(self, art: str, **mehr: Any) -> None:
        for wer, dispo in list(self._hoerer.items()):
            if not dispo and art in ("geraete", "monitor", "einstellungen"):
                continue
            if art == "einheiten":
                wer({"art": art, "einheiten": self.einheiten(dispo)})
            else:
                wer({"art": art, **mehr})

    @callback
    def _einsatz_neu(self, einsatz: dict[str, Any]) -> None:
        """Speichern und weitergeben: der EAFüSt alles, den Tablets nur, was sie angeht."""
        self._merken()
        bild = self.zeige(einsatz)
        sichtbar = self._fuer_tablets(einsatz)
        war = einsatz["id"] in self._bei_tablets
        for wer, dispo in list(self._hoerer.items()):
            if dispo:
                wer({"art": "einsatz", "einsatz": bild})
            elif sichtbar:
                wer({"art": "einsatz", "einsatz": self._fuers_tablet(bild)})
            elif war:
                # Geht ein Tablet nichts mehr an, etwa nach dem Abziehen aus einer Übung
                wer({"art": "weg", "id": einsatz["id"]})
        if sichtbar:
            self._bei_tablets.add(einsatz["id"])
        else:
            self._bei_tablets.discard(einsatz["id"])

    def _fuer_tablets(self, e: dict[str, Any]) -> bool:
        """Ob Konten ohne Dispo-Recht den Einsatz bekommen.

        Geplantes nie. Übungen nur, wenn ein eigenes Fahrzeug oder ein Außenort dafür ausgewählt ist.
        """
        if e["plan"]:
            return False
        if not e["bf"]:
            return True
        return any(
            (u := self.einheit_oder_nichts(z["e"])) is not None and u["art"] != ART_BF
            for z in e["zuweisungen"]
        )

    @staticmethod
    def _fuers_tablet(bild: dict[str, Any]) -> dict[str, Any]:
        """Übung auch für ein Tablet kenntlich machen, das noch den alten Stand der Karte geladen hat."""
        return {**bild, "stichwort": f"{UEBUNG_VORSATZ}{bild['stichwort']}"} if bild["bf"] else bild

    @staticmethod
    def _darf(einheit: dict[str, Any], bf: bool) -> bool:
        """Welche Einheit zu einer Übung und welche zu einem echten Einsatz gehören kann."""
        return einheit["art"] in ARTEN_UEBUNG if bf else einheit["art"] != ART_BF

    @callback
    def _einheiten_neu(self) -> None:
        self._merken()
        self._sende("einheiten")

    def ist_dispo(self, benutzer: Any) -> bool:
        """Ob der Benutzer Einsätze zuweisen und Einheiten verwalten darf."""
        return bool(benutzer) and (
            benutzer.is_admin or benutzer.id in self.eintrag.options.get(CONF_DISPONENTEN, [])
        )

    def einheiten(self, dispo: bool) -> list[dict[str, Any]]:
        """Einheiten; Angaben zum Zugang nur für die EAFüSt, nie Passwortwerte."""
        aus = []

        def zeigen(z: dict[str, Any]) -> dict[str, Any]:
            return {
                **{k: z[k] for k in ("id", "name", "token", "aktiv", "bis", "angelegt", "zuletzt") if k in z},
                "passwort": bool(z.get("wert")),
            }

        for e in self.daten["einheiten"]:
            if e["art"] == ART_BF and not dispo:
                continue
            rein = {k: v for k, v in e.items() if k not in ("zugang", "lese")}
            rein["meldet_an"] = self.melder.ziel(e)
            if dispo:
                # Wie viele Handys über die externe Seite Benachrichtigungen bekommen
                rein["push"] = self.push.anzahl(e["id"])
                rein["lese"] = [zeigen(z) for z in e["lese"]]
                if z := e.get("zugang"):
                    rein["zugang"] = zeigen(z)
            aus.append(rein)
        return aus

    def ueberblick(self, dispo: bool) -> dict[str, Any]:
        """Kompletter Stand für eine Karte, die sich gerade verbindet."""
        return {
            "art": "alles",
            "dispo": dispo,
            "einheiten": self.einheiten(dispo),
            "einsaetze": [
                self.zeige(e) if dispo else self._fuers_tablet(self.zeige(e))
                for e in self.daten["einsaetze"].values()
                if (not e["erledigt"] or not _vor(e["erledigt"], ERLEDIGT_SICHTBAR))
                and (dispo or self._fuer_tablets(e))
            ],
            "rueckmeldungen": self.daten["rueckmeldungen"],
            "postfach": self.postfach,
            "geraete": self.melder.geraete() if dispo else [],
            "bf": self.daten["bf"],
            **(
                {
                    "monitor": self.monitor.zustand(),
                    "einstellungen": self.einstellungen_zeigen(),
                }
                if dispo
                else {}
            ),
        }

    def archiv(self) -> list[dict[str, Any]]:
        """Alle erledigten Einsätze, die neuesten zuerst."""
        return sorted(
            (self.zeige(e) for e in self.daten["einsaetze"].values() if e["erledigt"]),
            key=lambda e: e["eingang"],
            reverse=True,
        )

    @staticmethod
    def stand(einsatz: dict[str, Any]) -> str:
        """Bearbeitungsstand aus den Zuweisungen."""
        if einsatz["erledigt"]:
            return "erledigt"
        if einsatz["plan"]:
            return "geplant"
        # Wer abgelehnt hat, zählt nicht: Der Einsatz muss neu verteilt werden.
        stufen = {z["status"] for z in einsatz["zuweisungen"] if not Zentrale.abgelehnt(z)}
        if not stufen:
            return "neu"
        if 4 in stufen:
            return "vor_ort"
        if 3 in stufen:
            return "anfahrt"
        return "zugewiesen"

    @staticmethod
    def abgelehnt(z: dict[str, Any]) -> bool:
        """Einheit kann den Einsatz nicht übernehmen."""
        return bool(z.get("antwort")) and z["antwort"]["art"] == "nein"

    @staticmethod
    def wartet(z: dict[str, Any]) -> bool:
        """Einheit hat noch nicht geantwortet."""
        return not z.get("antwort") and z["status"] is None

    def zeige(self, einsatz: dict[str, Any]) -> dict[str, Any]:
        """Einsatz für die Karten in HA."""
        aus = {
            **einsatz,
            "stand": self.stand(einsatz),
            "text_automatisch": self._text_extern(einsatz, eigener=False),
        }
        if einsatz["bf"]:
            # Tablets kennen die Übungseinheiten nicht, deshalb stehen die Namen dabei.
            aus["zuweisungen"] = [{**z, "name": self._name(z)} for z in einsatz["zuweisungen"]]
            aus["verlauf"] = [{**v, "name": self._name(v)} if "e" in v else v for v in einsatz["verlauf"]]
        return aus

    @callback
    def hinweis_senden(self, text: str, rot: bool = False) -> None:
        """Kurzer Hinweis in den Karten der EAFüSt."""
        self._sende("hinweis", text=text, rot=rot)

    # --- Einstellungen und Alarmmonitor ---------------------------------------------

    @property
    def einstellungen(self) -> dict[str, Any]:
        """Alarmmonitor und Durchsage."""
        return self.daten["einstellungen"]

    def einstellungen_zeigen(self) -> dict[str, Any]:
        """Für die Karten, mit dem, was an der Durchsage noch fehlt."""
        return {**self.einstellungen, "fehlt": self.durchsage.bereit(), "adressen": self.adressen.anzahl}

    @callback
    def einstellungen_setzen(self, werte: dict[str, Any], admin: bool) -> None:
        """Teilweise ändern. Entitäten legt nur ein Administrator fest."""
        neu = dict(self.einstellungen)
        for k, v in werte.items():
            if k not in STANDARD_EINSTELLUNGEN:
                raise Fehler("Diese Einstellung gibt es nicht")
            if domains := EINSTELLUNGEN_ADMIN.get(k):
                if v == neu[k]:
                    continue
                if not admin:
                    raise Fehler("Geräte für Alarmmonitor und Durchsage wählt nur ein Administrator")
                liste = v if isinstance(STANDARD_EINSTELLUNGEN[k], list) else [v] if v else []
                if not isinstance(liste, list) or not all(
                    isinstance(x, str) and x.split(".")[0] in domains and self.hass.states.get(x)
                    for x in liste
                ):
                    raise Fehler("Dieses Gerät gibt es nicht oder es passt hier nicht")
                neu[k] = liste[:10] if isinstance(STANDARD_EINSTELLUNGEN[k], list) else (v or None)
            elif isinstance(STANDARD_EINSTELLUNGEN[k], bool):
                neu[k] = bool(v)
            else:
                neu[k] = _kurz(v, 200)
        self.daten["einstellungen"] = neu
        self._merken()
        self._sende("einstellungen", einstellungen=self.einstellungen_zeigen())
        self.monitor_neu()

    @callback
    def monitor_neu(self) -> None:
        """Zustand des Alarmmonitors an die Karten geben."""
        self._merken()
        self._sende("monitor", monitor=self.monitor.zustand())

    def _ansage(self, e: dict[str, Any], namen: list[str] | None = None) -> str:
        return ansagetext(e, self.einstellungen["vorspann_bf" if e["bf"] else "vorspann_echt"], namen)

    @callback
    def durchsagen(self, einsatz: str | None, text: str | None) -> None:
        """Durchsage auf Knopfdruck: zu einem Einsatz oder freier Text."""
        if einsatz:
            e = self._einsatz(einsatz)
            text = self._ansage(e, [self._name(z) for z in e["zuweisungen"] if not self.abgelehnt(z)])
        if not (rein := _kurz(text, 1500)):
            raise Fehler("Der Text ist leer")
        if fehlt := self.durchsage.bereit():
            raise Fehler(fehlt)
        self.durchsage.im_hintergrund(rein)

    # --- Berufsfeuerwehrtag -----------------------------------------------------------

    def _bf_einsaetze(self) -> list[dict[str, Any]]:
        return [e for e in self.daten["einsaetze"].values() if e["bf"]]

    def _bf_aktiv(self) -> bool:
        """Ob gerade geübt wird oder in den nächsten zwölf Stunden etwas geplant ist."""
        bald = dt_util.utcnow() + timedelta(hours=12)
        plan = {k for k, wann in self._plan_offen() if wann < bald}
        return any(not e["erledigt"] and (not e["plan"] or e["id"] in plan) for e in self._bf_einsaetze())

    @callback
    def bf_unterbrechen(self, grund: str, nur_wenn_aktiv: bool = False) -> None:
        """Übung anhalten: nichts Geplantes alarmiert, keine automatische Durchsage."""
        if self.daten["bf"]["pause"] or (nur_wenn_aktiv and not self._bf_aktiv()):
            return
        self.daten["bf"]["pause"] = {"seit": jetzt(), "grund": _kurz(grund, 120)}
        # Tablets von Fahrzeugen und Außenorten sollen jetzt nicht weiter wegen einer Übung rufen.
        for e, z in self._uebung_wartet():
            self.melder.weg(e, z)
        self._bf_neu()

    def _uebung_wartet(self) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Zuweisungen in laufenden Übungen, auf die noch niemand geantwortet hat."""
        return [
            (e, z)
            for e in self._bf_einsaetze()
            if not e["erledigt"]
            for z in e["zuweisungen"]
            if self.wartet(z)
        ]

    @callback
    def bf_fortsetzen(self) -> None:
        """Weiter. Was währenddessen fällig war, wird nicht auf einmal nachgeholt."""
        if not self.daten["bf"]["pause"]:
            return
        self._plan_verpasst(timedelta(0), nur_bf=True)
        self.daten["bf"]["pause"] = None
        # Wer vor der Unterbrechung nicht geantwortet hatte, wird neu gerufen.
        for _, z in self._uebung_wartet():
            z["meldung"] = None
        self._bf_neu()
        self.melder.anstossen()

    def _bf_neu(self) -> None:
        self._plan_stellen()
        self._merken()
        self._sende("bf", bf=self.daten["bf"])

    @callback
    def bf_beenden(self, loeschen: bool, von: str) -> None:
        """Alle Links sperren, offene Übungseinsätze schließen oder alle gelaufenen löschen."""
        uebungen = {e["id"] for e in self._bf_einsaetze()}
        for e in self._bf_einsaetze():
            if e["plan"]:
                continue
            if loeschen:
                self.loeschen(e["id"])
            else:
                self.erledigt(e["id"], True, von)
        for u in self.daten["einheiten"]:
            if u["art"] == ART_BF:
                for z in (u["zugang"], *u["lese"]):
                    if z:
                        z["aktiv"] = False
                u.update(status=2, status_zeit=None, einsatz=None, sprechwunsch=None)
                self._abmelden(u["id"])
                continue
            # Fahrzeuge und Außenorte, die zuletzt in einer Übung gebunden waren, sind wieder frei.
            if u["einsatz"] in uebungen:
                u.update(status=2, status_zeit=jetzt(), einsatz=None)
            if u["sprechwunsch"] and u["sprechwunsch"].get("einsatz") in uebungen:
                u["sprechwunsch"] = None
        self.daten["bf"]["pause"] = None
        self._einheiten_neu()
        self._bf_neu()

    # --- Planung ------------------------------------------------------------------------

    def _planzeit(self, zeit: Any) -> str | None:
        if not zeit:
            return None
        wann = dt_util.parse_datetime(str(zeit)[:40])
        if wann is None or wann.tzinfo is None:
            raise Fehler("Die Uhrzeit ist nicht lesbar")
        if not timedelta(minutes=-1) < wann - dt_util.utcnow() < PLAN_HOECHSTENS:
            raise Fehler("Die Uhrzeit liegt in der Vergangenheit")
        return dt_util.as_utc(wann).isoformat(timespec="seconds")

    def _plan_verpasst(self, frist: timedelta, nur_bf: bool = False) -> None:
        for e in self.daten["einsaetze"].values():
            plan = e["plan"]
            if plan and plan["zeit"] and not plan["verpasst"] and (e["bf"] or not nur_bf):
                if _vor(plan["zeit"], frist):
                    plan["verpasst"] = True
                    self._einsatz_neu(e)

    @callback
    def _plan_stellen(self) -> None:
        """Wecker auf den nächsten geplanten Einsatz stellen."""
        if self._plan_ab:
            self._plan_ab()
            self._plan_ab = None
        zeiten = [t for _, t in self._plan_offen()]
        if zeiten:
            wann = max(min(zeiten), dt_util.utcnow() + timedelta(seconds=1))
            self._plan_ab = async_track_point_in_utc_time(self.hass, self._plan_faellig, wann)

    def _plan_offen(self) -> list[tuple[str, datetime]]:
        aus = []
        for e in self.daten["einsaetze"].values():
            plan = e["plan"]
            if plan and plan["zeit"] and not plan["verpasst"] and not (e["bf"] and self.daten["bf"]["pause"]):
                if wann := dt_util.parse_datetime(plan["zeit"]):
                    aus.append((e["id"], wann))
        return aus

    @callback
    def _plan_faellig(self, _zeit: datetime) -> None:
        self._plan_ab = None
        for kennung, wann in self._plan_offen():
            if wann <= dt_util.utcnow():
                try:
                    self.alarmieren(kennung, "Zeitplan")
                except HomeAssistantError as err:
                    _LOGGER.error("Geplanter Einsatz nicht alarmiert: %s", err)
        self._plan_stellen()

    @callback
    def alarmieren(self, kennung: str, von: str) -> None:
        """Aus einem geplanten wird ein laufender Einsatz."""
        e = self._einsatz(kennung)
        if not (plan := e["plan"]):
            raise Fehler("Dieser Einsatz ist schon alarmiert")
        e["plan"] = None
        e["zeit"] = e["eingang"] = jetzt()
        e["nr"] = self._naechste_nr(e["bf"])
        self._verlauf(e, "alarmiert", von)
        self._einsatz_neu(e)
        self._plan_stellen()
        self._melde_neu(e)
        da = [k for k in plan["einheiten"] if (u := self.einheit_oder_nichts(k)) and self._darf(u, e["bf"])]
        if da:
            self.zuweisen(kennung, da, von, durchsage=plan["durchsage"])
        elif plan["durchsage"]:
            self.durchsage.im_hintergrund(self._ansage(e))

    def _naechste_nr(self, bf: bool) -> int:
        """Laufende Nummer, beginnt neu, wenn alles erledigt ist und ein neuer Tag begonnen hat."""
        nummern = [
            e["nr"]
            for e in self.daten["einsaetze"].values()
            if e["bf"] == bf
            and not e["plan"]
            and e["nr"]
            and (not e["erledigt"] or not _vor(e["eingang"], timedelta(hours=16)))
        ]
        return max(nummern, default=0) + 1

    def _melde_neu(self, e: dict[str, Any]) -> None:
        self.hass.bus.async_fire(
            EREIGNIS_NEU,
            {
                "uebung": e["bf"],
                **{k: e[k] for k in ("id", "nummer", "stichwort", "adresse", "ort", "alarmtext", "quelle")},
            },
        )

    # --- Koordinaten ----------------------------------------------------------------------

    @staticmethod
    def _geo(wert: Any) -> dict[str, Any] | None:
        """Pin von der Karte prüfen."""
        if not isinstance(wert, dict):
            return None
        try:
            lat, lon = float(wert["lat"]), float(wert["lon"])
        except KeyError, TypeError, ValueError:
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        art = wert.get("art")
        return {
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "art": art if art in ("haus", "strasse", "pin") else "pin",
        }

    def ortsnamen(self) -> list[str]:
        """Außenorte, die in Adressen statt der Stadt stehen. Mehrere Fahrzeuge eines Orts zählen einmal."""
        orte = (ort_der_einheit(u["name"]) for u in self.daten["einheiten"] if u["art"] == ART_ORT)
        return list(dict.fromkeys(o for o in orte if o))

    @callback
    def _ort_suchen(self, e: dict[str, Any]) -> None:
        """Pin zu einer Adresse ohne Koordinaten im Hintergrund ergänzen."""
        if e["geo"] or not e["adresse"]:
            return
        adresse = e["adresse"]

        async def los() -> None:
            try:
                treffer, _ = await self.adressen.suchen(
                    adresse, self.ortsnamen(), self.einstellungen["adressen_internet"]
                )
            except HomeAssistantError:
                return  # ohne Internet geht es ohne Pin weiter
            gut = next((t for t in treffer if t["sicher"]), None)
            if gut and self.daten["einsaetze"].get(e["id"]) is e and e["adresse"] == adresse and not e["geo"]:
                e["geo"] = {k: gut[k] for k in ("lat", "lon", "art")}
                self._einsatz_neu(e)

        self.eintrag.async_create_background_task(self.hass, los(), "eafuest Adresse suchen")

    @callback
    def meldung_vermerken(self, e: dict[str, Any], z: dict[str, Any], meldung: dict[str, Any]) -> None:
        """Festhalten, wann das Tablet zuletzt gerufen wurde."""
        z["meldung"] = meldung
        self._einsatz_neu(e)

    @callback
    def erinnern(self, einsatz: str, einheit_id: str) -> None:
        """Noch einmal um Antwort bitten, auch nach der letzten Wiederholung."""
        e = self._einsatz(einsatz)
        z = next((z for z in e["zuweisungen"] if z["e"] == einheit_id), None)
        if z is None or not self.wartet(z):
            raise Fehler("Diese Einheit hat schon geantwortet")
        if self.melder.ziel(self._einheit(einheit_id)) is None and not self.push.anzahl(einheit_id):
            raise Fehler(
                "Für diese Einheit ist kein Gerät hinterlegt und kein Handy hat Benachrichtigungen an"
            )
        z["meldung"] = None
        self._einsatz_neu(e)
        self.melder.anstossen()

    @callback
    def postfach_melden(self, **stand: Any) -> None:
        """Neuer Stand des Postfachs."""
        vorher = {k: v for k, v in self.postfach.items() if k != "geprueft"}
        self.postfach = {**self.postfach, **stand}
        self._sende("postfach", postfach=self.postfach)
        if vorher != {k: v for k, v in self.postfach.items() if k != "geprueft"}:
            async_dispatcher_send(self.hass, SIGNAL)

    # --- Einsätze ---------------------------------------------------------------

    def _einsatz(self, kennung: str) -> dict[str, Any]:
        if (e := self.daten["einsaetze"].get(kennung)) is None:
            raise Fehler("Diesen Einsatz gibt es nicht mehr")
        return e

    @staticmethod
    def _verlauf(einsatz: dict[str, Any], art: str, von: str, zeit: str | None = None, **mehr: Any) -> None:
        einsatz["verlauf"].append({"t": zeit or jetzt(), "art": art, "von": von, **mehr})

    @callback
    def protokoll_aufnehmen(self, p: Protokoll, quelle: str, von: str) -> tuple[str, dict[str, Any] | None]:
        """Ausgewertetes Protokoll als Einsatz anlegen oder vorhandenen ergänzen."""
        soll = (self.eintrag.data.get(CONF_ORGANISATION) or "").strip().casefold()
        if soll and quelle == "mail" and p.organisation and soll not in p.organisation.casefold():
            return "fremd", None
        if p.nummer:
            if p.nummer in self.daten["geloescht"] and quelle == "mail":
                return "geloescht", None
            for e in self.daten["einsaetze"].values():
                if e["nummer"] == p.nummer:
                    return self._ergaenzen(e, p, von)
        zeit = dt_util.parse_datetime(p.zeit) if p.zeit else None
        werte = {k: v for k, v in p.als_dict().items() if k in FELDER}
        einsatz = self._anlegen(
            {
                **werte,
                "nummer": p.nummer,
                "organisation": p.organisation,
                "pruefen": p.pruefen,
                "zeit": dt_util.as_utc(zeit).isoformat(timespec="seconds") if zeit else None,
            },
            quelle,
            von,
        )
        return "neu", einsatz

    def _ergaenzen(self, e: dict[str, Any], p: Protokoll, von: str) -> tuple[str, dict[str, Any]]:
        """Dasselbe Protokoll kam noch einmal, etwa mit neuen Lagemeldungen."""
        anders = []
        for feld in FELDER:
            neu = getattr(p, feld)
            # Was die EAFüSt von Hand geändert hat, bleibt stehen.
            if neu and neu != e.get(feld) and feld not in e.get("von_hand", []):
                e[feld] = neu
                anders.append(feld)
        if not anders:
            return "bekannt", e
        e["ort"] = ort_aus(e["adresse"])
        if "adresse" in anders and e["geo"] and e["geo"]["art"] != "pin":
            e["geo"] = None
        self._verlauf(e, "protokoll", von, text="Neues Protokoll mit geänderten Angaben")
        self._einsatz_neu(e)
        self._ort_suchen(e)
        return "ergaenzt", e

    @callback
    def _anlegen(self, werte: dict[str, Any], quelle: str, von: str) -> dict[str, Any]:
        einsatz: dict[str, Any] = {
            "id": secrets.token_hex(6),
            "nummer": "",
            "organisation": "",
            "pruefen": False,
            "bf": False,
            "geo": None,
            "plan": None,
            "alarm": None,
            **dict.fromkeys(FELDER_HAND, ""),
            **werte,
            "eingang": jetzt(),
            "quelle": quelle,
            "text_extern": None,
            "von_hand": [],
            "zuweisungen": [],
            "verlauf": [],
            "bilder": [],
            "erledigt": None,
        }
        einsatz["zeit"] = einsatz.get("zeit") or einsatz["eingang"]
        einsatz["ort"] = ort_aus(einsatz["adresse"])
        einsatz["nr"] = 0 if einsatz["plan"] else self._naechste_nr(einsatz["bf"])
        self._verlauf(einsatz, "geplant" if einsatz["plan"] else "eingang", von)
        self.daten["einsaetze"][einsatz["id"]] = einsatz
        self._einsatz_neu(einsatz)
        if einsatz["plan"]:
            self._plan_stellen()
        else:
            self._melde_neu(einsatz)
        self._ort_suchen(einsatz)
        return einsatz

    async def pdf_lesen(self, daten: bytes, quelle: str, von: str) -> tuple[str, dict[str, Any] | None]:
        """PDF auswerten und aufnehmen."""
        p = await self.hass.async_add_executor_job(lies_protokoll, daten)
        return self.protokoll_aufnehmen(p, quelle, von)

    @callback
    def unlesbar_aufnehmen(self, betreff: str, datei: str, von: str) -> None:
        """Einsatzmail, deren PDF sich nicht auswerten lässt, trotzdem zeigen."""
        self._anlegen(
            {
                "stichwort": _kurz(betreff, 250) or "Einsatzmail nicht lesbar",
                "alarmtext": f"Das PDF „{_kurz(datei, 120)}“ ließ sich nicht auswerten. Bitte die Mail ansehen.",
                "pruefen": True,
            },
            "mail",
            von,
        )

    @callback
    def einsatz_von_hand(
        self,
        werte: dict[str, Any],
        von: str,
        *,
        bf: bool = False,
        einheiten: Iterable[str] = (),
        plan: dict[str, Any] | None = None,
        durchsage: bool | None = None,
    ) -> dict[str, Any]:
        """Einsatz ohne Mail anlegen, sofort zuweisen oder für später planen."""
        rein = {k: _kurz(werte.get(k), n) for k, n in FELDER_HAND.items()}
        if not rein["stichwort"]:
            raise Fehler("Bitte ein Stichwort eingeben")
        ids = self._passende(einheiten, bf)
        e = self._anlegen(
            {
                **rein,
                "bf": bf,
                "geo": self._geo(werte.get("geo")),
                "plan": None if plan is None else self._plan(plan, ids, durchsage, bf),
            },
            "hand",
            von,
        )
        if ids and plan is None:
            self.zuweisen(e["id"], ids, von, durchsage=durchsage)
        return e

    def _plan(self, plan: dict[str, Any], ids: list[str], durchsage: bool | None, bf: bool) -> dict[str, Any]:
        return {
            "zeit": self._planzeit(plan.get("zeit")),
            "einheiten": ids,
            "durchsage": self._auto(bf) if durchsage is None else durchsage,
            "verpasst": False,
        }

    def _auto(self, bf: bool) -> bool:
        return self.einstellungen["auto_bf" if bf else "auto_echt"]

    def _passende(self, einheiten: Iterable[str], bf: bool) -> list[str]:
        """Zu Übungen Übungseinheiten, eigene Fahrzeuge und Außenorte, zu echten Einsätzen nie Übungseinheiten."""
        aus = []
        for k in dict.fromkeys(einheiten):
            u = self._einheit(k)
            if not self._darf(u, bf):
                raise Fehler(
                    f"„{u['name']}“ kann an einer Übung nicht teilnehmen. "
                    "Möglich sind Übungseinheiten, die eigenen Fahrzeuge und die Außenorte."
                    if bf
                    else f"„{u['name']}“ gehört zum Berufsfeuerwehrtag und passt hier nicht"
                )
            aus.append(u["id"])
        return aus

    @callback
    def einsatz_aendern(
        self,
        kennung: str,
        werte: dict[str, Any],
        von: str,
        *,
        einheiten: Iterable[str] | None = None,
        plan: dict[str, Any] | None = None,
        durchsage: bool | None = None,
    ) -> None:
        """Angaben berichtigen, bei geplanten Einsätzen auch Zeit und Einheiten."""
        e = self._einsatz(kennung)
        if not _kurz(werte.get("stichwort", e["stichwort"]), 250):
            raise Fehler("Das Stichwort darf nicht leer sein")
        anders = False
        if plan is not None:
            if not e["plan"]:
                raise Fehler("Dieser Einsatz ist inzwischen alarmiert")
            ids = e["plan"]["einheiten"] if einheiten is None else self._passende(einheiten, e["bf"])
            e["plan"] = self._plan(plan, ids, durchsage, e["bf"])
            anders = True
        if "geo" in werte and (geo := self._geo(werte["geo"])) != e["geo"]:
            e["geo"] = geo
            anders = True
        elif (
            "adresse" in werte
            and _kurz(werte["adresse"], 250) != e["adresse"]
            and e["geo"]
            and e["geo"]["art"] != "pin"
            and "geo" not in werte
        ):
            e["geo"] = None
        for feld, laenge in FELDER_HAND.items():
            if feld in werte and (neu := _kurz(werte[feld], laenge)) != e[feld]:
                e[feld] = neu
                anders = True
                if feld not in e["von_hand"]:
                    e["von_hand"].append(feld)
        if "text_extern" in werte:
            neu = werte["text_extern"]
            neu = None if neu is None else _kurz(neu, 4000)
            if neu != e["text_extern"]:
                e["text_extern"] = neu
                anders = True
        if anders:
            e["ort"] = ort_aus(e["adresse"])
            e["pruefen"] = False
            self._verlauf(e, "geaendert", von)
            self._einsatz_neu(e)
            self._plan_stellen()
            self._ort_suchen(e)

    @callback
    def zuweisen(self, kennung: str, einheiten: list[str], von: str, durchsage: bool | None = None) -> None:
        """Genau diese Einheiten sollen dem Einsatz zugewiesen sein."""
        e = self._einsatz(kennung)
        if e["plan"]:
            raise Fehler("Dieser Einsatz ist noch geplant. Bitte zuerst alarmieren.")
        soll = self._passende(einheiten, e["bf"])
        # Wer abgelehnt hat und wieder gewählt wird, wird neu gefragt.
        ist = [z["e"] for z in e["zuweisungen"] if not (self.abgelehnt(z) and z["e"] in soll)]
        dazu = [k for k in soll if k not in ist]
        weg = [k for k in ist if k not in soll]
        if not dazu and not weg:
            return
        for z in e["zuweisungen"]:
            if z["e"] in weg and z["status"] != FERTIG and not self.abgelehnt(z):
                self.melder.weg(e, z, zurueckgezogen=True)
        e["zuweisungen"] = [z for z in e["zuweisungen"] if z["e"] in soll and z["e"] not in dazu]
        for k in weg:
            self._verlauf(e, "abgezogen", von, e=k)
        for k in dazu:
            t = jetzt()
            e["zuweisungen"].append(
                {
                    "e": k,
                    "seit": t,
                    "zeit": t,
                    "status": None,
                    "t3": None,
                    "t4": None,
                    "ende": None,
                    "antwort": None,
                    "meldung": None,
                }
            )
            self._verlauf(e, "zugewiesen", von, e=k)
        if dazu:
            e["alarm"] = jetzt()
        if dazu and e["erledigt"]:
            e["erledigt"] = None
        elif weg:
            self._abschluss_pruefen(e, von)
        self._einsatz_neu(e)
        for k in dazu:
            einheit = self._einheit(k)
            self.hass.bus.async_fire(
                EREIGNIS_ZUGEWIESEN,
                {
                    "einheit": einheit["name"],
                    "art": einheit["art"],
                    "uebung": e["bf"],
                    **{f: e[f] for f in ("id", "nummer", "stichwort", "adresse", "alarmtext")},
                },
            )
        if dazu:
            self.melder.anstossen()
            self.monitor.alarmiert(e)
            if self._auto(e["bf"]) if durchsage is None else durchsage:
                if not (e["bf"] and self.daten["bf"]["pause"]) and not self.monitor.echt():
                    self.durchsage.im_hintergrund(
                        self._ansage(e, [self._name(z) for z in e["zuweisungen"] if z["e"] in dazu])
                    )

    def _abschluss_pruefen(self, e: dict[str, Any], von: str) -> None:
        """Haben alle Einheiten beendet, ist der Einsatz erledigt."""
        aktiv = [z for z in e["zuweisungen"] if not self.abgelehnt(z)]
        if not e["erledigt"] and aktiv and all(z["status"] == FERTIG for z in aktiv):
            e["erledigt"] = jetzt()
            self._verlauf(e, "erledigt", von)

    @callback
    def erledigt(self, kennung: str, fertig: bool, von: str) -> None:
        """Einsatz von Hand schließen oder wieder öffnen."""
        e = self._einsatz(kennung)
        if e["plan"]:
            raise Fehler("Dieser Einsatz ist noch geplant")
        if bool(e["erledigt"]) == fertig:
            return
        e["erledigt"] = jetzt() if fertig else None
        for z in e["zuweisungen"]:
            if self.abgelehnt(z):
                continue
            if fertig and self.wartet(z):
                self.melder.weg(e, z)
            if fertig and z["status"] != FERTIG:
                z.update(status=FERTIG, zeit=e["erledigt"], ende=e["erledigt"])
            elif not fertig and z["status"] == FERTIG:
                z.update(status=None, zeit=jetzt(), ende=None)
                z["antwort"] = z.get("antwort") or {"art": "ja", "zeit": jetzt(), "von": von}
        self._verlauf(e, "erledigt" if fertig else "geoeffnet", von)
        self._einsatz_neu(e)

    @callback
    def loeschen(self, kennung: str) -> None:
        """Einsatz endgültig entfernen."""
        e = self._einsatz(kennung)
        for z in e["zuweisungen"]:
            if self.wartet(z) and not e["erledigt"]:
                self.melder.weg(e, z)
        del self.daten["einsaetze"][kennung]
        if e["nummer"]:
            self.daten["geloescht"] = [*self.daten["geloescht"], e["nummer"]][-1000:]
        if e["plan"]:
            self._plan_stellen()
        self._merken()
        self._sende("weg", id=kennung)
        if e["bilder"]:
            self.hass.async_create_background_task(
                self.bilder.einsatz_loeschen(kennung), "eafuest Bilder löschen"
            )

    @callback
    def notiz(self, kennung: str, text: str, an_einheiten: bool, von: str) -> None:
        """Eintrag der EAFüSt, wahlweise für die zugewiesenen Einheiten sichtbar."""
        if not (rein := _kurz(text, 1000)):
            raise Fehler("Der Text ist leer")
        e = self._einsatz(kennung)
        self._verlauf(e, "hinweis" if an_einheiten else "notiz", von, text=rein)
        self._einsatz_neu(e)

    # --- Bilder -------------------------------------------------------------------

    async def bild_aufnehmen(
        self,
        einsatz: str,
        daten: bytes,
        von: str,
        *,
        einheit: str | None,
        zeit: str | None = None,
        kennung: str | None = None,
        extern: bool = False,
    ) -> dict[str, Any]:
        """Bild zu einem Einsatz ablegen."""
        e = self._einsatz(einsatz)
        wer = self._einheit(einheit) if einheit else None
        z = next((z for z in e["zuweisungen"] if z["e"] == einheit), None)
        if wer and z is None:
            raise Fehler("Dieser Einsatz ist der Einheit nicht mehr zugewiesen")
        if kennung and kennung in self.daten["kennungen"]:
            return {"doppelt": True}
        eigene = sum(b["e"] == einheit for b in e["bilder"])
        if len(e["bilder"]) >= BILDER_JE_EINSATZ or (extern and eigene >= BILDER_JE_EXTERNER_EINHEIT):
            raise Fehler("Zu diesem Einsatz gibt es schon zu viele Bilder")
        try:
            bild = await self.bilder.speichern(e["id"], daten)
        except BildFehler as err:
            raise Fehler(str(err)) from err
        except OSError as err:
            _LOGGER.error("Bild nicht gespeichert: %s", err)
            raise Fehler("Das Bild ließ sich nicht speichern") from err
        if self.daten["einsaetze"].get(e["id"]) is not e or self._schon_da(kennung):
            # Während des Speicherns gelöscht oder doppelt gesendet.
            await self.bilder.loeschen(e["id"], bild)
            return {"doppelt": True}
        wann = self._zeit(zeit)
        if wer and z and self.wartet(z):
            self._antwort(wer, e, z, "ja", "", wann, von)
        e["bilder"].append({"id": bild, "t": wann, "e": einheit, "von": von})
        e["bilder"].sort(key=lambda b: b["t"])
        self._verlauf(e, "bild", von, wann, **({"e": einheit} if einheit else {}))
        e["verlauf"].sort(key=lambda v: v["t"])
        self._einsatz_neu(e)
        self.hass.bus.async_fire(
            EREIGNIS_BILD,
            {
                "einheit": wer["name"] if wer else None,
                "id": e["id"],
                "bild": bild,
                "stichwort": e["stichwort"],
            },
        )
        return {"id": bild}

    def eigenes_bild(self, einsatz: str, bild: str, einheit: str) -> bool:
        """Ob die Einheit dieses Bild aufgenommen hat und der Einsatz ihr noch gehört."""
        e = self.daten["einsaetze"].get(einsatz)
        return (
            e is not None
            and any(z["e"] == einheit for z in e["zuweisungen"])
            and any(b["id"] == bild and b["e"] == einheit for b in e["bilder"])
        )

    async def bild_loeschen(self, einsatz: str, bild: str, von: str, einheit: str | None) -> None:
        """Bild entfernen; eine Einheit nur ihre eigenen, die EAFüSt (ohne Einheit) alle."""
        e = self._einsatz(einsatz)
        if einheit is not None and not self.eigenes_bild(einsatz, bild, einheit):
            raise Fehler("Dieses Bild gehört nicht zu deiner Einheit")
        if not any(b["id"] == bild for b in e["bilder"]):
            raise Fehler("Dieses Bild gibt es nicht mehr")
        e["bilder"] = [b for b in e["bilder"] if b["id"] != bild]
        self._verlauf(e, "bild_weg", von, **({"e": einheit} if einheit else {}))
        self._einsatz_neu(e)
        await self.bilder.loeschen(e["id"], bild)

    # --- Meldungen der Einheiten --------------------------------------------------

    def _zeit(self, zeit: str | None) -> str:
        """Uhrzeit vom Gerät übernehmen, wenn sie glaubhaft ist (Funkloch)."""
        wann = dt_util.parse_datetime(zeit) if zeit else None
        if wann is None:
            return jetzt()
        if wann.tzinfo is None:
            wann = dt_util.as_utc(wann)
        alt = dt_util.utcnow() - wann
        if not timedelta(minutes=-1) <= alt <= timedelta(hours=24):
            return jetzt()
        return min(dt_util.as_utc(wann), dt_util.utcnow()).isoformat(timespec="seconds")

    def _schon_da(self, kennung: str | None) -> bool:
        """Doppelt gesendete Meldungen erkennen."""
        if not kennung:
            return False
        if kennung in self.daten["kennungen"]:
            return True
        self.daten["kennungen"] = [*self.daten["kennungen"], kennung][-1500:]
        return False

    @callback
    def melden(
        self,
        einheit_id: str,
        von: str,
        *,
        einsatz: str | None = None,
        status: int | None = None,
        fertig: bool = False,
        text: str | None = None,
        zeit: str | None = None,
        kennung: str | None = None,
        antwort: str | None = None,
        nur_zugewiesen: bool = False,
    ) -> None:
        """Antwort, Status oder Rückmeldung einer Einheit."""
        einheit = self._einheit(einheit_id)
        e = self._einsatz(einsatz) if einsatz else None
        z = next((z for z in e["zuweisungen"] if z["e"] == einheit_id), None) if e else None
        if e and z is None:
            raise Fehler(
                "Dieser Einsatz ist der Einheit nicht mehr zugewiesen"
                if nur_zugewiesen
                else "Diese Einheit ist dem Einsatz nicht zugewiesen"
            )
        rein = _kurz(text, 1000)
        if status is None and not rein and antwort is None:
            raise Fehler("Status oder Text fehlt")
        if antwort is not None and (antwort not in ("ja", "nein") or e is None):
            raise Fehler("Diese Antwort gibt es nicht")
        if status is not None and status not in STATUS_TEXT:
            raise Fehler("Diesen Status gibt es nicht")
        if status in (3, 4) and e is None:
            raise Fehler(f"Status {status} geht nur zu einem Einsatz")
        if rein and e is None:
            raise Fehler("Eine Rückmeldung gehört zu einem Einsatz")
        if self._schon_da(kennung):
            return
        wann = self._zeit(zeit)
        if e and z:
            # Wer Status oder Rückmeldung gibt, hat den Einsatz zur Kenntnis genommen.
            if antwort is None and (self.wartet(z) or (self.abgelehnt(z) and status in (3, 4))):
                antwort = "ja"
            if antwort:
                self._antwort(einheit, e, z, antwort, rein if antwort == "nein" else "", wann, von)
                if antwort == "nein":
                    rein, status = "", None
        if status is not None:
            self._status(einheit, status, wann, e, z, fertig, von)
        if rein and e:
            self._verlauf(e, "rueckmeldung", von, wann, e=einheit_id, text=rein)
            self.hass.bus.async_fire(
                EREIGNIS_RUECKMELDUNG,
                {
                    "einheit": einheit["name"],
                    "text": rein,
                    "id": e["id"],
                    "stichwort": e["stichwort"],
                    "adresse": e["adresse"],
                },
            )
        if e:
            e["verlauf"].sort(key=lambda v: v["t"])
            self._einsatz_neu(e)

    def _antwort(
        self,
        einheit: dict[str, Any],
        e: dict[str, Any],
        z: dict[str, Any],
        art: str,
        grund: str,
        wann: str,
        von: str,
    ) -> None:
        """„Verstanden“ oder „Nicht möglich“."""
        alt = z.get("antwort")
        if z["status"] == FERTIG or (alt and (alt["art"] == art or alt["zeit"] > wann)):
            return
        z["antwort"] = {"art": art, "zeit": wann, "von": von, **({"grund": grund} if grund else {})}
        if art == "nein":
            z.update(status=None, zeit=max(wann, z["zeit"]))
            if einheit.get("einsatz") == e["id"]:
                einheit["einsatz"] = None
        self._verlauf(
            e, "antwort", von, wann, e=einheit["id"], antwort=art, **({"text": grund} if grund else {})
        )
        self.melder.weg(e, z)
        if art == "nein":
            self._abschluss_pruefen(e, von)
        self.hass.bus.async_fire(
            EREIGNIS_ANTWORT,
            {
                "einheit": einheit["name"],
                "antwort": art,
                "grund": grund,
                "id": e["id"],
                "stichwort": e["stichwort"],
                "adresse": e["adresse"],
            },
        )

    def _status(
        self,
        einheit: dict[str, Any],
        status: int,
        wann: str,
        e: dict[str, Any] | None,
        z: dict[str, Any] | None,
        fertig: bool,
        von: str,
    ) -> None:
        if status in (0, 5):
            einheit["sprechwunsch"] = {"status": status, "zeit": wann, "einsatz": e["id"] if e else None}
        elif wann >= (einheit.get("status_zeit") or ""):
            # Eine nachgesendete ältere Meldung überschreibt keinen neueren Status.
            einheit.update(
                status=status, status_zeit=wann, einsatz=e["id"] if e and status in (3, 4) else None
            )
            if (s := einheit.get("sprechwunsch")) and s["zeit"] <= wann:
                einheit["sprechwunsch"] = None
        if e is not None and z is not None:
            ende = fertig and status in (1, 2)
            self._verlauf(
                e, "status", von, wann, e=einheit["id"], status=status, **({"fertig": True} if ende else {})
            )
            if status in (3, 4):
                z[f"t{status}"] = z[f"t{status}"] or wann
            if wann >= z["zeit"]:
                if status in (3, 4):
                    z.update(status=status, zeit=wann, ende=None)
                    if e["erledigt"]:
                        e["erledigt"] = None
                        self._verlauf(e, "geoeffnet", von)
                elif ende:
                    z.update(status=FERTIG, zeit=wann, ende=wann)
                    self._abschluss_pruefen(e, von)
                elif status in (1, 2) and z["status"] in (3, 4):
                    z.update(status=None, zeit=wann)
        self._einheiten_neu()
        self.hass.bus.async_fire(
            EREIGNIS_STATUS,
            {
                "einheit": einheit["name"],
                "status": status,
                "bedeutung": STATUS_TEXT[status],
                "id": e["id"] if e else None,
                "stichwort": e["stichwort"] if e else None,
            },
        )

    @callback
    def quittieren(self, einheit_id: str) -> None:
        """Sprechwunsch erledigt."""
        self._einheit(einheit_id)["sprechwunsch"] = None
        self._einheiten_neu()

    # --- Einheiten ------------------------------------------------------------------

    @staticmethod
    def _neue_einheit(name: str, art: str) -> dict[str, Any]:
        return {
            "id": secrets.token_hex(4),
            "name": name,
            "art": art,
            "status": 2,
            "status_zeit": None,
            "einsatz": None,
            "sprechwunsch": None,
            "zugang": None,
            "lese": [],
            "geraet": None,
            "info": "",
        }

    def einheit_oder_nichts(self, kennung: str) -> dict[str, Any] | None:
        """Einheit zur Kennung."""
        return next((e for e in self.daten["einheiten"] if e["id"] == kennung), None)

    def _einheit(self, kennung: str) -> dict[str, Any]:
        if (e := self.einheit_oder_nichts(kennung)) is None:
            raise Fehler("Diese Einheit gibt es nicht mehr")
        return e

    async def testmeldung(self, kennung: str) -> str:
        """Testmeldung an das Gerät der Einheit und an ihre Handys."""
        return await self.melder.test(self._einheit(kennung))

    # --- Benachrichtigungen aufs Handy -------------------------------------------------

    @callback
    def push_an(self, wer: Zugriff, abo: Any) -> None:
        """Ein angemeldetes Gerät schaltet Benachrichtigungen ein."""
        try:
            anders = self.push.an(wer, abo)
        except ValueError as err:
            raise Fehler(str(err)) from err
        if anders:
            self.push_geaendert()

    @callback
    def push_aus(self, wer: Zugriff, endpunkt: str) -> None:
        """Ein Gerät schaltet sie wieder aus."""
        if self.push.aus(wer, endpunkt):
            self.push_geaendert()

    @callback
    def push_geaendert(self) -> None:
        """Speichern und der EAFüSt zeigen, welche Einheit jetzt aufs Handy erreichbar ist."""
        self._einheiten_neu()

    def _name_pruefen(self, name: Any, ausser: str | None = None) -> str:
        rein = _kurz(name, 60)
        if not rein:
            raise Fehler("Bitte einen Namen eingeben")
        if any(
            e["name"].casefold() == rein.casefold() and e["id"] != ausser for e in self.daten["einheiten"]
        ):
            raise Fehler(f"„{rein}“ gibt es schon")
        return rein

    @callback
    def einheit_anlegen(self, name: str, art: str, info: str = "") -> str:
        """Neue Einheit."""
        if art not in ARTEN:
            raise Fehler("Unbekannte Art")
        einheit = self._neue_einheit(self._name_pruefen(name), art)
        einheit["info"] = _kurz(info, 120)
        self.daten["einheiten"].append(einheit)
        self._einheiten_neu()
        return einheit["id"]

    @callback
    def einheit_aendern(
        self,
        kennung: str,
        name: str | None,
        art: str | None,
        geraet: str | None = None,
        info: str | None = None,
    ) -> None:
        """Umbenennen, andere Art oder anderes Gerät („auto“ erkennt es selbst, „“ schaltet ab)."""
        einheit = self._einheit(kennung)
        if name is not None:
            einheit["name"] = self._name_pruefen(name, kennung)
        if art is not None:
            if art not in ARTEN:
                raise Fehler("Unbekannte Art")
            if (art == ART_BF) != (einheit["art"] == ART_BF):
                raise Fehler("Einheiten des Berufsfeuerwehrtags lassen sich nicht umwandeln")
            einheit["art"] = art
        if geraet is not None:
            if geraet not in ("", "auto") and geraet not in self.melder.geraete():
                raise Fehler("Dieses Gerät gibt es nicht")
            if geraet and einheit["art"] == ART_BF:
                raise Fehler("Übungseinsätze gehen nicht auf Fahrzeug-Tablets")
            einheit["geraet"] = None if geraet == "auto" else geraet
        if info is not None:
            einheit["info"] = _kurz(info, 120)
        self._einheiten_neu()

    @callback
    def einheit_loeschen(self, kennung: str) -> None:
        """Nur ohne laufenden Einsatz."""
        einheit = self._einheit(kennung)
        for e in self.daten["einsaetze"].values():
            if not e["erledigt"] and any(
                z["e"] == kennung and z["status"] != FERTIG and not self.abgelehnt(z)
                for z in e["zuweisungen"]
            ):
                raise Fehler(f"„{einheit['name']}“ hat noch einen offenen Einsatz ({e['stichwort']})")
        # Im Verlauf alter Einsätze bleibt der Name lesbar.
        for e in self.daten["einsaetze"].values():
            for v in e["verlauf"]:
                if v.get("e") == kennung:
                    v["name"] = einheit["name"]
            for z in e["zuweisungen"]:
                if z["e"] == kennung:
                    z["name"] = einheit["name"]
            if e["plan"] and kennung in e["plan"]["einheiten"]:
                e["plan"]["einheiten"].remove(kennung)
                self._einsatz_neu(e)
        self._abmelden(kennung)
        self.daten["einheiten"].remove(einheit)
        self._einheiten_neu()

    @callback
    def rueckmeldungen_setzen(self, liste: list[str]) -> None:
        """Vordefinierte Rückmeldungen."""
        self.daten["rueckmeldungen"] = list(dict.fromkeys(t for r in liste if (t := _kurz(r, 120))))[:60]
        self._merken()
        self._sende("rueckmeldungen", rueckmeldungen=self.daten["rueckmeldungen"])

    # --- Zugang ohne HA-Anmeldung --------------------------------------------------

    async def zugang_setzen(
        self,
        kennung: str,
        passwort: str | None,
        tage: int | None,
        neuer_link: bool,
        *,
        lese: str | None = None,
        name: str | None = None,
        ohne: bool = False,
    ) -> dict[str, Any]:
        """Link anlegen oder Passwort, Dauer und Link erneuern. Alte Anmeldungen enden.

        „lese“ meint einen Nur-Lese-Link der Einheit, „neu“ legt einen weiteren an.
        """
        einheit = self._einheit(kennung)
        if lese == "neu":
            if len(einheit["lese"]) >= LESE_LINKS_JE_EINHEIT:
                raise Fehler(f"Mehr als {LESE_LINKS_JE_EINHEIT} Nur-Lese-Links gehen nicht")
            alt = None
        else:
            alt = self._lese(einheit, lese) if lese else einheit.get("zugang")
        if ohne and einheit["art"] != ART_BF:
            raise Fehler("Ohne Passwort geht es nur beim Berufsfeuerwehrtag")
        if passwort is None and not ohne and not (alt and alt.get("wert")):
            raise Fehler("Für diesen Zugang ist ein Passwort nötig")
        neu = dict(alt or {"angelegt": jetzt(), "zuletzt": None})
        if ohne:
            neu["wert"] = neu["salz"] = None
        elif passwort is not None:
            if len(passwort) < PASSWORT_MINDESTENS:
                raise Fehler(f"Das Passwort braucht mindestens {PASSWORT_MINDESTENS} Zeichen")
            if len(passwort) > 200:
                raise Fehler("Das Passwort ist zu lang")
            salz = secrets.token_bytes(16)
            async with self._scrypt:
                neu["wert"] = await self.hass.async_add_executor_job(_pruefwert, passwort, salz)
            neu["salz"] = salz.hex()
        if alt is None or neuer_link:
            neu["token"] = secrets.token_urlsafe(24)
        neu["aktiv"] = True
        neu["bis"] = (dt_util.utcnow() + timedelta(days=tage)).isoformat(timespec="seconds") if tage else None
        if lese:
            neu.setdefault("id", secrets.token_hex(4))
            neu["name"] = _kurz(name, 60) or neu.get("name") or f"Mitlesen {len(einheit['lese']) + 1}"
            # Während der Prüfwert berechnet wurde, kann sich die Liste geändert haben.
            if alt is None:
                einheit["lese"].append(neu)
            else:
                einheit["lese"] = [neu if z["id"] == neu["id"] else z for z in einheit["lese"]]
        else:
            einheit["zugang"] = neu
        if passwort is not None or neuer_link or ohne:
            self._abmelden(kennung, neu.get("id"))
        self._einheiten_neu()
        return neu

    @staticmethod
    def _lese(einheit: dict[str, Any], lese: str) -> dict[str, Any]:
        if (z := next((z for z in einheit["lese"] if z["id"] == lese), None)) is None:
            raise Fehler("Diesen Link gibt es nicht mehr")
        return z

    def zugang_zeigen(self, kennung: str, lese: str | None = None) -> dict[str, Any]:
        """Zugang zum erneuten Teilen."""
        einheit = self._einheit(kennung)
        zugang = self._lese(einheit, lese) if lese else einheit.get("zugang")
        if not zugang:
            raise Fehler("Für diese Einheit gibt es noch keinen Zugang")
        return zugang

    @callback
    def zugang_sperren(self, kennung: str, lese: str | None = None, loeschen: bool = False) -> None:
        """Link sofort ungültig machen, offene Anmeldungen enden."""
        einheit = self._einheit(kennung)
        zugang = self._lese(einheit, lese) if lese else einheit.get("zugang")
        if zugang:
            zugang["aktiv"] = False
            if lese and loeschen:
                einheit["lese"].remove(zugang)
        self._abmelden(kennung, lese)
        self._einheiten_neu()

    def _abmelden(self, kennung: str, lese: str | None | bool = True) -> None:
        """Anmeldungen beenden: alle der Einheit oder nur die eines Links.

        Mit der Anmeldung enden auch die Benachrichtigungen aufs Handy, die darüber eingeschaltet wurden.
        """
        self.daten["sitzungen"] = {
            k: s
            for k, s in self.daten["sitzungen"].items()
            if s["e"] != kennung or (lese is not True and s.get("l") != lese)
        }
        self.push.abmelden(kennung, lese)

    def zugriff(self, token: str) -> Zugriff | None:
        """Einheit zu einem gültigen Link."""
        for e in self.daten["einheiten"]:
            for z in (e.get("zugang"), *e["lese"]):
                if z and hmac.compare_digest(z["token"].encode(), token.encode()):
                    if not z["aktiv"] or (z["bis"] and z["bis"] < jetzt()):
                        return None
                    return Zugriff(e, z, "id" in z)
        return None

    async def passwort_stimmt(self, wer: Zugriff, passwort: str) -> bool:
        """Passwort prüfen, ohne HA dabei aufzuhalten."""
        if wer.offen:
            return True
        async with self._scrypt:
            wert = await self.hass.async_add_executor_job(
                _pruefwert, passwort[:200], bytes.fromhex(wer.zugang["salz"])
            )
        return hmac.compare_digest(wert, wer.zugang["wert"])

    @callback
    def sitzung_beginnen(self, wer: Zugriff) -> str:
        """Anmeldung merken; gespeichert wird nur der Prüfwert."""
        schluessel = secrets.token_urlsafe(32)
        t = jetzt()
        gueltig = {k: s for k, s in self.daten["sitzungen"].items() if s["bis"] > t}
        eigene = sorted((s["bis"], k) for k, s in gueltig.items() if s["e"] == wer.einheit["id"])
        for _, k in eigene[:-49]:
            del gueltig[k]
        gueltig[self._sitzung_wert(schluessel)] = {
            "e": wer.einheit["id"],
            "l": wer.zugang.get("id"),
            "seit": t,
            "bis": (dt_util.utcnow() + timedelta(hours=SITZUNG_STUNDEN)).isoformat(timespec="seconds"),
        }
        self.daten["sitzungen"] = gueltig
        wer.zugang["zuletzt"] = t
        self._einheiten_neu()
        return schluessel

    @staticmethod
    def _sitzung_wert(schluessel: str) -> str:
        return hashlib.sha256(schluessel.encode()).hexdigest()

    def sitzung_pruefen(self, wer: Zugriff, schluessel: str | None) -> bool:
        """Ob die Anmeldung zu diesem Link gehört und noch gilt."""
        if not wer.offen:
            if not schluessel:
                return False
            s = self.daten["sitzungen"].get(self._sitzung_wert(schluessel))
            if (
                s is None
                or s["e"] != wer.einheit["id"]
                or s.get("l") != wer.zugang.get("id")
                or s["bis"] < jetzt()
            ):
                return False
            # Wer die Seite offen hat, bleibt angemeldet, höchstens aber drei Tage.
            if not _vor(s["seit"], timedelta(hours=SITZUNG_HOECHSTENS - SITZUNG_STUNDEN)):
                neu = dt_util.utcnow() + timedelta(hours=SITZUNG_STUNDEN)
                if (alt := dt_util.parse_datetime(s["bis"])) and neu - alt > timedelta(hours=1):
                    s["bis"] = neu.isoformat(timespec="seconds")
                    self._merken()
        if _vor(wer.zugang["zuletzt"], timedelta(minutes=5)):
            wer.zugang["zuletzt"] = jetzt()
            self._einheiten_neu()
        return True

    @callback
    def sitzung_beenden(self, schluessel: str | None) -> None:
        """Abmelden."""
        if schluessel and self.daten["sitzungen"].pop(self._sitzung_wert(schluessel), None):
            self._merken()

    def _text_extern(self, e: dict[str, Any], eigener: bool = True) -> str:
        if eigener and e["text_extern"] is not None:
            return e["text_extern"]
        teile = [e["alarmtext"], e["zusatz"], e["lagemeldungen"]]
        return ohne_melder("\n".join(t for t in teile if t and t != e["stichwort"]))

    def fuer_extern(self, wer: Zugriff) -> dict[str, Any]:
        """Was eine Einheit auf ihrer Seite sieht: nur Zugewiesenes, ohne Melder."""
        einheit = wer.einheit
        eid = einheit["id"]
        einsaetze = []
        for e in self.daten["einsaetze"].values():
            z = next((z for z in e["zuweisungen"] if z["e"] == eid), None)
            if z is None:
                continue
            fertig = z["status"] == FERTIG or bool(e["erledigt"])
            if fertig and _vor(z["ende"] or e["erledigt"], EXTERN_ERLEDIGT_SICHTBAR):
                continue
            einsaetze.append(
                {
                    "id": e["id"],
                    "nummer": e["nummer"],
                    "stichwort": ohne_melder(e["stichwort"]) or "Einsatz",
                    "beschreibung": ohne_melder(e["beschreibung"]),
                    "adresse": ohne_melder(e["adresse"]),
                    "objekt": ohne_melder(e["objekt"]),
                    "text": self._text_extern(e),
                    "uebung": e["bf"],
                    "geo": e["geo"],
                    "ansage": self._ansage(e),
                    "zeit": e["zeit"],
                    "seit": z["seit"],
                    "status": FERTIG if fertig else z["status"],
                    "antwort": (z.get("antwort") or {}).get("art"),
                    "weitere": sorted(
                        self._name(x)
                        for x in e["zuweisungen"]
                        if x["e"] != eid and x["status"] != FERTIG and not self.abgelehnt(x)
                    ),
                    "bilder": [{"id": b["id"], "t": b["t"]} for b in e["bilder"] if b["e"] == eid],
                    "verlauf": [
                        {k: v[k] for k in ("t", "art", "status", "text", "fertig", "antwort") if k in v}
                        for v in e["verlauf"]
                        if v["art"] == "hinweis"
                        or (v.get("e") == eid and v["art"] in ("status", "rueckmeldung", "antwort"))
                    ],
                }
            )
        einsaetze.sort(key=lambda e: (e["status"] == FERTIG, e["antwort"] == "nein", e["seit"], e["zeit"]))
        aus = {
            "einheit": {k: einheit[k] for k in ("name", "status", "status_zeit", "sprechwunsch")},
            "einsaetze": einsaetze,
            "rueckmeldungen": self.daten["rueckmeldungen"],
            "bf": einheit["art"] == ART_BF,
            "lesen": wer.lesen,
            "offen": wer.offen,
            "pause": bool(self.daten["bf"]["pause"])
            and (einheit["art"] == ART_BF or any(x["uebung"] for x in einsaetze)),
            # Schlüssel, den der Browser zum Einschalten der Benachrichtigungen braucht
            "push": self.push.oeffentlich,
        }
        aus["summe"] = hashlib.sha256(json.dumps(aus, sort_keys=True).encode()).hexdigest()[:16]
        return aus

    def _name(self, z: dict[str, Any]) -> str:
        return next((e["name"] for e in self.daten["einheiten"] if e["id"] == z["e"]), z.get("name", "?"))

    # --- Zahlen für Sensoren ----------------------------------------------------------

    def zahl(self, *staende: str) -> int:
        """Anzahl Einsätze in diesen Ständen."""
        return sum(not e["bf"] and self.stand(e) in staende for e in self.daten["einsaetze"].values())
