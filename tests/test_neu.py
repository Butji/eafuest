"""Adressen, Durchsagetext und Ton: alles, was ohne laufendes Home Assistant prüfbar ist."""

import io
import wave

from custom_components.eafuest.adressen import lies_treffer, passt
from custom_components.eafuest.durchsage import RATE, ansagetext, sprechbar, zusammensetzen
from custom_components.eafuest.protokoll import ort_der_einheit


def _merkmal(lat=50.33, lon=11.7, **eigenschaften):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": eigenschaften}


def test_hausnummer():
    t = lies_treffer(
        _merkmal(type="house", street="Hofer Straße", housenumber="12", postcode="95119", city="Naila")
    )
    assert t["adresse"] == "Hofer Straße 12, 95119 Naila"
    assert (t["lat"], t["lon"], t["art"]) == (50.33, 11.7, "haus")


def test_ortsteil_statt_stadt():
    m = _merkmal(
        type="house",
        street="Dorfstraße",
        housenumber="5",
        postcode="95119",
        city="Naila",
        district="Marlesreuth",
    )
    assert lies_treffer(m, ["Marlesreuth"])["adresse"] == "Dorfstraße 5, 95119 Marlesreuth"
    assert lies_treffer(m)["adresse"] == "Dorfstraße 5, 95119 Naila"


def test_strasse_objekt_und_ort():
    assert lies_treffer(_merkmal(type="street", name="Kronacher Straße", postcode="95119", city="Naila")) == {
        "adresse": "Kronacher Straße, 95119 Naila",
        "name": "",
        "lat": 50.33,
        "lon": 11.7,
        "art": "strasse",
        "plz": "95119",
        "orte": ["Naila"],
    }
    bad = lies_treffer(
        _merkmal(
            type="other", name="Freibad", street="Badstraße", housenumber="1", postcode="95119", city="Naila"
        )
    )
    assert (bad["name"], bad["adresse"], bad["art"]) == ("Freibad", "Badstraße 1, 95119 Naila", "haus")
    ort = lies_treffer(_merkmal(type="city", name="Naila", postcode="95119"))
    assert (ort["adresse"], ort["art"]) == ("95119 Naila", "ort")


def test_unbrauchbare_antworten():
    assert lies_treffer({"properties": {"name": "x"}}) is None
    assert lies_treffer(_merkmal()) is None


def test_nur_passende_treffer_ohne_nachfrage():
    naila = lies_treffer(
        _merkmal(type="house", street="Hofer Straße", housenumber="12", postcode="95119", city="Naila")
    )
    assert passt(naila, "Hofer Str. 12, 95119 Naila")
    assert passt(naila, "Hofer Straße 12 Naila")
    assert not passt(naila, "Hofer Straße 12, 95028 Hof")
    assert not passt(naila, "Waldweg 99, 95119 Naila")
    assert not passt(lies_treffer(_merkmal(type="city", name="Naila", postcode="95119")), "95119 Naila")


def test_sprechbar():
    assert sprechbar("Hofer Str. 12, 95119 Naila") == "Hofer Straße 12, Naila"
    assert sprechbar("Hauptstr. 3\nNaila 40/1") == "Hauptstraße 3. Naila 40 1"


def _einsatz(**mehr):
    return {
        "stichwort": "Zimmerbrand",
        "adresse": "Weg 1, 95119 Naila",
        "alarmtext": "",
        "ansage": "",
        **mehr,
    }


def test_ansagetext():
    e = _einsatz(alarmtext="Rauch im 1. OG\nMelder: Max Muster, 09282 12345")
    text = ansagetext(e, "Achtung, Übung.", ["Florian 40/1", "Florian 30/1"])
    assert text == (
        "Achtung, Übung. Zimmerbrand. Weg 1, Naila. Rauch im 1. OG. Alarmiert: Florian 40 1 und Florian 30 1."
    )
    assert "Muster" not in text and "12345" not in text
    assert ansagetext(_einsatz(ansage="Katze auf dem Dach"), "Übung") == "Übung. Katze auf dem Dach."
    assert ansagetext(_einsatz(alarmtext="Zimmerbrand"), "") == "Zimmerbrand. Weg 1, Naila."


def _wav(sekunden: float, rate: int = RATE) -> bytes:
    ziel = io.BytesIO()
    with wave.open(ziel, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(2 * int(rate * sekunden)))
    return ziel.getvalue()


def test_gong_vor_der_sprache():
    ohne, dauer_ohne = zusammensetzen(_wav(1.0), gong=False)
    mit, dauer_mit = zusammensetzen(_wav(1.0), gong=True)
    assert abs(dauer_ohne - 1.4) < 0.01 and abs(dauer_mit - 4.1) < 0.01
    with wave.open(io.BytesIO(mit)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2)
        anfang = w.readframes(RATE)
    assert max(anfang) > 0 and len(mit) > len(ohne)


def test_falsches_tonformat():
    try:
        zusammensetzen(_wav(1.0, 16000), gong=True)
    except ValueError:
        return
    raise AssertionError("16 kHz hätte abgelehnt werden müssen")


def test_ort_der_einheit():
    assert ort_der_einheit("Marxgrün 43/1") == "Marxgrün"
    assert ort_der_einheit("Marxgrün 65/1") == "Marxgrün"
    assert ort_der_einheit("Culmitz") == "Culmitz"
    assert ort_der_einheit("Florian Lippertsgrün 44/1") == "Lippertsgrün"
    assert ort_der_einheit("FF Marlesreuth 43/1") == "Marlesreuth"
    assert ort_der_einheit(" Bad Steben 10/1 ") == "Bad Steben"
    assert ort_der_einheit("44/1") == ""
