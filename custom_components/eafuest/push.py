"""Web-Push: Meldung aufs Handy, auch wenn es gesperrt oder die Seite geschlossen ist.

Wer auf der externen Seite angemeldet ist, kann dort Benachrichtigungen
einschalten. Der Browser nennt dafür eine Adresse bei seinem Push-Dienst
(Google, Apple, Mozilla, Microsoft) und zwei Schlüssel. Der Inhalt wird hier
für genau dieses Gerät verschlüsselt (RFC 8291), der Dienst kann ihn nicht
lesen. Ihm gegenüber weist sich die EAFüSt mit einem eigenen Schlüsselpaar
aus (VAPID, RFC 8292), das beim ersten Start erzeugt wird.

Ein Abo gehört zu dem Link, über den es eingeschaltet wurde. Wird der Link
gesperrt, erneuert oder bekommt er ein neues Passwort, ist es weg.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from typing import TYPE_CHECKING, Any

import aiohttp
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import (
    PUSH_DIENSTE,
    PUSH_FEHLER_HOECHSTENS,
    PUSH_GUELTIG_SEKUNDEN,
    PUSH_JE_EINHEIT,
    PUSH_KONTAKT,
    UEBUNG_VORSATZ,
)
from .datenschutz import ohne_melder

if TYPE_CHECKING:
    from .zentrale import Zentrale, Zugriff

_LOGGER = logging.getLogger(__name__)

_KURVE = ec.SECP256R1()
_B64 = re.compile(r"[A-Za-z0-9_-]+")
# Nur https, kein Port, keine Anmeldedaten, keine Zeichen, die verschiedene Programme verschieden lesen.
_ENDPUNKT = re.compile(r"https://((?:[a-z0-9-]+\.)+[a-z]+)/[A-Za-z0-9._~:/?=&%+-]*")
# Mehr nehmen die Push-Dienste nicht an (4096 Bytes samt Kopf und Prüfsumme).
MAX_KLARTEXT = 3000
_WARTEN = aiohttp.ClientTimeout(total=8)


def b64(daten: bytes) -> str:
    """Base64 für Adressen, ohne Füllzeichen."""
    return base64.urlsafe_b64encode(daten).rstrip(b"=").decode()


def b64_lesen(text: str) -> bytes:
    """Gegenstück zu b64, streng."""
    if not _B64.fullmatch(text):
        raise ValueError("kein Base64")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _punkt(schluessel: ec.EllipticCurvePublicKey) -> bytes:
    return schluessel.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _privat(text: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(b64_lesen(text), "big"), _KURVE)


def neues_paar() -> dict[str, str]:
    """Schlüsselpaar, mit dem sich diese Installation bei den Push-Diensten ausweist."""
    schluessel = ec.generate_private_key(_KURVE)
    return {
        "privat": b64(schluessel.private_numbers().private_value.to_bytes(32, "big")),
        "oeffentlich": b64(_punkt(schluessel.public_key())),
    }


def verschluesseln(
    klartext: bytes,
    p256dh: bytes,
    auth: bytes,
    *,
    salz: bytes | None = None,
    eigener: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """Nachricht für genau ein Abo verschlüsseln: RFC 8291, aes128gcm, ein Datensatz.

    Salz und eigener Schlüssel sind für jede Nachricht neu; vorgeben lassen sie sich nur zum Prüfen.
    """
    if len(klartext) > MAX_KLARTEXT:
        raise ValueError("Nachricht zu lang")
    empfaenger = ec.EllipticCurvePublicKey.from_encoded_point(_KURVE, p256dh)
    eigener = eigener or ec.generate_private_key(_KURVE)
    oeffentlich = _punkt(eigener.public_key())
    geheim = eigener.exchange(ec.ECDH(), empfaenger)
    salz = salz or os.urandom(16)
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + p256dh + oeffentlich).derive(geheim)
    schluessel = HKDF(hashes.SHA256(), 16, salz, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salz, b"Content-Encoding: nonce\x00").derive(ikm)
    kopf = salz + (4096).to_bytes(4, "big") + bytes([len(oeffentlich)]) + oeffentlich
    # 0x02 schließt den letzten (hier einzigen) Datensatz ab.
    return kopf + AESGCM(schluessel).encrypt(nonce, klartext + b"\x02", None)


def ausweis(endpunkt: str, privat: str, oeffentlich: str, kontakt: str = PUSH_KONTAKT) -> str:
    """Kopfzeile „Authorization“ für einen Push-Dienst: signierte Angabe, wer sendet (VAPID)."""
    dienst = endpunkt.split("/", 3)
    kopf = b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    inhalt = b64(
        json.dumps(
            {
                "aud": f"{dienst[0]}//{dienst[2]}",
                "exp": int(time.time()) + PUSH_GUELTIG_SEKUNDEN,
                "sub": kontakt,
            },
            separators=(",", ":"),
        ).encode()
    )
    r, s = decode_dss_signature(_privat(privat).sign(f"{kopf}.{inhalt}".encode(), ec.ECDSA(hashes.SHA256())))
    return f"vapid t={kopf}.{inhalt}.{b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}, k={oeffentlich}"


def endpunkt_erlaubt(adresse: str) -> bool:
    """Ob die Adresse zu einem bekannten Push-Dienst gehört.

    Der Browser nennt die Adresse, HA schickt später Nachrichten dorthin. Ohne diese
    Prüfung könnte ein angemeldetes Gerät HA zu Anfragen an beliebige Rechner bringen,
    auch im eigenen Netz.
    """
    treffer = _ENDPUNKT.fullmatch(adresse) if len(adresse) <= 1000 else None
    if treffer is None:
        return False
    rechner = treffer.group(1)
    return any(rechner == d or rechner.endswith(f".{d}") for d in PUSH_DIENSTE)


def abo_lesen(roh: Any) -> dict[str, str]:
    """Angaben des Browsers prüfen. Der Text einer Ablehnung ist für die Seite bestimmt."""
    schluessel = roh.get("keys") if isinstance(roh, dict) else None
    endpunkt = roh.get("endpoint") if isinstance(roh, dict) else None
    if not isinstance(endpunkt, str) or not isinstance(schluessel, dict):
        raise ValueError("Die Angaben des Browsers sind nicht lesbar")
    if not endpunkt_erlaubt(endpunkt):
        raise ValueError(
            "Dieser Browser nutzt einen Benachrichtigungsdienst, den die EAFüSt nicht kennt. "
            "Bitte Chrome, Firefox, Edge oder Safari nehmen."
        )
    try:
        p256dh, auth = (b64_lesen(str(schluessel.get(k))) for k in ("p256dh", "auth"))
        if len(auth) != 16:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(_KURVE, p256dh)
        if len(p256dh) != 65:
            raise ValueError
    except ValueError as err:
        raise ValueError("Die Angaben des Browsers sind nicht lesbar") from err
    return {"endpunkt": endpunkt, "p256dh": b64(p256dh), "auth": b64(auth)}


def _jetzt() -> str:
    return dt_util.utcnow().isoformat(timespec="seconds")


class Push:
    """Abos der Einheiten und Versand."""

    def __init__(self, hass: HomeAssistant, zentrale: Zentrale) -> None:
        self.hass = hass
        self._z = zentrale

    @staticmethod
    def neu() -> dict[str, Any]:
        """Leerer Speicher mit frischem Schlüsselpaar."""
        return {**neues_paar(), "abos": []}

    @property
    def _d(self) -> dict[str, Any]:
        return self._z.daten["push"]

    @property
    def oeffentlich(self) -> str:
        """Öffentlicher Schlüssel, den die Seite dem Browser beim Einschalten nennt."""
        return self._d["oeffentlich"]

    # --- Abos -------------------------------------------------------------------------

    def _gilt(self, abo: dict[str, Any]) -> bool:
        """Ob der Link noch gilt, über den das Abo eingeschaltet wurde."""
        einheit = self._z.einheit_oder_nichts(abo["e"])
        if einheit is None:
            return False
        zugang = (
            einheit.get("zugang")
            if abo["l"] is None
            else next((z for z in einheit["lese"] if z["id"] == abo["l"]), None)
        )
        return bool(zugang) and zugang["aktiv"] and not (zugang["bis"] and zugang["bis"] < _jetzt())

    def abos(self, einheit_id: str) -> list[dict[str, Any]]:
        """Geräte einer Einheit, die gerade Meldungen bekommen."""
        return [a for a in self._d["abos"] if a["e"] == einheit_id and self._gilt(a)]

    def anzahl(self, einheit_id: str) -> int:
        """Wie viele Geräte einer Einheit Benachrichtigungen eingeschaltet haben."""
        return len(self.abos(einheit_id))

    @callback
    def an(self, wer: Zugriff, roh: Any) -> bool:
        """Abo eines angemeldeten Geräts aufnehmen. Rückgabe: ob sich etwas geändert hat."""
        neu = abo_lesen(roh)
        eid, lese = wer.einheit["id"], wer.zugang.get("id")
        for a in self._d["abos"]:
            if a["endpunkt"] == neu["endpunkt"] and a["e"] == eid and a["l"] == lese:
                if (a["p256dh"], a["auth"]) == (neu["p256dh"], neu["auth"]):
                    return False
                a.update(neu, fehler=0)
                return True
        # Dieselbe Adresse unter einem anderen Link: Das Gerät hat gewechselt.
        rest = [a for a in self._d["abos"] if a["endpunkt"] != neu["endpunkt"]]
        rest.append(
            {
                "id": secrets.token_hex(6),
                "e": eid,
                "l": lese,
                **neu,
                "seit": _jetzt(),
                "zuletzt": None,
                "fehler": 0,
            }
        )
        eigene = [a for a in rest if a["e"] == eid]
        zuviel = {a["id"] for a in eigene[: max(0, len(eigene) - PUSH_JE_EINHEIT)]}
        self._d["abos"] = [a for a in rest if a["id"] not in zuviel]
        return True

    @callback
    def aus(self, wer: Zugriff, endpunkt: str) -> bool:
        """Abo eines Geräts entfernen, etwa beim Abmelden."""
        vorher = len(self._d["abos"])
        self._d["abos"] = [
            a for a in self._d["abos"] if not (a["endpunkt"] == endpunkt and a["e"] == wer.einheit["id"])
        ]
        return len(self._d["abos"]) != vorher

    @callback
    def abmelden(self, einheit_id: str, lese: str | None | bool = True) -> None:
        """Abos entfernen: alle der Einheit oder nur die eines Links. Gegenstück zum Beenden der Anmeldungen."""
        self._d["abos"] = [
            a for a in self._d["abos"] if a["e"] != einheit_id or (lese is not True and a["l"] != lese)
        ]

    # --- Versand ------------------------------------------------------------------------

    async def _senden(self, abo: dict[str, Any], klartext: bytes, thema: str, ttl: int) -> bool:
        """Eine Nachricht an ein Gerät. Wahr, wenn der Push-Dienst sie angenommen hat."""
        dienst = abo["endpunkt"].split("/", 3)[2]
        try:
            koerper = verschluesseln(klartext, b64_lesen(abo["p256dh"]), b64_lesen(abo["auth"]))
            kopf = {
                "Authorization": ausweis(abo["endpunkt"], self._d["privat"], self._d["oeffentlich"]),
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(ttl),
                "Urgency": "high",
                # Wartet beim Dienst noch eine ältere Meldung zum selben Einsatz, wird sie ersetzt.
                "Topic": thema,
            }
            async with async_get_clientsession(self.hass).post(
                abo["endpunkt"], data=koerper, headers=kopf, allow_redirects=False, timeout=_WARTEN
            ) as antwort:
                status = antwort.status
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.warning(
                "Benachrichtigung über %s nicht gesendet: %s", dienst, str(err) or type(err).__name__
            )
            return False
        if 200 <= status < 300:
            abo.update(zuletzt=_jetzt(), fehler=0)
            return True
        if status in (404, 410):
            # Das Gerät hat die Benachrichtigungen abgeschaltet oder die Seite entfernt.
            self._weg(abo)
        elif 400 <= status < 500 and status != 429:
            abo["fehler"] = abo.get("fehler", 0) + 1
            if abo["fehler"] >= PUSH_FEHLER_HOECHSTENS:
                self._weg(abo)
        _LOGGER.warning("Benachrichtigung von %s abgelehnt (HTTP %s)", dienst, status)
        return False

    def _weg(self, abo: dict[str, Any]) -> None:
        self._d["abos"] = [a for a in self._d["abos"] if a is not abo]
        self._z.push_geaendert()

    async def _an_alle(self, einheit: dict[str, Any], inhalt: dict[str, Any], thema: str, ttl: int) -> int:
        """An alle Geräte einer Einheit. Rückgabe: wie viele der Push-Dienst angenommen hat."""
        abos = self.abos(einheit["id"])
        if not abos:
            return 0
        klartext = json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")).encode()
        kurz = b64(hashlib.sha256(thema.encode()).digest())[:32]
        ergebnis = await asyncio.gather(
            *(self._senden(a, klartext, kurz, ttl) for a in abos), return_exceptions=True
        )
        for fehler in (x for x in ergebnis if isinstance(x, Exception)):
            _LOGGER.error("Benachrichtigung nicht gesendet: %r", fehler)
        gut = sum(x is True for x in ergebnis)
        if gut:
            self._z.stand_merken()
        return gut

    @staticmethod
    def _titel(e: dict[str, Any], text: str = "") -> str:
        return (
            f"{UEBUNG_VORSATZ if e['bf'] else 'EAFüSt: '}{text or ohne_melder(e['stichwort']) or 'Einsatz'}"
        )

    async def alarm(self, einheit: dict[str, Any], e: dict[str, Any], anzahl: int) -> int:
        """Neuer Einsatz oder Wiederholung. Auf dem Sperrbildschirm steht nur das Stichwort, keine Adresse."""
        return await self._an_alle(
            einheit,
            {
                "t": self._titel(e),
                "b": "Neuer Einsatz. Bitte öffnen und antworten."
                if anzahl <= 1
                else f"Noch keine Antwort, {anzahl}. Meldung. Bitte öffnen und antworten.",
                "e": e["id"],
                "k": f"{e['id']}-{anzahl}",
            },
            f"{e['id']}.{einheit['id']}",
            1800,
        )

    async def zurueck(self, einheit: dict[str, Any], e: dict[str, Any]) -> int:
        """Der Einsatz wurde der Einheit wieder abgenommen."""
        return await self._an_alle(
            einheit,
            {
                "t": self._titel(e, "Einsatz zurückgezogen"),
                "b": ohne_melder(e["stichwort"]) or "Einsatz",
                "e": e["id"],
                "k": f"{e['id']}-x",
            },
            f"{e['id']}.{einheit['id']}",
            1800,
        )

    async def test(self, einheit: dict[str, Any]) -> int:
        """Testmeldung an alle Geräte der Einheit."""
        return await self._an_alle(
            einheit,
            {
                "t": "EAFüSt: Testmeldung",
                "b": "Die Benachrichtigungen funktionieren.",
                "e": "test",
                "k": f"test-{secrets.token_hex(3)}",
            },
            f"test.{einheit['id']}",
            300,
        )
