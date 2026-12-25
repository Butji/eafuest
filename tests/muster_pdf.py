"""Erzeugt ein Protokoll im Aufbau von Alamos FE2 mit erfundenen Angaben."""

from io import BytesIO

from reportlab.pdfgen import canvas


def pdf(nr, orga="EAFüSt Naila", lage="12:10 Erkundung läuft\n12:20 zweiter Keller betroffen"):
    b = BytesIO()
    c = canvas.Canvas(b, pagesize=(595, 842))

    def t(x, y, s, g=10):
        c.setFont("Helvetica", g)
        c.drawString(x, y, s)

    def kopf(o):
        t(25, 804, o, 14)
        t(20, 779, "Keller unter Wasser in größerem Umfang", 14)
        t(330, 786, "Sehr lange Straßenbezeichnung am Hang 12b,")
        t(430, 775, "95119 Lippertsgrün")

    kopf("26.12.25 12:00:01 bis 26.12.25 12:00:02")
    t(20, 754, "Organisation")
    t(120, 754, orga)
    t(423, 754, nr)
    t(20, 738, "Beschreibung")
    t(120, 738, "THL Unwetter")
    t(20, 722, "Zusatzinformation")
    t(120, 722, "Zufahrt über Hof")
    t(302, 722, "Kategori")
    t(350, 722, "THL 1")
    t(20, 706, "Objekt")
    t(120, 706, "Grundschule")
    t(20, 690, "Zusatzinformation")
    t(120, 690, "Schlüssel bei Hausmeister")
    t(20, 672, "Alarmtext", 8)
    for i, z in enumerate(
        ["Wasser steht 40 cm hoch,", "Heizöl schwimmt oben.", "Anrufer: Erika Beispiel, Tel. 0151 23456789"]
    ):
        t(20, 659 - i * 12, z)
    t(20, 42, "Version", 8)
    t(70, 42, "14.05.2024", 8)
    t(466, 39, "Seite 1 von 1", 14)
    t(20, 26, "Logging-ID", 8)
    t(70, 27, "00999")
    c.showPage()
    kopf("Lagemeldungen")
    for i, z in enumerate(lage.split("\n")):
        t(20, 740 - i * 12, z)
    t(20, 58, "Version", 8)
    t(20, 42, "Externe-ID", 8)
    t(70, 41, nr)
    c.save()
    return b.getvalue()
