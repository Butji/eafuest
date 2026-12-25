"""Prüft Protokollauswertung und Datenschutzfilter. Start: pytest tests"""

from pathlib import Path
import sys

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1] / "custom_components" / "eafuest")]

from datenschutz import ohne_melder  # noqa: E402
from muster_pdf import pdf  # noqa: E402
from protokoll import KeinProtokoll, lies_protokoll  # noqa: E402


def test_alle_felder():
    p = lies_protokoll(pdf("T 4.4 251226 007"))
    assert p.nummer == "T 4.4 251226 007"
    assert p.stichwort == "Keller unter Wasser in größerem Umfang"
    assert p.adresse == "Sehr lange Straßenbezeichnung am Hang 12b, 95119 Lippertsgrün"
    assert p.ort == "Lippertsgrün"
    assert p.organisation == "EAFüSt Naila"
    assert p.zeit == "2025-12-26T12:00:01"
    assert p.alarmtext.count("\n") == 2
    assert p.lagemeldungen.startswith("12:10")
    assert (p.kategorie, p.objekt, p.pruefen) == ("THL 1", "Grundschule", False)


@pytest.mark.parametrize("daten", [b"", b"kein pdf", b"%PDF-1.4 abgeschnitten"])
def test_anderes_wird_abgelehnt(daten):
    with pytest.raises(KeinProtokoll):
        lies_protokoll(daten)


@pytest.mark.parametrize(
    ("vorher", "nachher"),
    [
        ("Wasser 30 cm\nMelder: Max Muster, 09282 12345", "Wasser 30 cm"),
        ("Baum auf Straße, Tel. 0171/2345678", "Baum auf Straße"),
        ("Rückruf: +49 171 2345678", ""),
        ("Baum auf B173 seit 10:30 Uhr, 2 Pkw", "Baum auf B173 seit 10:30 Uhr, 2 Pkw"),
        ("Hofer Straße 12, 95119 Naila", "Hofer Straße 12, 95119 Naila"),
        ("Einsatz 16.02.2025 09:15", "Einsatz 16.02.2025 09:15"),
    ],
)
def test_ohne_melder(vorher, nachher):
    assert ohne_melder(vorher) == nachher
