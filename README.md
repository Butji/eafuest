# EAFüSt

Integration für Home Assistant: verteilt nicht zeitkritische Einsätze (Keller unter Wasser, Baum auf Fahrbahn) auf eigene Fahrzeuge, Außenorte und externe Kräfte.

- **Eingang:** liest Alamos-FE2-Protokolle (PDF) aus einem IMAP-Postfach. Das Postfach wird nur lesend geöffnet, Mails bleiben ungelesen, andere Mails werden nicht geladen. Zusätzlich PDF von Hand einlesen oder Einsatz selbst anlegen.
- **Disposition:** neue Einsätze ansehen, einer oder mehreren Einheiten zuweisen, Status und Rückmeldungen verfolgen.
- **Tablets:** zugewiesene Einsätze mit Navigation, Status 1–6 und 0, vordefinierten und eigenen Rückmeldungen. Im Funkloch werden Meldungen gespeichert und später nachgesendet.
- **Antwortpflicht:** Bei jeder Zuweisung kommt eine kritische Meldung mit Ansage aufs Tablet (Companion-App, Android). Sie wird jede Minute wiederholt, höchstens zehnmal, bis jemand „Verstanden“, „Status 3“ oder „Nicht möglich“ antwortet. Antworten, Absagen und ausbleibende Antworten stehen im Dashboard der EAFüSt.
- **Externe Kräfte:** eigene Seite je Einheit mit Link und Passwort, ohne HA-Konto.

## Installation

1. Repository im Marketplace als eigenes Repository vom Typ „Integration“ hinzufügen und herunterladen.
2. Home Assistant neu starten.
3. **Einstellungen › Geräte & Dienste › Integration hinzufügen › EAFüSt**. Ohne Server startet sie ohne Mailabruf, das Postfach lässt sich über „Neu konfigurieren“ nachtragen.
4. Unter „Konfigurieren“ festlegen, wer disponieren darf, und die öffentliche Adresse für die externen Links eintragen.
5. `karten/eafuest-leitstelle.js` und `karten/eafuest-tablet.js` als Dashboard-Ressourcen (JavaScript-Modul) einbinden.

| Karte | Zweck |
|---|---|
| `custom:eafuest-dispo-card` | Einsätze verteilen und verfolgen |
| `custom:eafuest-einheiten-card` | Einheiten, Links, Passwörter, Rückmeldungen |
| `custom:eafuest-einsaetze-card` | Fahrzeug-Tablet; erkennt die Einheit am Namen des Benutzers oder der Person |

Alle Karten für Ansichten vom Typ „Panel“.

## Externe Seite

- Der Link enthält 192 Bit Zufall, gespeichert wird vom Passwort nur ein scrypt-Prüfwert.
- Nach fünf Fehlversuchen wartet die Gegenstelle, mit jedem weiteren länger. Zusätzlich gilt eine Grenze je Link.
- Eine Einheit sieht nur ihre Einsätze. Beschriftete Meldernamen („Melder: …“) und Telefonnummern werden entfernt. Namen ohne Beschriftung im Fließtext erkennt der Filter nicht, dafür lässt sich der Text für Externe je Einsatz ändern.
- Sperren, neues Passwort oder neuer Link beenden offene Anmeldungen sofort.
- Status 0 geht nur an die EAFüSt, nicht an die Leitstelle. Die Seite weist darauf hin.

## Entitäten und Ereignisse

`sensor.eafust_neue_einsatze`, `sensor.eafust_laufende_einsatze`, `binary_sensor.eafust_postfach`

Ereignisse für Automationen: `eafuest_neuer_einsatz`, `eafuest_zugewiesen` (mit `einheit`), `eafuest_antwort`, `eafuest_status`, `eafuest_rueckmeldung`.

Das Tablet einer Einheit wird am Funkrufnamen erkannt („Naila 23/1“ → `notify.mobile_app_…_23_1`) und lässt sich in der Karte „Einheiten“ ändern. Dort gibt es auch eine Testmeldung.

## Entwicklung

Die Oberfläche liegt in `quelle/` und wird mit `python3 quelle/bauen.py` zusammengesetzt. Tests: `pip install pytest pypdf reportlab`, dann `pytest tests`.
