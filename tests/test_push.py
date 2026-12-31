"""Benachrichtigungen aufs Handy: Verschlüsselung, Ausweis, Prüfung der Abos und Versand."""

import asyncio
import base64
import json
import time
from types import SimpleNamespace

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
import pytest

from custom_components.eafuest import push
from custom_components.eafuest.const import PUSH_FEHLER_HOECHSTENS, PUSH_JE_EINHEIT
from custom_components.eafuest.push import Push, abo_lesen, b64, b64_lesen, endpunkt_erlaubt

FCM = "https://fcm.googleapis.com/fcm/send/dQw4:APA91bH_x-Y"


def _entschluesseln(daten: bytes, empfaenger: ec.EllipticCurvePrivateKey, auth: bytes) -> bytes:
    """Was der Browser nach RFC 8291 mit einer Nachricht macht."""
    salz, laenge = daten[:16], daten[20]
    absender, rest = daten[21 : 21 + laenge], daten[21 + laenge :]
    geheim = empfaenger.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), absender)
    )
    eigen = push._punkt(empfaenger.public_key())
    ikm = HKDF(hashes.SHA256(), 32, auth, b"WebPush: info\x00" + eigen + absender).derive(geheim)
    schluessel = HKDF(hashes.SHA256(), 16, salz, b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(hashes.SHA256(), 12, salz, b"Content-Encoding: nonce\x00").derive(ikm)
    klar = AESGCM(schluessel).decrypt(nonce, rest, None)
    assert klar.endswith(b"\x02")
    return klar[:-1]


def _geraet() -> tuple[ec.EllipticCurvePrivateKey, dict]:
    """Ein Browser mit Abo, wie ihn PushSubscription.toJSON() meldet."""
    schluessel = ec.generate_private_key(ec.SECP256R1())
    auth = bytes(range(16))
    return schluessel, {
        "endpoint": FCM,
        "expirationTime": None,
        "keys": {"p256dh": b64(push._punkt(schluessel.public_key())), "auth": b64(auth)},
    }


def test_beispiel_aus_rfc_8291():
    """Mit den Werten aus Anhang A muss genau die dort abgedruckte Nachricht herauskommen."""
    nachricht = push.verschluesseln(
        b"When I grow up, I want to be a watermelon",
        b64_lesen("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"),
        b64_lesen("BTBZMqHH6r4Tts7J_aSIgg"),
        salz=b64_lesen("DGv6ra1nlYgDCS1FRnbzlw"),
        eigener=push._privat("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"),
    )
    assert b64(nachricht) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8w"
        "EqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


def test_nur_das_geraet_kann_lesen():
    geraet, abo = _geraet()
    text = "EAFüSt: Baum auf Fahrbahn".encode()
    a = push.verschluesseln(text, b64_lesen(abo["keys"]["p256dh"]), bytes(range(16)))
    b = push.verschluesseln(text, b64_lesen(abo["keys"]["p256dh"]), bytes(range(16)))
    assert a != b  # Salz und Schlüssel sind jedes Mal neu
    assert _entschluesseln(a, geraet, bytes(range(16))) == text
    with pytest.raises(Exception):  # noqa: B017, PT011 - falsches Geheimnis
        _entschluesseln(a, geraet, bytes(16))
    assert len(a) < 4096
    with pytest.raises(ValueError):
        push.verschluesseln(b"x" * 4000, b64_lesen(abo["keys"]["p256dh"]), bytes(range(16)))


def test_ausweis_ist_gueltig_signiert():
    paar = push.neues_paar()
    kopf = push.ausweis(FCM, paar["privat"], paar["oeffentlich"])
    assert kopf.startswith("vapid t=") and kopf.endswith(f", k={paar['oeffentlich']}")
    marke = kopf.removeprefix("vapid t=").split(",")[0]
    k, inhalt, unterschrift = marke.split(".")
    assert json.loads(b64_lesen(k)) == {"typ": "JWT", "alg": "ES256"}
    werte = json.loads(b64_lesen(inhalt))
    assert werte["aud"] == "https://fcm.googleapis.com"
    assert werte["sub"].startswith("https://")
    assert 0 < werte["exp"] - time.time() <= 24 * 3600  # länger nehmen die Dienste nicht an
    roh = b64_lesen(unterschrift)
    assert len(roh) == 64
    oeffentlich = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64_lesen(paar["oeffentlich"]))
    oeffentlich.verify(
        encode_dss_signature(int.from_bytes(roh[:32], "big"), int.from_bytes(roh[32:], "big")),
        f"{k}.{inhalt}".encode(),
        ec.ECDSA(hashes.SHA256()),
    )


@pytest.mark.parametrize(
    "adresse",
    [
        FCM,
        "https://updates.push.services.mozilla.com/wpush/v2/gAAAAABl-_abc",
        "https://web.push.apple.com/QGuQyavXutnMH9RUJoEKf3Pfb",
        "https://wns2-par02p.notify.windows.com/w/?token=BQYAAAB%2fx%3d",
    ],
)
def test_bekannte_push_dienste(adresse):
    assert endpunkt_erlaubt(adresse)


@pytest.mark.parametrize(
    "adresse",
    [
        "http://fcm.googleapis.com/fcm/send/x",  # unverschlüsselt
        "https://192.168.1.1/fcm/send/x",  # eigenes Netz
        "https://homeassistant.local/api/x",
        "https://localhost/x",
        "https://fcm.googleapis.com.boese.example/x",  # nur ähnlich
        "https://boesefcm.googleapis.com/x",
        "https://googleapis.com/x",
        "https://fcm.googleapis.com@boese.example/x",  # Anmeldedaten vor dem Rechner
        "https://boese.example/x#@fcm.googleapis.com/",
        "https://boese.example\\@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8123/x",  # anderer Port
        "https://FCM.googleapis.com/x",
        "https://fcm.googleapis.com",  # ohne Pfad
        "https://fcm.googleapis.com/x y",
        "https://fcm.googleapis.com/x\n",
        "https://fcm.googleapis.com/" + "x" * 1000,
        "",
    ],
)
def test_fremde_adressen_abgelehnt(adresse):
    assert not endpunkt_erlaubt(adresse)


def test_abo_wird_geprueft():
    _, abo = _geraet()
    assert abo_lesen(abo) == {"endpunkt": FCM, **abo["keys"]}
    falsch = [
        None,
        "x",
        {},
        {**abo, "keys": None},
        {**abo, "endpoint": "https://boese.example/x"},
        {**abo, "keys": {**abo["keys"], "auth": b64(bytes(15))}},
        {**abo, "keys": {**abo["keys"], "auth": "+/=="}},
        {**abo, "keys": {**abo["keys"], "p256dh": b64(b"\x04" + bytes(64))}},  # kein Punkt der Kurve
        {**abo, "keys": {**abo["keys"], "p256dh": b64(bytes(65))}},
        {**abo, "keys": {"auth": abo["keys"]["auth"]}},
    ]
    for roh in falsch:
        with pytest.raises(ValueError):
            abo_lesen(roh)
    with pytest.raises(ValueError, match="nicht kennt"):
        abo_lesen({**abo, "endpoint": "https://push.example.org/x"})


# --- Abos einer Einheit ---------------------------------------------------------------


class _Zentrale:
    """So viel Zentrale, wie die Abos brauchen."""

    def __init__(self):
        self.einheiten = [
            {
                "id": "aa",
                "name": "FF Selbitz",
                "zugang": {"aktiv": True, "bis": None},
                "lese": [{"id": "l1", "aktiv": True, "bis": None}],
            },
            {"id": "bb", "name": "Bauhof", "zugang": {"aktiv": True, "bis": None}, "lese": []},
        ]
        self.daten = {"push": Push.neu()}
        self.geaendert = 0
        self.gespeichert = 0

    def einheit_oder_nichts(self, kennung):
        return next((e for e in self.einheiten if e["id"] == kennung), None)

    def push_geaendert(self):
        self.geaendert += 1

    def stand_merken(self):
        self.gespeichert += 1

    def wer(self, kennung, lese=None):
        einheit = self.einheit_oder_nichts(kennung)
        zugang = next(z for z in einheit["lese"] if z["id"] == lese) if lese else einheit["zugang"]
        return SimpleNamespace(einheit=einheit, zugang=zugang)


def _abo(nr: int) -> dict:
    _, abo = _geraet()
    return {**abo, "endpoint": f"{FCM}{nr}"}


def test_einschalten_ausschalten():
    z = _Zentrale()
    p = Push(None, z)
    erstes = _abo(1)
    assert p.an(z.wer("aa"), erstes) is True
    assert p.an(z.wer("aa"), erstes) is False  # dasselbe noch einmal ändert nichts
    assert p.an(z.wer("aa", "l1"), _abo(2)) is True
    assert p.an(z.wer("bb"), _abo(3)) is True
    assert (p.anzahl("aa"), p.anzahl("bb")) == (2, 1)
    # Neue Schlüssel zur selben Adresse ersetzen die alten.
    neu = {**_abo(1)}
    assert p.an(z.wer("aa"), neu) is True
    assert p.anzahl("aa") == 2
    assert p.abos("aa")[0]["p256dh"] == neu["keys"]["p256dh"]
    # Eine fremde Einheit kann das Abo nicht abbestellen.
    assert p.aus(z.wer("bb"), f"{FCM}1") is False
    assert p.aus(z.wer("aa"), f"{FCM}1") is True
    assert p.anzahl("aa") == 1


def test_geraet_wechselt_die_einheit():
    z = _Zentrale()
    p = Push(None, z)
    abo = _abo(1)
    p.an(z.wer("aa"), abo)
    p.an(z.wer("bb"), abo)
    assert (p.anzahl("aa"), p.anzahl("bb")) == (0, 1)


def test_hoechstens_so_viele_geraete():
    z = _Zentrale()
    p = Push(None, z)
    for nr in range(PUSH_JE_EINHEIT + 3):
        p.an(z.wer("aa"), _abo(nr))
    p.an(z.wer("bb"), _abo(999))
    assert p.anzahl("aa") == PUSH_JE_EINHEIT
    assert p.abos("aa")[0]["endpunkt"] == f"{FCM}3"  # die ältesten fallen weg
    assert p.anzahl("bb") == 1


def test_mit_dem_link_enden_die_abos():
    z = _Zentrale()
    p = Push(None, z)
    p.an(z.wer("aa"), _abo(1))
    p.an(z.wer("aa", "l1"), _abo(2))
    p.an(z.wer("bb"), _abo(3))
    # Gesperrter oder abgelaufener Link: Das Abo zählt nicht mehr und bekommt nichts.
    z.einheiten[0]["zugang"]["aktiv"] = False
    assert [a["l"] for a in p.abos("aa")] == ["l1"]
    z.einheiten[0]["zugang"]["aktiv"] = True
    z.einheiten[0]["lese"][0]["bis"] = "2020-01-01T00:00:00+00:00"
    assert [a["l"] for a in p.abos("aa")] == [None]
    z.einheiten[0]["lese"][0]["bis"] = "2999-01-01T00:00:00+00:00"
    assert p.anzahl("aa") == 2
    # Neues Passwort oder neuer Link für den Hauptzugang: nur dessen Abos sind weg.
    p.abmelden("aa", None)
    assert [a["l"] for a in p.abos("aa")] == ["l1"]
    p.abmelden("aa", "l1")
    assert p.anzahl("aa") == 0
    assert p.anzahl("bb") == 1
    p.an(z.wer("aa"), _abo(4))
    p.an(z.wer("aa", "l1"), _abo(5))
    p.abmelden("aa")  # Einheit gelöscht oder BF-Tag beendet
    assert (p.anzahl("aa"), p.anzahl("bb")) == (0, 1)
    # Einheit gibt es nicht mehr
    z.einheiten.pop()
    assert p.anzahl("bb") == 0


# --- Versand ----------------------------------------------------------------------------


class _Dienst:
    """Push-Dienst zum Prüfen: merkt sich, was ankommt, und antwortet wie vorgegeben."""

    def __init__(self, status=201):
        self.status = status
        self.post_aufrufe = []

    def post(self, adresse, **mehr):
        self.post_aufrufe.append((adresse, mehr))
        status = self.status(adresse) if callable(self.status) else self.status
        if isinstance(status, Exception):
            raise status

        class Antwort:
            async def __aenter__(self):
                return SimpleNamespace(status=status)

            async def __aexit__(self, *_):
                return False

        return Antwort()


def _aufbau(monkeypatch, status=201):
    z = _Zentrale()
    p = Push(None, z)
    dienst = _Dienst(status)
    monkeypatch.setattr(push, "async_get_clientsession", lambda hass: dienst)
    return z, p, dienst


EINSATZ = {"id": "e1", "bf": False, "stichwort": "Baum auf Fahrbahn Melder: Frau Muster Tel. 09282 12345"}


def test_alarm_geht_verschluesselt_an_alle_geraete(monkeypatch):
    z, p, dienst = _aufbau(monkeypatch)
    geraet, abo = _geraet()
    p.an(z.wer("aa"), abo)
    p.an(z.wer("aa", "l1"), _abo(2))
    p.an(z.wer("bb"), _abo(3))
    assert asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1)) == 2
    assert sorted(a for a, _ in dienst.post_aufrufe) == [FCM, f"{FCM}2"]
    adresse, mehr = next(x for x in dienst.post_aufrufe if x[0] == FCM)
    kopf = mehr["headers"]
    assert kopf["Content-Encoding"] == "aes128gcm"
    assert kopf["Urgency"] == "high"
    assert int(kopf["TTL"]) > 0
    assert 0 < len(kopf["Topic"]) <= 32 and push._B64.fullmatch(kopf["Topic"])
    assert kopf["Authorization"].startswith("vapid t=")
    assert mehr["allow_redirects"] is False
    inhalt = json.loads(_entschluesseln(mehr["data"], geraet, bytes(range(16))))
    assert inhalt["e"] == "e1"
    assert inhalt["k"] == "e1-1"
    assert inhalt["t"].startswith("EAFüSt: Baum auf Fahrbahn")
    # Melder und Telefonnummer stehen nie in der Benachrichtigung.
    assert "Muster" not in json.dumps(inhalt, ensure_ascii=False)
    assert "09282" not in json.dumps(inhalt, ensure_ascii=False)
    assert all(a["zuletzt"] and a["fehler"] == 0 for a in p.abos("aa"))
    assert z.gespeichert == 1


def test_wiederholung_uebung_und_zurueckgezogen(monkeypatch):
    z, p, dienst = _aufbau(monkeypatch)
    geraet, abo = _geraet()
    p.an(z.wer("aa"), abo)
    einheit = z.einheit_oder_nichts("aa")

    def letzte():
        return json.loads(_entschluesseln(dienst.post_aufrufe[-1][1]["data"], geraet, bytes(range(16))))

    asyncio.run(p.alarm(einheit, {**EINSATZ, "bf": True}, 3))
    assert letzte()["t"].startswith("ÜBUNG: ")
    assert letzte()["k"] == "e1-3"
    assert "3. Meldung" in letzte()["b"]
    thema = dienst.post_aufrufe[-1][1]["headers"]["Topic"]
    asyncio.run(p.zurueck(einheit, EINSATZ))
    assert letzte()["t"] == "EAFüSt: Einsatz zurückgezogen"
    assert letzte()["e"] == "e1"
    # Dasselbe Thema: Eine noch wartende Alarmmeldung wird beim Dienst ersetzt.
    assert dienst.post_aufrufe[-1][1]["headers"]["Topic"] == thema
    asyncio.run(p.test(einheit))
    assert letzte()["t"] == "EAFüSt: Testmeldung"
    assert dienst.post_aufrufe[-1][1]["headers"]["Topic"] != thema


def test_ohne_abo_wird_nichts_gesendet(monkeypatch):
    z, p, dienst = _aufbau(monkeypatch)
    assert asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1)) == 0
    p.an(z.wer("aa"), _abo(1))
    z.einheiten[0]["zugang"]["aktiv"] = False
    assert asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1)) == 0
    assert dienst.post_aufrufe == []


@pytest.mark.parametrize("status", [404, 410])
def test_abgemeldetes_geraet_wird_entfernt(monkeypatch, status):
    z, p, _ = _aufbau(monkeypatch, lambda adresse: status if adresse.endswith("1") else 201)
    p.an(z.wer("aa"), _abo(1))
    p.an(z.wer("aa"), _abo(2))
    assert asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1)) == 1
    assert [a["endpunkt"] for a in p.abos("aa")] == [f"{FCM}2"]
    assert z.geaendert == 1


def test_stoerung_beim_dienst_laesst_das_abo_stehen(monkeypatch):
    for status in (500, 503, 429, TimeoutError(), push.aiohttp.ClientConnectionError("weg")):
        z, p, _ = _aufbau(monkeypatch, status)
        p.an(z.wer("aa"), _abo(1))
        for _ in range(PUSH_FEHLER_HOECHSTENS + 2):
            assert asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1)) == 0
        assert p.anzahl("aa") == 1
        assert p.abos("aa")[0]["fehler"] == 0


def test_dauerhaft_abgelehntes_abo_faellt_weg(monkeypatch):
    z, p, _ = _aufbau(monkeypatch, 403)
    p.an(z.wer("aa"), _abo(1))
    for nr in range(PUSH_FEHLER_HOECHSTENS):
        assert p.anzahl("aa") == 1, nr
        asyncio.run(p.alarm(z.einheit_oder_nichts("aa"), EINSATZ, 1))
    assert p.anzahl("aa") == 0


def test_schluesselpaar():
    paar = push.neues_paar()
    assert len(b64_lesen(paar["privat"])) == 32
    punkt = b64_lesen(paar["oeffentlich"])
    assert len(punkt) == 65 and punkt[0] == 4
    assert push._punkt(push._privat(paar["privat"]).public_key()) == punkt
    assert push.neues_paar() != paar
    with pytest.raises(ValueError):
        b64_lesen(base64.b64encode(b"\xfb\xff").decode())  # „+“ und „/“ gehören nicht in Adressen


# --- Takt der Meldungen: Handys im selben Rhythmus wie die Tablets --------------------------


class _Kern:
    """So viel Home Assistant und Zentrale, wie der Melder braucht."""

    def __init__(self, handys: int):
        self.einheit = {"id": "aa", "name": "FF Selbitz", "art": "extern", "geraet": None}
        self.zuweisung = {"e": "aa", "status": None, "antwort": None, "meldung": None}
        self.einsatz = {**EINSATZ, "adresse": "", "alarmtext": "", "erledigt": None}
        self.einsatz["zuweisungen"] = [self.zuweisung]
        self.daten = {"einsaetze": {"e1": self.einsatz}, "bf": {"pause": None}}
        self.gesendet: list[tuple[str, int]] = []
        self.im_hintergrund: list = []
        kern = self

        class _Push:
            def anzahl(self, einheit_id):
                return handys

            async def alarm(self, einheit, e, anzahl):
                kern.gesendet.append(("alarm", anzahl))
                return handys

            async def zurueck(self, einheit, e):
                kern.gesendet.append(("zurueck", 0))
                return handys

        self.push = _Push()
        self.services = SimpleNamespace(async_services_for_domain=lambda domain: {})

    def async_create_background_task(self, aufgabe, name):
        self.im_hintergrund.append(aufgabe)

    @staticmethod
    def wartet(z):
        return not z.get("antwort") and z["status"] is None

    def einheit_oder_nichts(self, kennung):
        return self.einheit if kennung == "aa" else None

    def meldung_vermerken(self, e, z, meldung):
        z["meldung"] = meldung


def _vor_einer_minute(kern):
    kern.zuweisung["meldung"]["zuletzt"] = "2020-01-01T00:00:00+00:00"


def test_takt_ruft_handys_bis_zur_antwort():
    from custom_components.eafuest.const import MELDUNG_HOECHSTENS  # noqa: PLC0415
    from custom_components.eafuest.melder import Melder  # noqa: PLC0415

    kern = _Kern(handys=2)
    melder = Melder(kern, kern)
    asyncio.run(melder._takt())
    assert kern.gesendet == [("alarm", 1)]
    m = kern.zuweisung["meldung"]
    assert (m["anzahl"], m["ok"], m["geraet"], m["push"]) == (1, True, None, 2)
    asyncio.run(melder._takt())  # zu früh für die Wiederholung
    assert len(kern.gesendet) == 1
    _vor_einer_minute(kern)
    asyncio.run(melder._takt())
    assert kern.gesendet[-1] == ("alarm", 2)
    for _ in range(MELDUNG_HOECHSTENS + 5):
        _vor_einer_minute(kern)
        asyncio.run(melder._takt())
    assert len(kern.gesendet) == MELDUNG_HOECHSTENS
    # Nach der Antwort ist Ruhe, auch wenn neu gezählt würde.
    kern.zuweisung.update(antwort={"art": "ja"}, meldung=None)
    asyncio.run(melder._takt())
    assert len(kern.gesendet) == MELDUNG_HOECHSTENS


def test_takt_ohne_handy_und_tablet_meldet_nichts():
    from custom_components.eafuest.melder import Melder  # noqa: PLC0415

    kern = _Kern(handys=0)
    asyncio.run(Melder(kern, kern)._takt())
    assert kern.gesendet == [] and kern.zuweisung["meldung"] is None


def test_unterbrochene_uebung_ruft_kein_handy():
    from custom_components.eafuest.melder import Melder  # noqa: PLC0415

    kern = _Kern(handys=1)
    kern.einsatz["bf"] = True
    kern.daten["bf"]["pause"] = {"seit": "x"}
    asyncio.run(Melder(kern, kern)._takt())
    assert kern.gesendet == []


def test_zurueckgezogen_geht_nur_an_gerufene_handys():
    from custom_components.eafuest.melder import Melder  # noqa: PLC0415

    kern = _Kern(handys=1)
    melder = Melder(kern, kern)
    melder.weg(kern.einsatz, kern.zuweisung, zurueckgezogen=True)
    assert kern.im_hintergrund == []  # noch nie gerufen
    asyncio.run(melder._takt())
    melder.weg(kern.einsatz, kern.zuweisung)  # beantwortet: nichts ans Handy
    assert kern.im_hintergrund == []
    melder.weg(kern.einsatz, kern.zuweisung, zurueckgezogen=True)
    assert len(kern.im_hintergrund) == 1
    asyncio.run(kern.im_hintergrund[0])
    assert kern.gesendet[-1] == ("zurueck", 0)
