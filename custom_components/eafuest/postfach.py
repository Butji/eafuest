"""Liest Einsatzmails aus einem Postfach.

Das Postfach darf von anderen mitbenutzt werden: Es wird nur lesend geöffnet,
Mails bleiben ungelesen, und vollständig geladen werden nur Mails mit PDF.
Gemerkt wird die laufende Nummer (UID) der letzten geprüften Mail. Dadurch
geht auch dann keine verloren, wenn viele auf einmal kommen oder jemand sie
vorher am PC gelesen hat.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Callable
import contextlib
from dataclasses import dataclass, field
from datetime import timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import parseaddr
import imaplib
import logging
import re
import ssl
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    ABRUF_SEKUNDEN,
    CONF_ABSENDER,
    CONF_BENUTZER,
    CONF_ORDNER,
    CONF_PASSWORT,
    CONF_PORT,
    CONF_SERVER,
)
from .protokoll import MAX_BYTES, KeinProtokoll

if TYPE_CHECKING:
    from .zentrale import Zentrale

_LOGGER = logging.getLogger(__name__)

WARTEZEIT = 25
MAX_MAIL = 25 * 1024 * 1024
_MONATE = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_EINSATZDATEI = re.compile(r"\bT[ _]?\d+\.\d+[ _]\d{6}[ _]\d+", re.IGNORECASE)


class AnmeldungFehlgeschlagen(Exception):
    """Benutzername oder Passwort stimmt nicht."""


class PostfachFehler(Exception):
    """Server nicht erreichbar oder antwortet nicht wie erwartet."""


@dataclass(slots=True)
class Mail:
    """Eine Mail mit PDF-Anhängen."""

    uid: int
    betreff: str = ""
    absender: str = ""
    anhaenge: list[tuple[str, bytes]] = field(default_factory=list)


def ordnername(name: str) -> str:
    """Umlaute in Ordnernamen so schreiben, wie IMAP sie erwartet."""

    def teil(treffer: re.Match[str]) -> str:
        if treffer.group(0) == "&":
            return "&-"
        wert = base64.b64encode(treffer.group(0).encode("utf-16-be")).decode()
        return "&" + wert.rstrip("=").replace("/", ",") + "-"

    return re.sub(r"&|[^\x20-\x7e]+", teil, name)


def _anhaenge(roh: bytes) -> Mail:
    mail = message_from_bytes(roh, policy=policy.default)
    if not isinstance(mail, EmailMessage):
        return Mail(0)
    aus = Mail(0, str(mail.get("Subject", "")), parseaddr(str(mail.get("From", "")))[1].lower())
    # walk() findet auch PDFs in weitergeleiteten Mails
    for teil in mail.walk():
        if teil.is_multipart():
            continue
        name = teil.get_filename() or ""
        if teil.get_content_type() != "application/pdf" and not name.lower().endswith(".pdf"):
            continue
        daten = teil.get_payload(decode=True)
        if isinstance(daten, bytes) and len(daten) <= MAX_BYTES:
            aus.anhaenge.append((name or "Anhang.pdf", daten))
    return aus


class Verbindung:
    """Blockierende IMAP-Verbindung. Läuft nur im Hintergrund-Thread."""

    def __init__(self, daten: dict[str, Any]) -> None:
        self._d = daten
        self._imap: imaplib.IMAP4 | None = None

    def oeffnen(self) -> None:
        """Verbinden und Ordner nur lesend öffnen."""
        d = self._d
        zusammenhang = ssl.create_default_context()
        try:
            if d[CONF_PORT] == 143:
                imap: imaplib.IMAP4 = imaplib.IMAP4(d[CONF_SERVER], 143, timeout=WARTEZEIT)
                imap.starttls(zusammenhang)
            else:
                imap = imaplib.IMAP4_SSL(
                    d[CONF_SERVER], d[CONF_PORT], ssl_context=zusammenhang, timeout=WARTEZEIT
                )
        except (OSError, imaplib.IMAP4.error) as err:
            raise PostfachFehler(f"Mailserver nicht erreichbar: {err}") from err
        self._imap = imap
        imap._encoding = "utf-8"  # Umlaute im Passwort
        try:
            imap.login(d[CONF_BENUTZER], d[CONF_PASSWORT])
        except imaplib.IMAP4.error as err:
            self.schliessen()
            raise AnmeldungFehlgeschlagen(str(err)) from err
        except OSError as err:
            self.schliessen()
            raise PostfachFehler(str(err)) from err

    def _waehlen(self) -> int:
        assert self._imap is not None
        ordner = (self._d.get(CONF_ORDNER) or "INBOX").replace("\\", "").replace('"', "")
        art, _ = self._imap.select(f'"{ordnername(ordner)}"', readonly=True)
        if art != "OK":
            raise PostfachFehler(f"Ordner „{ordner}“ nicht gefunden")
        _, gueltig = self._imap.response("UIDVALIDITY")
        return int(gueltig[0]) if gueltig and gueltig[0] else 0

    def _suche(self, *bedingung: str) -> list[int]:
        assert self._imap is not None
        art, antwort = self._imap.uid("SEARCH", *bedingung)
        if art != "OK":
            raise PostfachFehler("Suche im Postfach abgelehnt")
        return sorted({int(n) for zeile in antwort if zeile for n in zeile.split()})

    def pruefen(self) -> None:
        """Für die Einrichtung: Anmeldung und Ordner testen."""
        try:
            self.oeffnen()
            self._waehlen()
        except (OSError, imaplib.IMAP4.error) as err:
            raise PostfachFehler(str(err)) from err
        finally:
            self.schliessen()

    def _lade(self, uid: int) -> Mail | None:
        """Mail nur dann ganz laden, wenn ein PDF dranhängt."""
        assert self._imap is not None
        art, teile = self._imap.uid("FETCH", str(uid), "(RFC822.SIZE BODYSTRUCTURE)")
        if art != "OK":
            raise PostfachFehler("Mail nicht abrufbar")
        aufbau = b" ".join(b"".join(t) if isinstance(t, tuple) else t for t in teile if t is not None)
        if not aufbau:
            return None  # inzwischen gelöscht
        if b"pdf" not in aufbau.lower() and b"octet-stream" not in aufbau.lower():
            return None
        if (groesse := re.search(rb"RFC822\.SIZE (\d+)", aufbau)) and int(groesse.group(1)) > MAX_MAIL:
            _LOGGER.warning("Mail %s ist zu groß und wurde nicht ausgewertet", uid)
            return None
        art, teile = self._imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if art != "OK":
            raise PostfachFehler("Mail nicht abrufbar")
        roh = next((t[1] for t in teile if isinstance(t, tuple)), None)
        if roh is None:
            return None
        mail = _anhaenge(roh)
        mail.uid = uid
        return mail if mail.anhaenge else None

    def abrufen(
        self, stand: dict[str, Any], nachlesen: int | None = None, fertig: Callable[[], bool] = lambda: False
    ) -> tuple[list[Mail], dict[str, Any]]:
        """Neue Mails seit dem letzten Stand holen."""
        try:
            if self._imap is None:
                self.oeffnen()
            gueltig = self._waehlen()
            if nachlesen is not None:
                tag = dt_util.now() - timedelta(hours=nachlesen)
                seit = f"{tag.day:02d}-{_MONATE[tag.month - 1]}-{tag.year}"
                uids = self._suche("SINCE", seit)
                neu = dict(stand)
            else:
                letzte = stand.get("uid")
                if stand.get("gueltig") != gueltig or letzte is None:
                    # Erster Abruf oder neu aufgebautes Postfach: ab jetzt lesen.
                    alle = self._suche("ALL")
                    return [], {"gueltig": gueltig, "uid": alle[-1] if alle else 0}
                # „n:*“ liefert immer mindestens die letzte Mail, daher filtern.
                uids = [u for u in self._suche("UID", f"{letzte + 1}:*") if u > letzte]
                neu = {"gueltig": gueltig, "uid": letzte}
            mails = []
            for uid in uids:
                if fertig():
                    break
                if mail := self._lade(uid):
                    mails.append(mail)
                if nachlesen is None:
                    neu["uid"] = uid
                if len(mails) >= 200:
                    break
        except (OSError, imaplib.IMAP4.error, ValueError) as err:
            self.schliessen()
            raise PostfachFehler(str(err) or type(err).__name__) from err
        except PostfachFehler, AnmeldungFehlgeschlagen:
            self.schliessen()
            raise
        return mails, neu

    def schliessen(self) -> None:
        """Verbindung beenden."""
        if self._imap is not None:
            with contextlib.suppress(Exception):
                self._imap.logout()
            self._imap = None


class Postfach:
    """Regelmäßiger Abruf."""

    def __init__(self, hass: HomeAssistant, zentrale: Zentrale, daten: dict[str, Any]) -> None:
        self.hass = hass
        self._z = zentrale
        self._verbindung = Verbindung(daten)
        self._absender = [a for a in re.split(r"[\s,;]+", (daten.get(CONF_ABSENDER) or "").lower()) if a]
        self._sperre = asyncio.Lock()
        self._ende = False
        self._stopp: Callable[[], None] | None = None
        self._fehler = 0

    @callback
    def starten(self) -> None:
        """Abruf einschalten."""
        self._z.postfach_melden(aktiv=True)
        self._stopp = async_track_time_interval(
            self.hass, self._takt, timedelta(seconds=ABRUF_SEKUNDEN), cancel_on_shutdown=True
        )
        self._z.eintrag.async_create_background_task(self.hass, self._takt(), "eafuest erster Abruf")

    async def beenden(self) -> None:
        """Abruf ausschalten."""
        self._ende = True
        if self._stopp:
            self._stopp()
        async with self._sperre:
            await self.hass.async_add_executor_job(self._verbindung.schliessen)
        self._z.postfach_melden(aktiv=False)

    async def _takt(self, _zeit: Any = None) -> None:
        if self._sperre.locked() or self._ende:
            return
        with contextlib.suppress(PostfachFehler, AnmeldungFehlgeschlagen):
            await self.abrufen()

    async def abrufen(self, nachlesen: int | None = None) -> dict[str, int]:
        """Einmal abrufen. Rückgabe: Anzahl je Ergebnis."""
        zahlen: dict[str, int] = {}
        async with self._sperre:
            stand = self._z.daten["postfach"]
            try:
                mails, neu = await self.hass.async_add_executor_job(
                    self._verbindung.abrufen, stand, nachlesen, lambda: self._ende
                )
            except (PostfachFehler, AnmeldungFehlgeschlagen) as err:
                self._fehler += 1
                text = (
                    "Anmeldung am Postfach abgelehnt"
                    if isinstance(err, AnmeldungFehlgeschlagen)
                    else str(err)
                )
                # Ein einzelner Aussetzer ist noch kein Ausfall.
                if self._fehler >= 3 or self._z.postfach["ok"] is None or nachlesen is not None:
                    if self._z.postfach["ok"] is not False:
                        _LOGGER.warning("Einsatz-Postfach: %s", text)
                    self._z.postfach_melden(ok=False, fehler=text)
                raise
            self._fehler = 0
            for mail in mails:
                for ergebnis in await self._auswerten(mail):
                    zahlen[ergebnis] = zahlen.get(ergebnis, 0) + 1
            if neu != stand:
                self._z.daten["postfach"] = neu
                self._z.stand_merken()
            self._z.postfach_melden(
                ok=True, fehler=None, geprueft=dt_util.utcnow().isoformat(timespec="seconds")
            )
        return zahlen

    async def _auswerten(self, mail: Mail) -> list[str]:
        if self._absender and not any(
            mail.absender == a or mail.absender.endswith(a if a.startswith("@") else f"@{a}")
            for a in self._absender
        ):
            return []
        aus = []
        for name, daten in mail.anhaenge:
            try:
                art, _ = await self._z.pdf_lesen(daten, "mail", "Postfach")
            except KeinProtokoll as err:
                if _EINSATZDATEI.search(name) or _EINSATZDATEI.search(mail.betreff):
                    _LOGGER.warning("Einsatz-PDF „%s“ nicht auswertbar: %s", name, err)
                    self._z.unlesbar_aufnehmen(mail.betreff, name, "Postfach")
                    art = "unlesbar"
                else:
                    art = "anderes"
            aus.append(art)
        return aus
