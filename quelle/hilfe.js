// Anleitungen, eine je Ansicht. bauen.py setzt in jede Datei nur die passende ein.
const HILFE = (() => {
  const S = (t, h) => `<div class="hs"><b>${t}</b>${h}</div>`, G = (...x) => `<div class="hg">${x.join("")}</div>`, W = (h) => `<p class="hw">${h}</p>`;
  const T = (t, h, auf) => `<details class="hilfe"${auf ? " open" : ""}><summary>${t}</summary><div class="hi">${h}</div></details>`;
  /*EINHEIT>*/
  const ABLAUF = [
    S("Antworten", "<p><b>Verstanden</b>: Einsatz angekommen, ihr fahrt später.<br><b>Verstanden, Status 3</b>: ihr fahrt sofort los.<br><b>Nicht möglich</b>: Grund antippen, die EAFüSt verteilt neu.</p>"),
    S("Hinfahren", "<p>Einsatz antippen, dann <b>Navigation starten</b>.</p>"),
    S("Status melden", "<p><b>3</b> beim Losfahren, <b>4</b> bei Ankunft. Die Tasten stehen beim Einsatz.</p>"),
    S("Rückmeldung geben", "<p>Passenden Text antippen, er geht sofort raus. Eigenen Text oben eintippen und <b>Senden</b>.</p>"),
    S("Fotos machen", "<p>Beim Einsatz auf <b>Foto aufnehmen</b> tippen. Das Bild wird automatisch hochgeladen. Bitte keine Personen und Kennzeichen fotografieren, wenn es nicht nötig ist.</p>"),
    S("Einsatz beenden", "<p><b>1</b> (frei über Funk) oder <b>2</b> (frei auf Wache) drücken, dann <b>Ja, Einsatz beendet</b>.</p>"),
  ];
  const nummern = (l, ab = 1) => l.map((x, i) => x.replace("<b>", `<b>${i + ab}. `));
  const NOTFALL = W("<b>Alles hier geht nur an die EAFüSt, nicht an die Leitstelle.</b> Das gilt auch für 5 und 0. In einer Notlage Funk oder 112 benutzen.");
  const FUNKLOCH = "<li><b>Kein Netz?</b> Einfach weiterarbeiten. Status, Texte und Fotos werden gespeichert und später mit der richtigen Uhrzeit gesendet. Bis dahin steht „wird übertragen“ dabei.</li>";
  const UEB = "<li><b>Steht ÜBUNG davor,</b> ist es kein echter Einsatz, sondern Berufsfeuerwehrtag oder Ausbildung. Bedient wird er genauso.</li>";
  /*<EINHEIT*/
  /*FAHRZEUG>*/
  const fahrzeug = T("Anleitung: So arbeitet ihr einen Einsatz ab", G(
    S("1. Tablet meldet sich", "<p>Alarmton und Ansage „Nicht zeitkritischer Einsatz“. Die Meldung wiederholt sich jede Minute, höchstens zehnmal, bis jemand antwortet. Antworten geht direkt in der Meldung oder hier.</p>"),
    ...nummern(ABLAUF, 2)) + NOTFALL + `<ul>${FUNKLOCH}${UEB}<li><b>Mehrere Einsätze?</b> Sie stehen untereinander. Status und Fotos gehören immer zu dem Einsatz, bei dem ihr sie antippt.</li><li><b>Falsch abgelehnt?</b> Beim Einsatz auf <b>Doch übernehmen</b> tippen.</li><li><b>Blauer Text „EAFüSt:“</b> im Verlauf ist ein Hinweis an euch.</li></ul>`);
  /*<FAHRZEUG*/
  /*EXTERN>*/
  const extern = T("Anleitung: So funktioniert diese Seite", W("<b>Seite offen, Bildschirm an und Ton laut lassen.</b> Ist das Handy gesperrt oder die Seite zu, meldet sie sich nicht. Neue Einsätze erscheinen von selbst, meist innerhalb von 10 Sekunden.") + G(...nummern(ABLAUF)) + NOTFALL
    + `<ul>${FUNKLOCH}${UEB}<li><b>Mehrere Leute</b> können denselben Link und dasselbe Passwort gleichzeitig benutzen. Alle sehen denselben Stand.</li><li><b>Neu anmelden</b> müsst ihr euch nach 24 Stunden ohne Nutzung, spätestens nach drei Tagen.</li><li><b>Falsch abgelehnt?</b> Beim Einsatz auf <b>Doch übernehmen</b> tippen.</li><li><b>Blauer Text „EAFüSt:“</b> im Verlauf ist ein Hinweis an euch.</li><li><b>Fotos</b> sehen nur ihr, die EAFüSt und die Fahrzeuge aus Naila.</li></ul>`);
  const TON = "<li><b>Ton:</b> Einmal auf die Seite tippen, sonst bleibt sie stumm. Neue Alarme werden vorgelesen, das lässt sich oben ausschalten.</li>";
  const bf = T("Anleitung: So funktioniert diese Seite", W("<b>Das ist eine Übung.</b> Alles hier geht nur an die Leitung des Berufsfeuerwehrtags. Passiert wirklich etwas: 112 wählen und den Betreuern Bescheid sagen.") + G(...nummern(ABLAUF)) + `<ul>${TON}${FUNKLOCH}<li><b>Seite offen und Bildschirm an lassen.</b> Neue Einsätze erscheinen von selbst, meist innerhalb von 10 Sekunden.</li><li><b>Steht oben „Übung unterbrochen“,</b> bitte auf die Betreuer warten.</li></ul>`);
  const lesen = T("Anleitung: Diese Seite zeigt nur an", `<ul>${TON}<li>Antippen klappt einen Einsatz auf, mit Text, Fotos und <b>Navigation starten</b>.</li><li>Status und Rückmeldungen gibt der Einheitsführer über seinen eigenen Link.</li><li><b>Seite offen und Bildschirm an lassen.</b> Neue Einsätze erscheinen von selbst, meist innerhalb von 10 Sekunden.</li></ul>`);
  const anmelden = T("Hilfe zur Anmeldung", "<ul><li>Link und Passwort bekommt ihr von der EAFüSt Naila, das Passwort meist am Telefon.</li><li>Groß- und Kleinschreibung und Bindestriche genau so eingeben.</li><li>Nach fünf falschen Versuchen muss man kurz warten.</li><li>Steht hier „Link nicht gültig“, wurde er gesperrt oder ist abgelaufen. Die EAFüSt kann ihn wieder freigeben.</li></ul>");
  /*<EXTERN*/
  /*LEITSTELLE>*/
  const einbinden = (auf) => T("Außenorte und externe Kräfte einbinden", G(
    S("1. Einheit anlegen", "<p>Reiter <b>Einheiten</b>. Die Fahrzeuge der Außenorte sind schon da. Für andere Wehren oder den Bauhof <b>Einheit anlegen</b>, Gruppe „Externe Kräfte“.</p>"),
    S("2. Link erstellen", "<p>Beim Namen auf <b>Link erstellen</b>. Das vorgeschlagene Passwort lassen oder ein eigenes eintippen und die Gültigkeit wählen.</p>"),
    S("3. Link weitergeben", "<p><b>Link teilen</b> oder den QR-Code scannen lassen. Das Passwort getrennt durchgeben, am besten am Telefon. Es wird nur einmal angezeigt.</p>"),
    S("4. Anmeldung prüfen", "<p>Die Einheit öffnet den Link im Handybrowser und gibt das Passwort ein. Im Reiter „Einheiten“ steht dann <b>letzte Anmeldung</b> mit Uhrzeit.</p>"),
    S("5. Einsatz zuweisen", "<p>Wie bei den eigenen Fahrzeugen. Bei Einsätzen in einem Außenort stehen dessen Fahrzeuge oben als Vorschlag.</p>"),
    S("6. Danach sperren", "<p>Bei externen Kräften nach dem Einsatz auf <b>Sperren</b>. Links der Außenorte können bleiben, dann ist beim nächsten Unwetter alles bereit.</p>"))
    + W("<b>Außenorte und Externe bei jeder Zuweisung zusätzlich anrufen oder anfunken.</b> Ihre Seite gibt nur einen Ton, solange sie offen und das Handy entsperrt ist. Eine Meldung aufs Handy kommt nicht.")
    + "<ul><li>Sie sehen nur ihre eigenen Einsätze, ohne Meldername und Telefonnummer. Was genau ankommt, steht beim Einsatz unter <b>So sehen externe Kräfte den Text</b> und lässt sich über <b>Bearbeiten</b> ändern.</li><li>Eine Anleitung für die Einheit steht auf ihrer Seite.</li><li>Mehrere Personen können denselben Link benutzen.</li></ul>", auf);
  const planen = T("Einsätze planen und später alarmieren", "<ul><li>Beim Anlegen unter <b>Wann alarmieren?</b> „Später auf Knopfdruck“ oder „Zu fester Zeit“ wählen, dazu gleich die Einheiten.</li><li>Geplante Einsätze sieht nur die EAFüSt. Sie stehen links unter <b>Geplant</b>.</li><li><b>Jetzt alarmieren</b> löst sofort aus, auch vor der geplanten Zeit.</li><li>Steht <b>Verpasst</b> dabei, war Home Assistant zur Alarmzeit aus oder die Übung unterbrochen. Dann von Hand alarmieren oder eine neue Zeit eintragen.</li></ul>");
  const adresse = T("Adresse und Karte", "<ul><li>Beim Tippen sucht die EAFüSt die Adresse und setzt den Pin. Vorschlag antippen übernimmt die genaue Schreibweise.</li><li>Auf die Karte tippen setzt den Pin von Hand, ziehen verschiebt ihn. Die Navigation fährt dann genau dorthin.</li><li>Gesucht wird ohne Internet in der Adressdatei des Landkreises im Home Assistant. Einsätze aus Mails bekommen ihren Pin so von selbst, wenn die Adresse eindeutig ist.</li><li>Adressen außerhalb des Landkreises findet sie nur, wenn unter <b>Mehr</b>, <b>Alarmmonitor und Durchsage einrichten</b> die Suche im Internet eingeschaltet ist. Sonst den Pin von Hand setzen.</li></ul>");
  const monitor = T("Alarmmonitor und Durchsage", "<ul><li><b>Auf Alarmmonitor zeigen</b> öffnet die Übersicht auf den Monitoren im Gerätehaus, noch einmal drücken schließt sie.</li><li><b>Kommt ein echter Alarm,</b> schließt sie sich von selbst, damit AMweb zu sehen ist. Zehn Minuten lang fragt sie vor dem Öffnen nach, und automatische Durchsagen bleiben aus.</li><li>Durchsagen kommen über den Alarmmonitor-PC. Automatisch oder nicht steht unter <b>Mehr</b>, <b>Alarmmonitor und Durchsage einrichten</b>. Beim Einsatz wiederholt <b>Durchsage</b> den Text.</li></ul>");
  const bftag = () => T("Berufsfeuerwehrtag vorbereiten", G(
    S("1. Einheiten anlegen", "<p><b>Einheiten und Links</b>, dann <b>Einheit anlegen</b>. Name und Besatzung sind frei.</p>"),
    S("2. Links verteilen", "<p>Je Einheit einen Link für den <b>Einheitsführer</b>, er meldet Status. Dazu beliebig viele <b>Nur-Lese-Links</b> für Fahrer und Mannschaft. QR-Code abfotografieren reicht.</p>"),
    S("3. Einsätze planen", "<p><b>Einsatz anlegen</b>, Einheiten wählen, Uhrzeit eintragen oder auf Knopfdruck lassen.</p>"),
    S("4. Ton prüfen", "<p>Auf jedem Gerät einmal auf die Seite tippen. Zur Probe einen Einsatz „Probealarm“ schicken.</p>"),
    S("5. Loslegen", "<p><b>Auf Alarmmonitor zeigen</b> drücken. Bei jedem Alarm erscheint der Einsatz dort groß, mit Gong und Durchsage.</p>"),
    S("6. Beenden", "<p><b>Mehr</b>, <b>BF-Tag beenden</b>. Alle Links sind danach gesperrt.</p>"))
    + W("<b>Übung und Einsatzbetrieb sind getrennt.</b> Eigene Fahrzeuge und Außenorte bekommen einen Übungsalarm nur, wenn ihr sie dafür auswählt. Bei ihnen steht dann <b>ÜBUNG</b> davor, in der Meldung und in der Ansage auch. Kommt ein echter Alarm über Alamos, wird die Übung unterbrochen: Nichts Geplantes wird alarmiert und kein Tablet ruft mehr wegen der Übung, bis hier jemand auf <b>Fortsetzen</b> tippt."), true)
    + planen + adresse + monitor;
  const dispo = (wo, ueb) => ueb ? bftag() : T("Einsatz verteilen", G(
    S("1. Neuer Einsatz", "<p>Einsatzmails erscheinen von selbst links unter <b>Neu</b>. Ohne Mail: <b>Einsatz anlegen</b> oder <b>PDF einlesen</b>. Beim Stichwort steht dann, was die AAO fordert.</p>"),
    S("2. Zuweisen", "<p>Auf <b>Zuweisen</b> tippen, eine oder mehrere Einheiten wählen, speichern. Oben steht zum Abgleich, was die AAO fordert. Auf dem Fahrzeug-Tablet kommen sofort Alarmton und Ansage.</p>"),
    S("3. Antwort abwarten", "<p>Beim Einsatz steht je Einheit <b>verstanden</b>, <b>keine Antwort</b> oder <b>nicht möglich</b>. Nach 3 Minuten ohne Antwort erscheint oben ein gelber Balken.</p>"),
    S("4. Verfolgen", "<p>Status, Rückmeldungen und Fotos laufen beim Einsatz ein. Antippen zeigt alles.</p>"),
    S("5. Abschluss", "<p>Haben alle Einheiten beendet, ist der Einsatz erledigt. Von Hand geht es mit <b>Als erledigt abschließen</b>.</p>")) + W("<b>5 und 0 kommen nur hier an, nicht bei der Leitstelle.</b> Sie stehen oben als Balken, bis jemand auf „Erledigt“ tippt."), wo === "einsaetze")
    + planen + adresse + monitor + einbinden(wo === "einheiten")
    + T("Meldungen über Funk oder Telefon eintragen", "<ul><li>Einsatz antippen, bei der Einheit auf <b>Status</b>. Dort gibt es die Statustasten und „Antwort über Funk“.</li><li>Status ohne Einsatz: rechts die Einheit antippen, dann <b>Status ändern</b>.</li><li>Nachricht an die Einheiten: beim Einsatz Text eingeben, <b>An Einheiten senden</b>. Sie steht dort im Verlauf, löst aber keinen Alarmton aus.</li><li><b>Nur intern notieren</b> steht nur hier, nicht auf den Tablets und nicht bei Externen.</li></ul>")
    + T("Fotos", "<ul><li>Fotos stehen beim jeweiligen Einsatz. Antippen zeigt sie groß, mit <b>Herunterladen</b> und <b>Löschen</b>.</li><li>Mit <b>Bild hinzufügen</b> kann auch die EAFüSt eines ablegen.</li><li>Wird ein Einsatz gelöscht, sind auch seine Fotos weg. Vorher herunterladen, was gebraucht wird.</li></ul>")
    + T("Wenn etwas nicht klappt", "<ul><li><b>Passwort vergessen:</b> „Einheiten“, <b>Erneuern</b>, neues Passwort setzen. Der Link bleibt gleich.</li><li><b>Link nicht gültig:</b> abgelaufen oder gesperrt. „Einheiten“, <b>Link freigeben</b>.</li><li><b>„Zu viele Versuche“:</b> eine Minute warten.</li><li><b>Tablet bleibt stumm:</b> „Einheiten“, <b>Bearbeiten</b>, <b>Testmeldung senden</b>.</li><li><b>Postfach gestört:</b> Protokolle über <b>PDF einlesen</b> übernehmen. Ist es wieder da, unter <b>Mehr</b> die letzten 24 Stunden nachlesen.</li><li><b>Einheit antwortet nicht:</b> <b>Erneut melden</b>, sonst anfunken und die Antwort selbst eintragen.</li></ul>");
  /*<LEITSTELLE*/
  return { /*FAHRZEUG>*/ fahrzeug, /*<FAHRZEUG*/ /*EXTERN>*/ extern, bf, lesen, anmelden, /*<EXTERN*/ /*LEITSTELLE>*/ dispo, /*<LEITSTELLE*/ };
})();
