# EAFüSt

Integration für Home Assistant: verteilt nicht zeitkritische Einsätze (Keller unter Wasser, Baum auf Fahrbahn) auf eigene Fahrzeuge, Außenorte und externe Kräfte.

- **Eingang:** liest Alamos-FE2-Protokolle (PDF) aus einem IMAP-Postfach. Das Postfach wird nur lesend geöffnet, Mails bleiben ungelesen, andere Mails werden nicht geladen. Zusätzlich PDF von Hand einlesen oder Einsatz selbst anlegen.
- **Disposition:** neue Einsätze ansehen, einer oder mehreren Einheiten zuweisen, Status und Rückmeldungen verfolgen.
- **Tablets:** zugewiesene Einsätze mit Navigation, Status 1–6 und 0, vordefinierten und eigenen Rückmeldungen. Im Funkloch werden Meldungen gespeichert und später nachgesendet.
- **Antwortpflicht:** Bei jeder Zuweisung kommt eine kritische Meldung mit Ansage aufs Tablet (Companion-App, Android). Sie wird jede Minute wiederholt, höchstens zehnmal, bis jemand „Verstanden“, „Status 3“ oder „Nicht möglich“ antwortet. Antworten, Absagen und ausbleibende Antworten stehen im Dashboard der EAFüSt.
- **Externe Kräfte:** eigene Seite je Einheit mit Link und Passwort, ohne HA-Konto.
- **Benachrichtigung aufs Handy:** Wer auf dieser Seite Benachrichtigungen einschaltet, wird bei jeder Zuweisung gerufen, auch bei gesperrtem Handy und geschlossener Seite, jede Minute, bis jemand antwortet. Ohne App.
- **AAO-Hinweis (optional):** beim Anlegen eines Einsatzes Stichwort suchen und sehen, was die Alarm- und Ausrückeordnung fordert, ebenso im Einsatz und beim Zuweisen.
- **Bilder je Einsatz:** Foto mit der Kamera des Geräts oder aus der Galerie, am Tablet, auf der externen Seite und in der EAFüSt. Im Funkloch bleiben Bilder im Browser gespeichert und gehen später raus.
- **Anleitungen:** eingebaut in alle Karten und in die externe Seite.
- **Planen:** Einsätze vorab anlegen, mit Einheiten, und später per Knopf oder zur festen Uhrzeit alarmieren.
- **Adresse und Karte:** Beim Anlegen wird die Adresse gesucht und auf der Karte gezeigt, der Pin lässt sich setzen und verschieben.
- **Alarmmonitor:** eigene Ansicht für große Bildschirme, nur im eigenen Netz erreichbar. Sie schließt sich bei einem echten Alarm von selbst.
- **Durchsage:** Gong und Alarmtext über Lautsprecher in Home Assistant, mit lokaler Sprachausgabe. Die Seite der Einheiten liest neue Alarme vor.
- **Berufsfeuerwehrtag:** eigener Übungsbereich mit frei angelegten Einheiten, einem Link für den Einheitsführer und beliebig vielen Nur-Lese-Links, streng getrennt vom Einsatzbetrieb.

## Installation

1. Repository im Marketplace als eigenes Repository vom Typ „Integration“ hinzufügen und herunterladen.
2. Home Assistant neu starten.
3. **Einstellungen › Geräte & Dienste › Integration hinzufügen › EAFüSt**. Ohne Server startet sie ohne Mailabruf, das Postfach lässt sich über „Neu konfigurieren“ nachtragen.
4. Unter „Konfigurieren“ festlegen, wer disponieren darf, und die öffentliche Adresse für die externen Links eintragen.
5. `karten/eafuest-leitstelle.js`, `karten/eafuest-einheiten.js`, `karten/eafuest-anlegen.js`, `karten/eafuest-anleitung.js` und `karten/eafuest-tablet.js` als Dashboard-Ressourcen (JavaScript-Modul) einbinden.

| Karte | Zweck |
|---|---|
| `custom:eafuest-dispo-card` | Einsätze verteilen und verfolgen |
| `custom:eafuest-dispo-card` mit `bereich: bf` | dasselbe für den Berufsfeuerwehrtag |
| `custom:eafuest-einheiten-card` | Einheiten, Links, Passwörter, Rückmeldungen |
| `custom:eafuest-einsaetze-card` | Fahrzeug-Tablet; erkennt die Einheit am Namen des Benutzers oder der Person |

Alle Karten für Ansichten vom Typ „Panel“.

## Externe Seite

- Der Link enthält 192 Bit Zufall, gespeichert wird vom Passwort nur ein scrypt-Prüfwert.
- Nach fünf Fehlversuchen wartet die Gegenstelle, mit jedem weiteren länger. Zusätzlich gilt eine Grenze je Link.
- Eine Einheit sieht nur ihre Einsätze. Beschriftete Meldernamen („Melder: …“) und Telefonnummern werden entfernt. Namen ohne Beschriftung im Fließtext erkennt der Filter nicht, dafür lässt sich der Text für Externe je Einsatz ändern.
- Sperren, neues Passwort oder neuer Link beenden offene Anmeldungen sofort.
- Status 0 geht nur an die EAFüSt, nicht an die Leitstelle. Die Seite weist darauf hin.

## Benachrichtigungen aufs Handy

Die externe Seite kann Benachrichtigungen des Browsers nutzen (Web-Push). Die Einheit tippt nach der Anmeldung einmal auf „Benachrichtigungen einschalten“. In der Karte „Einheiten“ steht danach „Benachrichtigung aufs Handy“ mit der Zahl der Geräte.

- Gemeldet wird im selben Takt wie auf den Tablets: bei der Zuweisung, dann jede Minute, höchstens zehnmal, bis jemand antwortet. „Erneut melden“ und „Testmeldung senden“ gehen auch an die Handys. Wird ein Einsatz abgezogen, kommt „Einsatz zurückgezogen“.
- Auf dem Sperrbildschirm steht nur das Stichwort, ohne Meldername und Telefon, keine Adresse. Antippen öffnet die Seite.
- Es sind gewöhnliche Benachrichtigungen. „Lautlos“ und „Nicht stören“ gelten, anders als bei der kritischen Meldung auf den Tablets. Ein ausgeschaltetes Handy oder eines ohne Netz bekommt nichts. Wer nach drei Minuten nicht geantwortet hat, steht wie bisher oben in der EAFüSt.
- **Android:** Chrome, Firefox, Edge, Samsung Internet und andere, direkt im Browser.
- **iPhone und iPad:** ab iOS 16.4 und nur, wenn die Seite über „Teilen“, „Zum Home-Bildschirm“ abgelegt und von dort geöffnet wird. Die Seite zeigt den Hinweis von selbst.
- Der Weg führt über den Push-Dienst des Browsers (Google, Apple, Mozilla, Microsoft). Der Inhalt ist für das einzelne Gerät verschlüsselt (RFC 8291), der Dienst kann ihn nicht lesen. Home Assistant braucht dafür Internet und sendet nur an diese Dienste.
- Das Schlüsselpaar, mit dem sich die Installation bei den Diensten ausweist (VAPID), entsteht beim ersten Start und liegt mit den Abos im Speicher der Integration (`.storage/eafuest`), also auch in der HA-Sicherung.
- Ein Abo gehört zu dem Link, über den es eingeschaltet wurde. Sperren, neues Passwort oder neuer Link entfernen es, Abmelden auf dem Gerät auch. Läuft die Anmeldung nur ab, bleibt es bestehen, solange der Link gilt.

## Berufsfeuerwehrtag

- Einheiten der Gruppe „BF-Tag“ gibt es nur im Übungsbereich. Sie lassen sich keinem echten Einsatz zuweisen.
- An einer Übung können neben den Übungseinheiten die eigenen Fahrzeuge und die Außenorte teilnehmen, externe Kräfte nicht. Ein ausgewähltes Fahrzeug bekommt den Übungsalarm wie einen Einsatz aufs Tablet, mit kritischer Meldung und Antwort. Ein ausgewählter Außenort bekommt ihn auf seine Seite und, falls ein Gerät hinterlegt ist, auch dorthin. Stichwort, Meldung und Ansage tragen den Vorsatz „ÜBUNG“.
- Alle anderen Einheiten bekommen Übungseinsätze nicht, geplante Einsätze bekommt keine. Die Sensoren zählen Übungen nicht.
- Ist die Übung unterbrochen, ruft kein Tablet und keine Seite mehr wegen einer Übung. Beim Fortsetzen werden unbeantwortete Übungsalarme neu gemeldet.
- Je Einheit ein Link für den Einheitsführer (Status, Rückmeldungen, Fotos) und bis zu zwölf Nur-Lese-Links. Benachrichtigungen aufs Handy gehen über beide. Ob ein Passwort verlangt wird, ist je Link wählbar. Ohne Passwort geht es nur hier, nie bei echten Einheiten.
- Löst Home Assistant das Ereignis `fe2_alarm` aus (echter Alarm), wird die Übung unterbrochen: Geplantes wird nicht alarmiert, automatische Durchsagen bleiben zehn Minuten aus.
- „BF-Tag beenden“ sperrt alle Links der Übungseinheiten.

## Alarmmonitor

Die Ansicht liegt unter `/eafuest-monitor/<Schlüssel>` und braucht keine Anmeldung. Sie wird nur an direkte Aufrufe von privaten Adressen ausgeliefert, nicht über einen Proxy (Tailscale Funnel und Serve, Fernzugriff). Einzige Ausnahme ist „Access Control“ (ha_rbac) auf demselben Gerät, und nur für Anfragen, die es aus dem eigenen Netz annimmt. Der Schlüssel im Link hat 192 Bit. Die Karte kommt aus `/local/karte/` (MapLibre und Vektorkacheln), ohne Internet.

Geöffnet und geschlossen wird sie über zwei frei wählbare Knöpfe oder Skripte, zum Beispiel Befehle von HASS.Agent („Popup-Fenster (WebView)“ und „Popup-Fenster schließen“). Welche das sind, legt ein Administrator im Fenster „Alarmmonitor und Durchsage“ fest. Dort steht auch die Schritt-für-Schritt-Anleitung. Bei `fe2_alarm` wird die Ansicht geschlossen und nachgefasst, bis sie nicht mehr abgefragt wird. Bis dahin zeigt sie den echten Alarm. Meldet sich die Seite nach dem Öffnen eine Minute lang nicht, wird das Fenster wieder geschlossen, damit es AMweb nicht verdeckt.

## Durchsage

Gong und Text werden zu einer WAV-Datei zusammengesetzt und mit `media_player.play_media` (`announce: true`) abgespielt. Die Datei ist drei Minuten lang und nur im eigenen Netz abrufbar. Ohne Auswahl nimmt die Integration eine lokale Sprachausgabe (Wyoming/Piper), nie von selbst eine im Internet. Der Text wird nicht im TTS-Zwischenspeicher auf der Platte abgelegt.

## Adresssuche

Gesucht wird zuerst ohne Internet in einer Adressdatei unter `www/karte/adressen*.csv`. Das ist die CSV-Ausgabe von Overpass, durch Tabulatoren getrennt, mit den Spalten `@lat, @lon, addr:street, addr:housenumber, addr:place, addr:suburb, addr:city, place, name` (Hausnummern eines Gebiets und dessen Städte und Dörfer als Punkte). Gibt es `sensor.adressen_lokal` mit dem Attribut `datei`, gilt diese Datei, sonst die neueste.

Einsätze aus Mails bekommen ihren Pin von selbst, wenn Straße, Hausnummer und Ort eindeutig passen. Nur mit dem Schalter „Fehlende Adressen im Internet suchen“ fragt die Integration zusätzlich den freien Dienst Photon (photon.komoot.io, Daten von OpenStreetMap). Übertragen wird dann nur der Adresstext. Ein von Hand gesetzter Pin bleibt, auch wenn die Adresse geändert wird.

## AAO-Hinweis

Die AAO der Leitstelle ist ein internes Dokument und liegt nicht in diesem Repository. Mit einer eigenen Datei `quelle/aao.json` erzeugt `bauen.py` zusätzlich `karten/eafuest-aao.js` (beide in `.gitignore`), einzubinden als Dashboard-Ressource. Ohne sie funktionieren alle Karten wie bisher.

Aufbau: `{titel, version, stand, listen: [[…]], eintraege: [{s, w, p, t, k, a, b, f, m, v, r, q}]}` mit Stichwort, Schlagwort, Seite, Erläuterung und Verweisen auf `listen` für Kräfte, zusätzliche Kräfte, Autobahn, Führung, Module, Verständigung, Rettungsdienst. `q` verweist auf einen vergleichbaren Eintrag.

## Bilder

- Ablage unter `/config/eafuest_bilder/<Einsatz>/`, nicht unter `www` und nicht in den Medien. Abruf nur mit HA-Anmeldung oder mit der Anmeldung der externen Einheit.
- Jedes Bild wird neu als JPEG gespeichert (höchstens 1920 Pixel). Standort und Gerätedaten aus der Kamera fallen dabei weg.
- Externe sehen und löschen nur eigene Bilder. Tablets sehen alle Bilder des Einsatzes und löschen nur eigene. Die EAFüSt kann alle löschen.
- Grenzen: 80 Bilder je Einsatz, 25 je externer Einheit und Einsatz, 12 MB je Datei.
- Wird ein Einsatz gelöscht, sind auch seine Bilder weg. Die Bilder sind Teil der HA-Sicherung.

## Entitäten und Ereignisse

`sensor.eafust_neue_einsatze`, `sensor.eafust_laufende_einsatze`, `binary_sensor.eafust_postfach`

Ereignisse für Automationen: `eafuest_neuer_einsatz`, `eafuest_zugewiesen` (mit `einheit`), `eafuest_antwort`, `eafuest_status`, `eafuest_rueckmeldung`, `eafuest_bild`. `eafuest_neuer_einsatz` und `eafuest_zugewiesen` tragen `uebung: true` bei Einsätzen des Berufsfeuerwehrtags.

Das Tablet einer Einheit wird am Funkrufnamen erkannt („Naila 23/1“ → `notify.mobile_app_…_23_1`) und lässt sich in der Karte „Einheiten“ ändern. Dort gibt es auch eine Testmeldung. Bei Außenorten wird nichts von selbst erkannt, weil mehrere Orte dieselbe Nummer tragen können; ein Gerät lässt sich dort von Hand wählen.

Außenorte können je Fahrzeug angelegt sein („Marxgrün 43/1“, „Marxgrün 65/1“). Als Ort zählt der Name ohne die Nummer: Bei einem Einsatz in Marxgrün werden beide Fahrzeuge vorgeschlagen, und die Adresssuche kennt Marxgrün als Ortsteil.

## Entwicklung

Die Oberfläche liegt in `quelle/` und wird mit `python3 quelle/bauen.py` zusammengesetzt. Tests: `pip install pytest pypdf reportlab`, dann `pytest tests` (mit Python 3.14 und installiertem Home Assistant). `quelle/sw.js` ist der Service Worker der externen Seite, er zeigt die Benachrichtigungen an.
