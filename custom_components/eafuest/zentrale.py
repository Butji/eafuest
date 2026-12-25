"""Einsätze, Einheiten und Zugänge der EAFüSt."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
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
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .bilder import Bilder, BildFehler
from .const import (
    ARTEN,
    BILDER_JE_EINSATZ,
    BILDER_JE_EXTERNER_EINHEIT,
    CONF_DISPONENTEN,
    CONF_ORGANISATION,
    DOMAIN,
    EREIGNIS_ANTWORT,
    EREIGNIS_BILD,
    EREIGNIS_NEU,
    EREIGNIS_RUECKMELDUNG,
    EREIGNIS_STATUS,
    EREIGNIS_ZUGEWIESEN,
    FERTIG,
    SIGNAL,
    SPEICHER_VERSION,
    STANDARD_EINHEITEN,
    STANDARD_RUECKMELDUNGEN,
    STATUS_TEXT,
)
from .datenschutz import ohne_melder
from .melder import Melder
from .protokoll import Protokoll, lies_protokoll, ort_aus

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
        self.bilder = Bilder(hass)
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
        for e in daten["einsaetze"].values():
            e.setdefault("bilder", [])
            for z in e["zuweisungen"]:
                # Vor Version 0.2 gab es keine Antwort. Dafür soll jetzt kein Tablet Alarm geben.
                z.setdefault("antwort", {"art": "ja", "zeit": z["seit"], "von": "vor dem Update"})
        self.daten = daten

    @callback
    def bereit(self, _hass: HomeAssistant) -> None:
        """HA ist gestartet: Meldungen einschalten und Geräte an die Karten geben."""
        self.melder.starten()
        self._sende("geraete", geraete=self.melder.geraete())
        self._sende("einheiten")

    async def beenden(self) -> None:
        """Postfach schließen, sofort schreiben, Karten zum Neuverbinden auffordern."""
        self.melder.beenden()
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
            if art == "geraete" and not dispo:
                continue
            if art == "einheiten":
                wer({"art": art, "einheiten": self.einheiten(dispo)})
            else:
                wer({"art": art, **mehr})

    @callback
    def _einsatz_neu(self, einsatz: dict[str, Any]) -> None:
        self._merken()
        self._sende("einsatz", einsatz=self.zeige(einsatz))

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
        for e in self.daten["einheiten"]:
            rein = {k: v for k, v in e.items() if k != "zugang"}
            rein["meldet_an"] = self.melder.ziel(e)
            if dispo and (z := e.get("zugang")):
                rein["zugang"] = {k: z.get(k) for k in ("token", "aktiv", "bis", "angelegt", "zuletzt")}
            aus.append(rein)
        return aus

    def ueberblick(self, dispo: bool) -> dict[str, Any]:
        """Kompletter Stand für eine Karte, die sich gerade verbindet."""
        return {
            "art": "alles",
            "dispo": dispo,
            "einheiten": self.einheiten(dispo),
            "einsaetze": [
                self.zeige(e)
                for e in self.daten["einsaetze"].values()
                if not e["erledigt"] or not _vor(e["erledigt"], ERLEDIGT_SICHTBAR)
            ],
            "rueckmeldungen": self.daten["rueckmeldungen"],
            "postfach": self.postfach,
            "geraete": self.melder.geraete() if dispo else [],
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
        return {
            **einsatz,
            "stand": self.stand(einsatz),
            "text_automatisch": self._text_extern(einsatz, eigener=False),
        }

    @callback
    def hinweis_senden(self, text: str) -> None:
        """Kurzer Hinweis in den Karten der EAFüSt."""
        self._sende("hinweis", text=text)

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
        if self.melder.ziel(self._einheit(einheit_id)) is None:
            raise Fehler("Für diese Einheit ist kein Gerät hinterlegt")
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
        self._verlauf(e, "protokoll", von, text="Neues Protokoll mit geänderten Angaben")
        self._einsatz_neu(e)
        return "ergaenzt", e

    @callback
    def _anlegen(self, werte: dict[str, Any], quelle: str, von: str) -> dict[str, Any]:
        einsatz: dict[str, Any] = {
            "id": secrets.token_hex(6),
            "nummer": "",
            "organisation": "",
            "pruefen": False,
            **dict.fromkeys(FELDER, ""),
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
        self._verlauf(einsatz, "eingang", von)
        self.daten["einsaetze"][einsatz["id"]] = einsatz
        self._einsatz_neu(einsatz)
        self.hass.bus.async_fire(
            EREIGNIS_NEU,
            {k: einsatz[k] for k in ("id", "nummer", "stichwort", "adresse", "ort", "alarmtext", "quelle")},
        )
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
    def einsatz_von_hand(self, werte: dict[str, Any], von: str) -> dict[str, Any]:
        """Einsatz ohne Mail anlegen."""
        rein = {k: _kurz(werte.get(k), n) for k, n in FELDER.items()}
        if not rein["stichwort"]:
            raise Fehler("Bitte ein Stichwort eingeben")
        return self._anlegen(rein, "hand", von)

    @callback
    def einsatz_aendern(self, kennung: str, werte: dict[str, Any], von: str) -> None:
        """Angaben berichtigen."""
        e = self._einsatz(kennung)
        anders = False
        for feld, laenge in FELDER.items():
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
        if not e["stichwort"]:
            raise Fehler("Das Stichwort darf nicht leer sein")
        if anders:
            e["ort"] = ort_aus(e["adresse"])
            e["pruefen"] = False
            self._verlauf(e, "geaendert", von)
            self._einsatz_neu(e)

    @callback
    def zuweisen(self, kennung: str, einheiten: list[str], von: str) -> None:
        """Genau diese Einheiten sollen dem Einsatz zugewiesen sein."""
        e = self._einsatz(kennung)
        soll = [self._einheit(k)["id"] for k in dict.fromkeys(einheiten)]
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
                    **{f: e[f] for f in ("id", "nummer", "stichwort", "adresse", "alarmtext")},
                },
            )
        if dazu:
            self.melder.anstossen()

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
            "geraet": None,
        }

    def einheit_oder_nichts(self, kennung: str) -> dict[str, Any] | None:
        """Einheit zur Kennung."""
        return next((e for e in self.daten["einheiten"] if e["id"] == kennung), None)

    def _einheit(self, kennung: str) -> dict[str, Any]:
        if (e := self.einheit_oder_nichts(kennung)) is None:
            raise Fehler("Diese Einheit gibt es nicht mehr")
        return e

    async def testmeldung(self, kennung: str) -> str:
        """Testmeldung an das Gerät der Einheit."""
        return await self.melder.test(self._einheit(kennung))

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
    def einheit_anlegen(self, name: str, art: str) -> str:
        """Neue Einheit."""
        if art not in ARTEN:
            raise Fehler("Unbekannte Art")
        einheit = self._neue_einheit(self._name_pruefen(name), art)
        self.daten["einheiten"].append(einheit)
        self._einheiten_neu()
        return einheit["id"]

    @callback
    def einheit_aendern(
        self, kennung: str, name: str | None, art: str | None, geraet: str | None = None
    ) -> None:
        """Umbenennen, andere Art oder anderes Gerät („auto“ erkennt es selbst, „“ schaltet ab)."""
        einheit = self._einheit(kennung)
        if name is not None:
            einheit["name"] = self._name_pruefen(name, kennung)
        if art is not None:
            if art not in ARTEN:
                raise Fehler("Unbekannte Art")
            einheit["art"] = art
        if geraet is not None:
            if geraet not in ("", "auto") and geraet not in self.melder.geraete():
                raise Fehler("Dieses Gerät gibt es nicht")
            einheit["geraet"] = None if geraet == "auto" else geraet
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
        self, kennung: str, passwort: str | None, tage: int | None, neuer_link: bool
    ) -> str:
        """Link anlegen oder Passwort, Dauer und Link erneuern. Alte Anmeldungen enden."""
        einheit = self._einheit(kennung)
        alt = einheit.get("zugang")
        if passwort is None and alt is None:
            raise Fehler("Für einen neuen Zugang ist ein Passwort nötig")
        neu = dict(alt or {"angelegt": jetzt(), "zuletzt": None})
        if passwort is not None:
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
        einheit["zugang"] = neu
        if passwort is not None or neuer_link:
            self._abmelden(kennung)
        self._einheiten_neu()
        return neu["token"]

    @callback
    def zugang_sperren(self, kennung: str) -> None:
        """Link sofort ungültig machen, offene Anmeldungen enden."""
        einheit = self._einheit(kennung)
        if einheit.get("zugang"):
            einheit["zugang"]["aktiv"] = False
        self._abmelden(kennung)
        self._einheiten_neu()

    def _abmelden(self, kennung: str) -> None:
        self.daten["sitzungen"] = {k: s for k, s in self.daten["sitzungen"].items() if s["e"] != kennung}

    def einheit_zum_link(self, token: str) -> dict[str, Any] | None:
        """Einheit zu einem gültigen Link."""
        for e in self.daten["einheiten"]:
            z = e.get("zugang")
            if z and hmac.compare_digest(z["token"].encode(), token.encode()):
                if not z["aktiv"] or (z["bis"] and z["bis"] < jetzt()):
                    return None
                return e
        return None

    async def passwort_stimmt(self, einheit: dict[str, Any], passwort: str) -> bool:
        """Passwort prüfen, ohne HA dabei aufzuhalten."""
        z = einheit["zugang"]
        async with self._scrypt:
            wert = await self.hass.async_add_executor_job(
                _pruefwert, passwort[:200], bytes.fromhex(z["salz"])
            )
        return hmac.compare_digest(wert, z["wert"])

    @callback
    def sitzung_beginnen(self, einheit: dict[str, Any]) -> str:
        """Anmeldung merken; gespeichert wird nur der Prüfwert."""
        schluessel = secrets.token_urlsafe(32)
        t = jetzt()
        gueltig = {k: s for k, s in self.daten["sitzungen"].items() if s["bis"] > t}
        eigene = sorted((s["bis"], k) for k, s in gueltig.items() if s["e"] == einheit["id"])
        for _, k in eigene[:-49]:
            del gueltig[k]
        gueltig[self._sitzung_wert(schluessel)] = {
            "e": einheit["id"],
            "seit": t,
            "bis": (dt_util.utcnow() + timedelta(hours=SITZUNG_STUNDEN)).isoformat(timespec="seconds"),
        }
        self.daten["sitzungen"] = gueltig
        einheit["zugang"]["zuletzt"] = t
        self._einheiten_neu()
        return schluessel

    @staticmethod
    def _sitzung_wert(schluessel: str) -> str:
        return hashlib.sha256(schluessel.encode()).hexdigest()

    def sitzung_pruefen(self, einheit: dict[str, Any], schluessel: str | None) -> bool:
        """Ob die Anmeldung zu dieser Einheit gehört und noch gilt."""
        if not schluessel:
            return False
        s = self.daten["sitzungen"].get(self._sitzung_wert(schluessel))
        if s is None or s["e"] != einheit["id"] or s["bis"] < jetzt():
            return False
        # Wer die Seite offen hat, bleibt angemeldet, höchstens aber drei Tage.
        if not _vor(s["seit"], timedelta(hours=SITZUNG_HOECHSTENS - SITZUNG_STUNDEN)):
            neu = dt_util.utcnow() + timedelta(hours=SITZUNG_STUNDEN)
            if (alt := dt_util.parse_datetime(s["bis"])) and neu - alt > timedelta(hours=1):
                s["bis"] = neu.isoformat(timespec="seconds")
                self._merken()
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

    def fuer_extern(self, einheit: dict[str, Any]) -> dict[str, Any]:
        """Was eine Einheit auf ihrer Seite sieht: nur Zugewiesenes, ohne Melder."""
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
        }
        aus["summe"] = hashlib.sha256(json.dumps(aus, sort_keys=True).encode()).hexdigest()[:16]
        return aus

    def _name(self, z: dict[str, Any]) -> str:
        return next((e["name"] for e in self.daten["einheiten"] if e["id"] == z["e"]), z.get("name", "?"))

    # --- Zahlen für Sensoren ----------------------------------------------------------

    def zahl(self, *staende: str) -> int:
        """Anzahl Einsätze in diesen Ständen."""
        return sum(self.stand(e) in staende for e in self.daten["einsaetze"].values())
