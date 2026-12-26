"""Adresssuche in der lokalen Datei."""

from custom_components.eafuest.adressen_lokal import lies, norm, suche, zu_punkt
from custom_components.eafuest.protokoll import ort_aus

KOPF = "@lat\t@lon\taddr:street\taddr:housenumber\taddr:place\taddr:suburb\taddr:city\tplace\tname"
ZEILEN = [
    "50.3312\t11.7105\tHofer Straße\t12\t\t\tNaila\t\t",
    "50.3313\t11.7107\tHofer Straße\t12a\t\t\tNaila\t\t",
    "50.3314\t11.7109\tHofer Straße\t1\t\t\tNaila\t\t",
    "50.3316\t11.7113\tHofer Straße\t10\t\t\tNaila\t\t",
    "50.3200\t11.9100\tHofer Straße\t12\t\t\tHof\t\t",
    "50.3021\t11.7015\tDorfstraße\t5\t\tMarlesreuth\tNaila\t\t",
    "50.3601\t11.7301\tDorfstraße\t5\t\t\tNaila\t\t",  # ohne Ortsteil, liegt bei Marxgrün
    "50.2900\t11.6500\t\t3\tCulmitz\t\tNaila\t\t",
    "50.3400\t11.7200\tKronacher Straße\t7\t\t\tNaila\t\t",
    "50.3299\t11.7048\t\t\t\t\t\ttown\tNaila",
    "50.3600\t11.7300\t\t\t\t\t\tvillage\tMarxgrün",
    "50.2901\t11.6501\t\t\t\t\t\tvillage\tCulmitz",
    "kaputt\tx",
]
B = lies("\n".join([KOPF, *ZEILEN]))
NAILA = (50.33, 11.70)


def finde(text):
    return suche(B, text, NAILA)


def test_einlesen():
    assert (B.anzahl, len(B.orte)) == (9, 3)
    assert lies("irgendwas").anzahl == 0
    assert norm("Hofer Str. 12, 95119 Naila") == ["hofer", "strasse", "12", "95119", "naila"]


def test_genaue_adresse():
    t = finde("Hofer Str. 12, 95119 Naila")[0]
    assert t["adresse"] == "Hofer Straße 12, 95119 Naila"
    assert (t["lat"], t["lon"], t["art"], t["sicher"], t["lokal"]) == (50.3312, 11.7105, "haus", True, True)
    assert finde("Hoferstr. 12a Naila")[0]["adresse"] == "Hofer Straße 12a, Naila"
    assert finde("Hofer Straße 12 a, Naila")[0]["adresse"] == "Hofer Straße 12a, Naila"


def test_gleiche_adresse_in_zwei_orten():
    t = finde("Hofer Straße 12")
    assert [x["adresse"] for x in t[:2]] == ["Hofer Straße 12, Naila", "Hofer Straße 12, Hof"]
    assert not t[0]["sicher"] and not t[1]["sicher"]
    assert finde("Hofer Straße 12, Hof")[0]["sicher"]


def test_ortsteil():
    t = finde("Dorfstraße 5, 95119 Marlesreuth")[0]
    assert (t["adresse"], t["sicher"], t["lat"]) == ("Dorfstraße 5, 95119 Marlesreuth", True, 50.3021)
    # Ortsteil fehlt in den Daten: das nächste Dorf zählt
    t = finde("Dorfstraße 5, Marxgrün")[0]
    assert (t["adresse"], t["sicher"], t["lat"]) == ("Dorfstraße 5, Marxgrün", True, 50.3601)
    # Nur die Stadt genannt: zwei Möglichkeiten, also nicht von selbst übernehmen
    assert [x["sicher"] for x in finde("Dorfstraße 5, Naila")[:2]] == [False, False]


def test_weiler_ohne_strasse():
    t = finde("Culmitz 3")[0]
    assert (t["adresse"], t["sicher"]) == ("Culmitz 3, Naila", True)


def test_beim_tippen():
    assert [x["adresse"] for x in finde("Hofer Str 1 Nai")] == [
        "Hofer Straße 1, Naila",
        "Hofer Straße 10, Naila",
        "Hofer Straße 12, Naila",
        "Hofer Straße 12a, Naila",
        "Hofer Straße, Naila",
    ]
    assert not any(x["sicher"] for x in finde("Hofer Str 1 Nai")[1:])
    t = finde("Kronach")
    assert (t[0]["adresse"], t[0]["art"], t[0]["sicher"]) == ("Kronacher Straße, Naila", "strasse", False)
    assert [x["adresse"] for x in finde("Hofer Straße Hof")] == ["Hofer Straße, Hof"]
    assert finde("Ho") == []


def test_nur_teil_der_strasse_ist_nie_sicher():
    assert not finde("Hof 12, Hof")[0]["sicher"]


def test_unbekannt_und_ort():
    assert finde("Waldweg 99, 95119 Naila") == []
    assert finde("Hofer Straße 99, Naila")[0]["art"] == "strasse"
    t = finde("Marxgr")[0]
    assert (t["adresse"], t["art"], t["sicher"]) == ("Marxgrün", "ort", False)


def test_ort_anders_benannt_aber_eindeutig():
    t = finde("Kronacher Straße 7, 95119 Unterklingensporn")
    assert (t[0]["adresse"], t[0]["sicher"]) == ("Kronacher Straße 7, 95119 Naila", True)
    assert finde("Hofer Straße 12, Unterklingensporn") == []


def test_zu_punkt():
    assert zu_punkt(B, 50.33125, 11.71055)["adresse"] == "Hofer Straße 12, Naila"
    assert zu_punkt(B, 50.40, 11.60) is None
    assert zu_punkt(B, 50.3330, 11.7105) is None  # 200 m daneben


def test_ort_aus_ohne_postleitzahl():
    assert ort_aus("Dorfstraße 5, 95119 Marlesreuth") == "Marlesreuth"
    assert ort_aus("Dorfstraße 5, Marlesreuth") == "Marlesreuth"
    assert ort_aus("Dorfstraße 5") == ""
    assert ort_aus("Hofer Straße, Haus 5") == ""
