"""Adressen ohne Internet: Hausnummern aus einer Datei unter www/karte.

Die Datei ist die CSV-Ausgabe von Overpass (OpenStreetMap), durch Tabulatoren getrennt:
@lat, @lon, addr:street, addr:housenumber, addr:place, addr:suburb, addr:city, place, name.
Zeilen mit „place“ sind Städte und Dörfer als Punkte, alle anderen Hausnummern.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import re
from typing import Any

KOPF = "@lat"
NAH = 150  # Meter: so weit darf ein Pin von der nächsten Hausnummer entfernt sein
DORF = 1000  # Meter: so weit reicht der Name eines Dorfs, wenn der Ortsteil fehlt
_M = 111_320
_NUMMER = re.compile(r"^\d{1,4}[a-z]?$")
_PLZ = re.compile(r"^\d{5}$")


def norm(text: str) -> list[str]:
    """Wörter zum Vergleichen: klein, ohne Satzzeichen, „Str.“ ausgeschrieben, ß wie ss."""
    t = text.casefold().replace("ß", "ss")
    t = re.sub(r"str\.?(?![a-zäöü])", "strasse", t)
    return re.sub(r"[^\w\s]|_", " ", t).split()


def _kurz(name: str) -> str:
    """„Erbsbühl (hintere)“ → „Erbsbühl“."""
    return re.sub(r"\s*\(.*\)$", "", name or "").strip()


@dataclass(slots=True)
class Haus:
    """Eine Hausnummer."""

    lat: float
    lon: float
    strasse: str
    nr: str
    teil: str
    stadt: str
    dorf: str | None = None  # nächstes Dorf, erst bei Bedarf bestimmt

    @property
    def nr_norm(self) -> str:
        """Hausnummer zum Vergleichen."""
        return self.nr.casefold().replace(" ", "")


@dataclass(slots=True)
class Bestand:
    """Alle Adressen einer Datei, nach Straße und nach Lage geordnet."""

    strassen: dict[str, list[Haus]] = field(default_factory=dict)
    raster: dict[tuple[int, int], list[Haus]] = field(default_factory=dict)
    orte: list[tuple[float, float, str, bool]] = field(default_factory=list)
    anzahl: int = 0


def _abstand(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return math.hypot((lat1 - lat2) * _M, (lon1 - lon2) * _M * math.cos(math.radians(lat1)))


def lies(text: str) -> Bestand:
    """Datei einlesen."""
    b = Bestand()
    if not text.startswith(KOPF):
        return b
    for zeile in text.split("\n")[1:]:
        f = zeile.rstrip("\r").split("\t")
        if len(f) < 7:
            continue
        try:
            lat, lon = float(f[0]), float(f[1])
        except ValueError:
            continue
        if len(f) > 7 and f[7]:
            if len(f) > 8 and f[8]:
                b.orte.append((lat, lon, _kurz(f[8]), f[7] == "village"))
            continue
        strasse = f[2] or f[4]  # Weiler haben statt der Straße nur den Ortsnamen
        if not strasse or not f[3].strip():
            continue
        h = Haus(lat, lon, strasse, f[3].strip(), _kurz(f[5]), f[6])
        b.strassen.setdefault(_schluessel(strasse), []).append(h)
        b.raster.setdefault((int(lat * 200), int(lon * 125)), []).append(h)
        b.anzahl += 1
    return b


def _schluessel(strasse: str) -> str:
    """Straßenname ohne Leerzeichen: „Kronacher Straße“ und „Kronacherstr.“ sind dasselbe."""
    return "".join(norm(strasse))


def _ort(b: Bestand, h: Haus) -> str:
    """Ortsteil wie in den Einsatzprotokollen, sonst die Stadt."""
    if h.teil:
        return h.teil
    if h.dorf is None:
        nah = min(b.orte, key=lambda o: _abstand(h.lat, h.lon, o[0], o[1]), default=None)
        h.dorf = nah[2] if nah and nah[3] and _abstand(h.lat, h.lon, nah[0], nah[1]) <= DORF else ""
    return h.dorf or h.stadt


def _ort_passt(b: Bestand, h: Haus, woerter: list[str]) -> int:
    """2: der Ortsteil selbst ist gemeint, 1: nur die Stadt passt, 0: passt nicht."""

    def alle(namen: list[str]) -> bool:
        return all(any(n.startswith(w) for n in namen) for w in woerter)

    if alle(norm(_ort(b, h))):
        return 2
    return int(alle([w for n in (_ort(b, h), h.teil, h.stadt) for w in norm(n)]))


def _zeige(b: Bestand, h: Haus, plz: str, art: str = "haus", sicher: bool = False) -> dict[str, Any]:
    ort = _ort(b, h)
    vorn = f"{h.strasse} {h.nr}" if art == "haus" else h.strasse
    hinten = " ".join(x for x in (plz, ort if ort != h.strasse else h.stadt) if x)
    return {
        "adresse": ", ".join(x for x in (vorn, hinten) if x),
        "name": "",
        "lat": round(h.lat, 6),
        "lon": round(h.lon, 6),
        "art": art,
        "plz": plz,
        "orte": [x for x in dict.fromkeys((ort, h.teil, h.stadt)) if x],
        "sicher": sicher,
        "lokal": True,
    }


def _zerlege(text: str) -> tuple[str, str, list[tuple[list[str], list[str]]]]:
    """Postleitzahl, Hausnummer und die möglichen Teilungen in Straße und Ort."""
    woerter = norm(text)
    plz = next((w for w in woerter if _PLZ.match(w)), "")
    woerter = [w for w in woerter if not _PLZ.match(w)]
    stelle = next((i for i, w in enumerate(woerter) if i and _NUMMER.match(w)), None)
    if stelle is None:
        # Ohne Hausnummer kann das Ende der Eingabe schon der Ort sein.
        return plz, "", [(woerter[:i], woerter[i:]) for i in range(len(woerter), 0, -1)]
    nr, rest = woerter[stelle], woerter[stelle + 1 :]
    if rest and len(rest[0]) == 1 and rest[0].isalpha() and nr.isdigit():  # „12 a“
        nr, rest = nr + rest[0], rest[1:]
    return plz, nr, [(woerter[:stelle], rest)]


def suche(b: Bestand, text: str, mitte: tuple[float, float], hoechstens: int = 6) -> list[dict[str, Any]]:
    """Treffer zu „Hofer Str. 12, 95119 Naila“, auch wenn erst ein Teil getippt ist.

    „sicher“ ist ein Treffer nur, wenn Straße und Hausnummer ganz stimmen und es
    ihn am genannten Ort genau einmal gibt. Nur solche werden ohne Nachfrage übernommen.
    """
    plz, nr, teilungen = _zerlege(text)

    def nah(h: Haus) -> float:
        return _abstand(mitte[0], mitte[1], h.lat, h.lon)

    for vorn, ort in teilungen:
        anfang = "".join(vorn)
        if len(anfang) < 3:
            continue
        haeuser = [h for name, liste in b.strassen.items() if name.startswith(anfang) for h in liste]
        if not haeuser:
            continue
        am_ort = haeuser
        if ort:
            stufen = [(_ort_passt(b, h, ort), h) for h in haeuser]
            beste = max(s for s, _ in stufen)
            am_ort = [h for s, h in stufen if s == beste] if beste else []
            if not am_ort and not nr:
                continue  # vielleicht gehört ein Wort mehr zum Ort
        aus: list[dict[str, Any]] = []
        genau = [h for h in am_ort if nr and h.nr_norm == nr]
        if nr and ort and not am_ort:
            # Ort in der Datei anders benannt: nur gelten lassen, wenn es die Adresse genau einmal gibt.
            einzig = [h for h in haeuser if h.nr_norm == nr and _schluessel(h.strasse) == anfang]
            genau = einzig if len({(h.strasse, _ort(b, h)) for h in einzig}) == 1 else []
        if genau:
            voll = [h for h in genau if _schluessel(h.strasse) == anfang]
            sicher = bool(voll) and len({(h.strasse, _ort(b, h)) for h in genau}) == 1
            aus = [_zeige(b, h, plz, sicher=sicher) for h in sorted(genau, key=nah)]
        if nr:
            # Hausnummer vielleicht erst angefangen: 1 → 10, 12
            weiter = [h for h in am_ort if h.nr_norm.startswith(nr) and h.nr_norm != nr]
            aus += [_zeige(b, h, plz) for h in sorted(weiter, key=lambda h: (len(h.nr), h.nr_norm, nah(h)))]
        # Dazu die Straße selbst, je Ort einmal, an der Hausnummer in ihrer Mitte
        gruppen: dict[tuple[str, str], list[Haus]] = {}
        for h in am_ort:
            gruppen.setdefault((h.strasse, _ort(b, h)), []).append(h)
        for gruppe in sorted(gruppen.values(), key=lambda g: nah(g[0])):
            lat = sum(h.lat for h in gruppe) / len(gruppe)
            lon = sum(h.lon for h in gruppe) / len(gruppe)
            mitte_haus = min(gruppe, key=lambda h, lat=lat, lon=lon: _abstand(lat, lon, h.lat, h.lon))
            aus.append(_zeige(b, mitte_haus, plz, "strasse"))
        einmal = list({t["adresse"]: t for t in reversed(aus)}.values())[::-1]
        if einmal:
            return einmal[:hoechstens]
    # Kein Straßenname: vielleicht ein Ort
    alle = "".join(w for vorn, _ in teilungen[:1] for w in vorn)
    if len(alle) < 3 or nr:
        return []
    orte = sorted(b.orte, key=lambda o: _abstand(mitte[0], mitte[1], o[0], o[1]))
    return [
        {
            "adresse": " ".join(x for x in (plz, name) if x),
            "name": "",
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "art": "ort",
            "plz": plz,
            "orte": [name],
            "sicher": False,
            "lokal": True,
        }
        for lat, lon, name, _ in orte
        if _schluessel(name).startswith(alle)
    ][:hoechstens]


def zu_punkt(b: Bestand, lat: float, lon: float) -> dict[str, Any] | None:
    """Nächste Hausnummer zu einem Punkt, wenn eine in der Nähe liegt."""
    y, x = int(lat * 200), int(lon * 125)
    nah = [h for i in (-1, 0, 1) for j in (-1, 0, 1) for h in b.raster.get((y + i, x + j), ())]
    if not nah:
        return None
    h = min(nah, key=lambda h: _abstand(lat, lon, h.lat, h.lon))
    return _zeige(b, h, "") if _abstand(lat, lon, h.lat, h.lon) <= NAH else None


def finde_datei(ordner: Path, bevorzugt: str | None) -> Path | None:
    """Die Datei, die der Sensor nennt, sonst die neueste passende."""
    if bevorzugt and re.fullmatch(r"[\w.-]+\.csv", bevorzugt) and (ordner / bevorzugt).is_file():
        return ordner / bevorzugt
    dateien = sorted(ordner.glob("adressen*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    return dateien[0] if dateien else None
