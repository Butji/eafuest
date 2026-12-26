"""Wertet die Einsatzprotokolle aus, die Alamos FE2 als PDF verschickt.

Das Protokoll ist ein festes Formular. Ausgewertet wird deshalb nach der
Position auf der Seite und nicht nach der Reihenfolge der Texte in der Datei.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
import re
from typing import Any

from pypdf import PdfReader

MAX_BYTES = 8 * 1024 * 1024
MAX_SEITEN = 12
MAX_TEXT = 4000

_NUMMER = re.compile(r"\b[A-Z]{1,3} ?\d+(?:\.\d+)? \d{6} \d{1,5}\b")
_ZEIT = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{2,4}) (\d{2}):(\d{2})(?::(\d{2}))?")
_PLZ_ORT = re.compile(r"\b\d{5}\s+([^,;]+)$")
_FUNKRUFNAME = re.compile(r"^(?:Florian\s+|FF\s+)?(.*?)[\s,]*\b\d{1,3}/\d{1,2}\s*$", re.IGNORECASE)


class KeinProtokoll(Exception):
    """Das PDF ist kein Alamos-Einsatzprotokoll."""


@dataclass(slots=True)
class Protokoll:
    """Inhalt eines Einsatzprotokolls."""

    nummer: str = ""
    stichwort: str = ""
    adresse: str = ""
    ort: str = ""
    organisation: str = ""
    beschreibung: str = ""
    zusatz: str = ""
    kategorie: str = ""
    objekt: str = ""
    alarmtext: str = ""
    lagemeldungen: str = ""
    zeit: str = ""  # Ortszeit ohne Zeitzone, ISO
    pruefen: bool = False

    def als_dict(self) -> dict[str, Any]:
        """Für den Speicher."""
        return asdict(self)


@dataclass(slots=True)
class _Stueck:
    x: float
    y: float
    groesse: float
    text: str


def _sauber(text: str) -> str:
    return re.sub(r"[^\S\n]+", " ", text.replace("\x00", "")).strip()


def ort_aus(adresse: str) -> str:
    """Ortsteil aus „Straße 1, 95119 Culmitz“."""
    treffer = _PLZ_ORT.search(adresse.strip())
    if treffer:
        return treffer.group(1).strip()
    # Ohne Postleitzahl: „Straße 1, Ort“
    hinten = adresse.rsplit(",", 1)[-1].strip() if "," in adresse else ""
    return hinten if hinten and not any(z.isdigit() for z in hinten) else ""


def ort_der_einheit(name: str) -> str:
    """Ort eines Außenorts: „Marxgrün 43/1“ und „Marxgrün“ stehen beide für Marxgrün."""
    treffer = _FUNKRUFNAME.match(name.strip())
    return (treffer.group(1) if treffer else name).strip()


def _stuecke(seite: Any) -> list[_Stueck]:
    aus: list[_Stueck] = []

    def besuch(text: str, cm: Any, tm: Any, _schrift: Any, groesse: float) -> None:
        if not (rein := _sauber(text)):
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        aus.append(_Stueck(x, y, groesse * abs((tm[3] or 1) * (cm[3] or 1)), rein))

    seite.extract_text(visitor_text=besuch)
    return aus


def _zeilen(stuecke: list[_Stueck]) -> str:
    """Stücke von oben nach unten, links nach rechts zu Text zusammensetzen."""
    zeilen: list[tuple[float, list[_Stueck]]] = []
    for s in sorted(stuecke, key=lambda s: (-s.y, s.x)):
        if zeilen and abs(zeilen[-1][0] - s.y) < 3:
            zeilen[-1][1].append(s)
        else:
            zeilen.append((s.y, [s]))
    return "\n".join(" ".join(t.text for t in sorted(z, key=lambda s: s.x)) for _, z in zeilen)


def _rumpf(stuecke: list[_Stueck], oben: float) -> str:
    """Freitext zwischen einer Höhe und der Fußzeile."""
    fuss = max(
        (s.y for s in stuecke if s.text.startswith("Version") and s.x < 60 and s.y < 120), default=60.0
    )
    return _zeilen([s for s in stuecke if fuss + 4 < s.y < oben])


def _erste_seite(stuecke: list[_Stueck], p: Protokoll) -> None:
    marken: dict[str, list[_Stueck]] = {}
    for s in stuecke:
        if s.x < 60:
            marken.setdefault(s.text.rstrip(":"), []).append(s)
    organisation = marken["Organisation"][0]
    alarmtext = marken.get("Alarmtext", [None])[0]

    def wert(marke: _Stueck, von: float = 100, bis: float = 1000, unter: float = 6) -> str:
        """Alles rechts neben der Beschriftung, auch wenn es umbricht."""
        return _zeilen(
            [s for s in stuecke if von <= s.x < bis and marke.y - unter < s.y < marke.y + 6]
        ).replace("\n", " ")

    p.organisation = wert(organisation, bis=400)
    p.nummer = wert(organisation, von=400)
    if m := marken.get("Beschreibung"):
        p.beschreibung = wert(m[0])
    kategorie = next((s for s in stuecke if s.text.startswith("Kategori") and s.x > 200), None)
    zusatz = [s for s in marken.get("Zusatzinformation", [])]
    teile = []
    for m in zusatz:
        neben = kategorie is not None and abs(kategorie.y - m.y) < 3
        if neben:
            p.kategorie = _zeilen(
                [s for s in stuecke if s.x > kategorie.x + 5 and abs(s.y - m.y) < 6]
            ).replace("\n", " ")
        if text := wert(m, bis=kategorie.x - 2 if neben else 1000):
            teile.append(text)
    p.zusatz = " · ".join(teile)
    if m := marken.get("Objekt"):
        p.objekt = wert(m[0])

    # Kopf: links groß das Stichwort, rechts klein die Adresse
    balken = min((s.y for s in stuecke if _ZEIT.search(s.text) and s.y > organisation.y + 20), default=1000)
    kopf = [s for s in stuecke if organisation.y + 8 < s.y < balken - 8]
    p.stichwort = _zeilen([s for s in kopf if s.groesse > 12]).replace("\n", " ")
    p.adresse = _zeilen([s for s in kopf if s.groesse <= 12]).replace("\n", " ")
    if (m := marken.get("Einsatzadresse")) and (text := wert(m[0])):
        p.adresse = text
    if alarmtext is not None:
        p.alarmtext = _rumpf(stuecke, alarmtext.y - 4)

    zeit = next((z for s in stuecke if s.y > organisation.y and (z := _ZEIT.search(s.text))), None)
    if zeit:
        tag, monat, jahr, stunde, minute, sekunde = zeit.groups()
        p.zeit = f"{int(jahr) % 100 + 2000}-{monat}-{tag}T{stunde}:{minute}:{sekunde or '00'}"


def lies_protokoll(daten: bytes) -> Protokoll:
    """PDF auswerten. KeinProtokoll, wenn es etwas anderes ist."""
    if len(daten) > MAX_BYTES or b"%PDF" not in daten[:1024]:
        raise KeinProtokoll("kein PDF oder zu groß")
    try:
        leser = PdfReader(BytesIO(daten))
        if leser.is_encrypted and not leser.decrypt(""):
            raise KeinProtokoll("verschlüsselt")
        seiten = [_stuecke(s) for s in leser.pages[:MAX_SEITEN]]
    except KeinProtokoll:
        raise
    except Exception as err:  # pypdf wirft bei kaputten Dateien alles Mögliche
        raise KeinProtokoll(f"nicht lesbar: {err}") from err

    p = Protokoll()
    texte = {s.text for s in seiten[0]} if seiten else set()
    if not {"Organisation", "Alarmtext"} <= texte:
        raise KeinProtokoll("Aufbau unbekannt")
    try:
        _erste_seite(seiten[0], p)
        lage = []
        for st in seiten[1:]:
            oben = min((s.y for s in st if s.groesse > 12 and s.y > 400), default=800) - 8
            rumpf = _rumpf(st, oben)
            if any(s.text.startswith("Lagemeldungen") for s in st):
                lage.append(rumpf)
            elif rumpf:
                p.alarmtext = f"{p.alarmtext}\n{rumpf}".strip()
        p.lagemeldungen = "\n".join(t for t in lage if t)
    except IndexError, KeyError, ValueError:
        p.pruefen = True
        p.alarmtext = p.alarmtext or _zeilen(seiten[0])

    if treffer := _NUMMER.search(p.nummer):
        p.nummer = treffer.group(0)
    p.ort = ort_aus(p.adresse)
    for feld in ("stichwort", "adresse", "beschreibung", "zusatz", "kategorie", "objekt", "nummer"):
        setattr(p, feld, getattr(p, feld)[:250])
    p.alarmtext = p.alarmtext[:MAX_TEXT]
    p.lagemeldungen = p.lagemeldungen[:MAX_TEXT]
    if not p.nummer or not p.stichwort or not p.adresse:
        p.pruefen = True
    return p
