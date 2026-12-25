// Anleitung der EAFüSt (FF Naila) – erstellt von Claude. Quelle: quelle/hilfe.js in Butji/eafuest
(() => {
// Anleitungen, eine je Ansicht. bauen.py setzt in jede Datei nur die passende ein.
const HILFE = (() => {
const S = (t, h) => `<div class="hs"><b>${t}</b>${h}</div>`, G = (...x) => `<div class="hg">${x.join("")}</div>`, W = (h) => `<p class="hw">${h}</p>`;
const T = (t, h, auf) => `<details class="hilfe"${auf ? " open" : ""}><summary>${t}</summary><div class="hi">${h}</div></details>`;
/*LEITSTELLE>*/
const einbinden = (auf) => T("Außenorte und externe Kräfte einbinden", G(
S("1. Einheit anlegen", "<p>Reiter <b>Einheiten</b>. Die Außenorte sind schon da. Für andere Wehren oder den Bauhof <b>Einheit anlegen</b>, Gruppe „Externe Kräfte“.</p>"),
S("2. Link erstellen", "<p>Beim Namen auf <b>Link erstellen</b>. Das vorgeschlagene Passwort lassen oder ein eigenes eintippen und die Gültigkeit wählen.</p>"),
S("3. Link weitergeben", "<p><b>Link teilen</b> oder den QR-Code scannen lassen. Das Passwort getrennt durchgeben, am besten am Telefon. Es wird nur einmal angezeigt.</p>"),
S("4. Anmeldung prüfen", "<p>Die Einheit öffnet den Link im Handybrowser und gibt das Passwort ein. Im Reiter „Einheiten“ steht dann <b>letzte Anmeldung</b> mit Uhrzeit.</p>"),
S("5. Einsatz zuweisen", "<p>Wie bei den eigenen Fahrzeugen. Bei Einsätzen in einem Außenort wird der zuständige Ort oben vorgeschlagen.</p>"),
S("6. Danach sperren", "<p>Bei externen Kräften nach dem Einsatz auf <b>Sperren</b>. Links der Außenorte können bleiben, dann ist beim nächsten Unwetter alles bereit.</p>"))
+ W("<b>Außenorte und Externe bei jeder Zuweisung zusätzlich anrufen oder anfunken.</b> Ihre Seite gibt nur einen Ton, solange sie offen und das Handy entsperrt ist. Eine Meldung aufs Handy kommt nicht.")
+ "<ul><li>Sie sehen nur ihre eigenen Einsätze, ohne Meldername und Telefonnummer. Was genau ankommt, steht beim Einsatz unter <b>So sehen externe Kräfte den Text</b> und lässt sich über <b>Bearbeiten</b> ändern.</li><li>Eine Anleitung für die Einheit steht auf ihrer Seite.</li><li>Mehrere Personen können denselben Link benutzen.</li></ul>", auf);
const dispo = (wo) => T("Einsatz verteilen", G(
S("1. Neuer Einsatz", "<p>Einsatzmails erscheinen von selbst links unter <b>Neu</b>. Ohne Mail: <b>Einsatz anlegen</b> oder <b>PDF einlesen</b>. Beim Stichwort steht dann, was die AAO fordert.</p>"),
S("2. Zuweisen", "<p>Auf <b>Zuweisen</b> tippen, eine oder mehrere Einheiten wählen, speichern. Oben steht zum Abgleich, was die AAO fordert. Auf dem Fahrzeug-Tablet kommen sofort Alarmton und Ansage.</p>"),
S("3. Antwort abwarten", "<p>Beim Einsatz steht je Einheit <b>verstanden</b>, <b>keine Antwort</b> oder <b>nicht möglich</b>. Nach 3 Minuten ohne Antwort erscheint oben ein gelber Balken.</p>"),
S("4. Verfolgen", "<p>Status, Rückmeldungen und Fotos laufen beim Einsatz ein. Antippen zeigt alles.</p>"),
S("5. Abschluss", "<p>Haben alle Einheiten beendet, ist der Einsatz erledigt. Von Hand geht es mit <b>Als erledigt abschließen</b>.</p>")) + W("<b>5 und 0 kommen nur hier an, nicht bei der Leitstelle.</b> Sie stehen oben als Balken, bis jemand auf „Erledigt“ tippt."), wo === "einsaetze")
+ einbinden(wo === "einheiten")
+ T("Meldungen über Funk oder Telefon eintragen", "<ul><li>Einsatz antippen, bei der Einheit auf <b>Status</b>. Dort gibt es die Statustasten und „Antwort über Funk“.</li><li>Status ohne Einsatz: rechts die Einheit antippen, dann <b>Status ändern</b>.</li><li>Nachricht an die Einheiten: beim Einsatz Text eingeben, <b>An Einheiten senden</b>. Sie steht dort im Verlauf, löst aber keinen Alarmton aus.</li><li><b>Nur intern notieren</b> steht nur hier, nicht auf den Tablets und nicht bei Externen.</li></ul>")
+ T("Fotos", "<ul><li>Fotos stehen beim jeweiligen Einsatz. Antippen zeigt sie groß, mit <b>Herunterladen</b> und <b>Löschen</b>.</li><li>Mit <b>Bild hinzufügen</b> kann auch die EAFüSt eines ablegen.</li><li>Wird ein Einsatz gelöscht, sind auch seine Fotos weg. Vorher herunterladen, was gebraucht wird.</li></ul>")
+ T("Wenn etwas nicht klappt", "<ul><li><b>Passwort vergessen:</b> „Einheiten“, <b>Erneuern</b>, neues Passwort setzen. Der Link bleibt gleich.</li><li><b>Link nicht gültig:</b> abgelaufen oder gesperrt. „Einheiten“, <b>Link freigeben</b>.</li><li><b>„Zu viele Versuche“:</b> eine Minute warten.</li><li><b>Tablet bleibt stumm:</b> „Einheiten“, <b>Bearbeiten</b>, <b>Testmeldung senden</b>.</li><li><b>Postfach gestört:</b> Protokolle über <b>PDF einlesen</b> übernehmen. Ist es wieder da, unter <b>Mehr</b> die letzten 24 Stunden nachlesen.</li><li><b>Einheit antwortet nicht:</b> <b>Erneut melden</b>, sonst anfunken und die Antwort selbst eintragen.</li></ul>");
/*<LEITSTELLE*/
return {   /*LEITSTELLE>*/ dispo, /*<LEITSTELLE*/ };
})();
window.EAF_HILFE = HILFE;
})();
