"""Konstanten für EAFüSt."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "eafuest"
NAME: Final = "EAFüSt"
VERSION: Final = "0.5.1"

SPEICHER_VERSION: Final = 1

CONF_SERVER: Final = "server"
CONF_PORT: Final = "port"
CONF_BENUTZER: Final = "benutzer"
CONF_PASSWORT: Final = "passwort"
CONF_ORDNER: Final = "ordner"
CONF_ABSENDER: Final = "absender"
CONF_ORGANISATION: Final = "organisation"
CONF_DISPONENTEN: Final = "disponenten"
CONF_ADRESSE: Final = "adresse"

STANDARD_ORGANISATION: Final = "EAFüSt Naila"
ABRUF_SEKUNDEN: Final = 30

ART_FAHRZEUG: Final = "fahrzeug"
ART_ORT: Final = "ort"
ART_EXTERN: Final = "extern"
ART_BF: Final = "bf"  # Einheit eines Berufsfeuerwehrtags, streng getrennt vom Einsatzbetrieb
ARTEN: Final = (ART_FAHRZEUG, ART_ORT, ART_EXTERN, ART_BF)
# An Übungen nehmen Übungseinheiten teil und, wenn ausgewählt, eigene Fahrzeuge und Außenorte.
ARTEN_UEBUNG: Final = (ART_BF, ART_FAHRZEUG, ART_ORT)
# Steht auf Tablets und in Meldungen vor dem Stichwort, damit eine Übung nie wie ein Einsatz aussieht.
UEBUNG_VORSATZ: Final = "ÜBUNG: "

STANDARD_EINHEITEN: Final = (
    ("Naila 10/1", ART_FAHRZEUG),
    ("Naila 11/1", ART_FAHRZEUG),
    ("Naila 23/1", ART_FAHRZEUG),
    ("Naila 30/1", ART_FAHRZEUG),
    ("Naila 40/1", ART_FAHRZEUG),
    ("Naila 41/1", ART_FAHRZEUG),
    ("Naila 56/1", ART_FAHRZEUG),
    ("Naila 61/1", ART_FAHRZEUG),
    ("Lippertsgrün 44/1", ART_ORT),
    ("Marlesreuth 43/1", ART_ORT),
    ("Culmitz 44/1", ART_ORT),
    ("Marxgrün 43/1", ART_ORT),
    ("Marxgrün 65/1", ART_ORT),
)

STANDARD_RUECKMELDUNGEN: Final = (
    "Einsatzstelle erkundet",
    "Arbeiten laufen",
    "Dauert länger als 1 Stunde",
    "Weitere Kräfte erforderlich",
    "Weiteres Material erforderlich",
    "Drehleiter erforderlich",
    "Tauchpumpe / Wassersauger erforderlich",
    "Energieversorger erforderlich",
    "Bauhof / Straßenmeisterei erforderlich",
    "Polizei erforderlich",
    "Kein Tätigwerden erforderlich",
    "Adresse nicht gefunden",
    "Niemand anzutreffen",
    "Einsatzstelle übergeben",
    "Baum beseitigt, Straße frei",
    "Keller ausgepumpt",
    "Gebäude gesichert",
)

STATUS_TEXT: Final = {
    0: "Dringender Sprechwunsch",
    1: "Frei über Funk",
    2: "Frei auf Wache",
    3: "Einsatz übernommen",
    4: "Am Einsatzort",
    5: "Sprechwunsch",
    6: "Nicht einsatzbereit",
}

FERTIG: Final = 9  # Zuweisung abgeschlossen

# Kritische Meldung aufs Tablet: jede Minute, höchstens zehnmal.
MELDUNG_ALLE_SEKUNDEN: Final = 60
MELDUNG_HOECHSTENS: Final = 10
MELDUNG_ZIEL: Final = "/fahrzeug-tablet/eafuest"

# Web-Push: Meldung aufs Handy über die externe Seite.
# Nachrichten gehen nur an diese Push-Dienste (Chrome und Verwandte, Safari, Firefox, Edge).
PUSH_DIENSTE: Final = (
    "fcm.googleapis.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)
# Die Dienste verlangen eine Kontaktangabe des Absenders.
PUSH_KONTAKT: Final = "https://github.com/Butji/eafuest"
PUSH_GUELTIG_SEKUNDEN: Final = 12 * 3600
PUSH_JE_EINHEIT: Final = 30
# So oft darf ein Dienst ein Abo hintereinander ablehnen, bevor es entfernt wird.
PUSH_FEHLER_HOECHSTENS: Final = 20

BILDER_JE_EINSATZ: Final = 80
BILDER_JE_EXTERNER_EINHEIT: Final = 25

EREIGNIS_NEU: Final = f"{DOMAIN}_neuer_einsatz"
EREIGNIS_ZUGEWIESEN: Final = f"{DOMAIN}_zugewiesen"
EREIGNIS_ANTWORT: Final = f"{DOMAIN}_antwort"
EREIGNIS_BILD: Final = f"{DOMAIN}_bild"
EREIGNIS_STATUS: Final = f"{DOMAIN}_status"
EREIGNIS_RUECKMELDUNG: Final = f"{DOMAIN}_rueckmeldung"

SIGNAL: Final = f"{DOMAIN}_neu"

# Kommt über Alamos FE2 ein echter Alarm, löst Home Assistant dieses Ereignis aus.
EREIGNIS_ECHTER_ALARM: Final = "fe2_alarm"

LESE_LINKS_JE_EINHEIT: Final = 12

# Entitäten darf nur ein Administrator festlegen, den Rest auch die EAFüSt.
EINSTELLUNGEN_ADMIN: Final = {
    "monitor_auf": ("button", "script"),
    "monitor_zu": ("button", "script"),
    "bildschirme": ("media_player",),
    "ziele": ("media_player",),
    "stimme": ("tts",),
}
STANDARD_EINSTELLUNGEN: Final = {
    "monitor_auf": None,
    "monitor_zu": None,
    "bildschirme": [],
    "ziele": [],
    "stimme": None,
    "gong": True,
    # Adressen, die in der lokalen Datei fehlen, beim Kartendienst im Internet suchen
    "adressen_internet": False,
    "auto_bf": True,
    "auto_echt": False,
    "vorspann_bf": "Achtung, Übung. Einsatz für den Berufsfeuerwehrtag.",
    "vorspann_echt": "Einsatz für die EAFüSt.",
}
