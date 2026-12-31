// EAFüSt: Einheiten, Links und Einrichtung von Alarmmonitor und Durchsage (FF Naila) – erstellt von Claude
// Quelle: quelle/einheiten.js in Butji/eafuest. Baut auf eafuest-leitstelle.js auf und wartet, bis sie geladen ist.
customElements.whenDefined("eafuest-dispo-card").then(() => {
if (customElements.get("eafuest-einheiten-card") || !window.EAF_TEIL) return;
const { EAF, quelle, Basis, ARTEN, kopieren } = window.EAF_TEIL, { esc, wann, frage } = EAF;
const WOERTER = "Ahorn Amsel Anker Biber Birke Buche Dachs Distel Eiche Erle Esche Falke Fichte Forelle Garten Giebel Hafer Hammer Hasel Igel Kanne Kiefer Kirsche Kogel Kompass Lampe Laterne Leiter Linde Lupine Nebel Otter Pappel Pfeffer Pilz Pumpe Quelle Rabe Regen Reiher Roggen Schiefer Schlauch Segel Specht Spaten Stiefel Tanne Teich Trommel Ulme Wacholder Waage Weide Weiher Wiesel Winter Wolke Ziegel Zirbel".split(" ");
const zufall = (n) => { const g = Math.floor(4294967296 / n) * n, a = new Uint32Array(1); do crypto.getRandomValues(a); while (a[0] >= g); return a[0] % n; };
const vorschlag = () => `${WOERTER[zufall(WOERTER.length)]}-${String(zufall(10000)).padStart(4, "0")}-${WOERTER[zufall(WOERTER.length)]}`;
const gilt = (z) => z && z.aktiv && !(z.bis && Date.parse(z.bis) < Date.now());
const zug = (z) => (!z ? "Kein Zugang per Link" : !z.aktiv ? "Link gesperrt" : !gilt(z) ? `Link abgelaufen seit ${wann(z.bis)}` : `Link aktiv${z.bis ? ` bis ${wann(z.bis)}` : ""}${z.passwort === false ? ", ohne Passwort" : ""}${z.zuletzt ? ` · zuletzt benutzt ${wann(z.zuletzt)}` : " · noch nicht benutzt"}`);

class Einheiten extends Basis {
  stil() { return `.mitte { max-width: 900px; margin: 0 auto; } .ez { background: var(--eaf-karte); border-radius: 18px; padding: 12px 16px; margin-bottom: 8px; } :host([innen]) .ez { background: var(--eaf-feld); } :host([innen]) .flaeche { background: none; padding: 0; } .ezk, .lz { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; } .lz { border-top: 1px solid var(--eaf-linie); margin-top: 10px; padding-top: 10px; } .n { flex: 1 1 290px; min-width: 0; } .n strong { font-size: 18px; overflow-wrap: anywhere; } .lz .n strong { font-size: 16px; } .ez small { display: block; color: var(--eaf-leise); } .ez small.an { color: var(--success-color, #43a047); } .kn { display: flex; flex-wrap: wrap; gap: 8px; } .lz button { min-height: 42px; padding: 6px 14px; }
    header.kz { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin: 20px 0 8px; } header.kz h2 { flex: 1 1 200px; margin: 0; } .felder { display: grid; gap: 12px; } .felder label { display: grid; gap: 4px; color: var(--eaf-leise); font-size: 14px; } .felder label > * { color: var(--eaf-text); } .pw { display: flex; gap: 8px; } .pw input { flex: 1; min-width: 0; font-family: monospace; } .link { background: var(--eaf-feld); border-radius: 14px; padding: 12px; overflow-wrap: anywhere; font-family: monospace; user-select: all; } .qr { display: block; width: min(260px, 70vw); margin: 12px auto; border-radius: 12px; background: #fff; } textarea { resize: vertical; }`; }
  aufbau() { this._w.innerHTML = `<div class="mitte"></div>`; this.toggleAttribute("innen", this._c.hoehe === "auto"); this._w.addEventListener("click", (ev) => { if (!ev.target.closest("dialog")) this.klick(ev); }); }
  dispoHinweis(t, rot) { if (!this.bf) this.toast(t, rot); }
  leer(t) { this._w.firstElementChild.innerHTML = `<p class="leer">${esc(t)}</p>`; this._h = null; }
  zeichnen(d) {
    if (!d.dispo) { this.leer("Dieses Konto darf keine Einheiten verwalten. Freischalten: Einstellungen › Geräte & Dienste › EAFüSt › Konfigurieren."); return; }
    const ruf = (e) => (e.meldet_an ? `Meldungen an ${esc(e.meldet_an)}` : e.art === "fahrzeug" ? "Kein Tablet für Meldungen" : "");
    // Handys, die auf der Seite der Einheit Benachrichtigungen eingeschaltet haben
    const handy = (e) => (e.push ? `Benachrichtigung aufs Handy: ${e.push === 1 ? "1 Gerät" : `${e.push} Geräte`}` : gilt(e.zugang) && !e.meldet_an ? `Keine Benachrichtigung aufs Handy eingeschaltet${this.bf ? "" : ", bei Zuweisung anrufen"}` : "");
    const lese = (e) => (e.lese || []).map((l) => `<div class="lz" data-l="${esc(l.id)}"><span class="n"><strong>${esc(l.name)}</strong> <span class="leise">nur ansehen</span><small class="${gilt(l) ? "an" : ""}">${zug(l)}</small></span><span class="kn">${gilt(l) ? '<button data-a="teilen">Teilen</button>' : ""}<button data-a="zugang">${gilt(l) ? "Erneuern" : "Link freigeben"}</button><button data-a="lweg">Löschen</button></span></div>`).join("");
    const zeile = (e) => `<div class="ez" data-e="${esc(e.id)}"><div class="ezk"><span class="n"><strong>${esc(e.name)}</strong>${e.info ? `<small>${esc(e.info)}</small>` : ""}<small class="${gilt(e.zugang) ? "an" : ""}">${this.bf ? "Einheitsführer: " : ""}${zug(e.zugang)}</small>${ruf(e) ? `<small>${ruf(e)}</small>` : ""}${handy(e) ? `<small class="${e.push ? "an" : ""}">${handy(e)}</small>` : ""}</span><span class="kn">${gilt(e.zugang) ? '<button class="blau" data-a="teilen">Teilen</button><button data-a="zugang">Erneuern</button><button data-a="sperren">Sperren</button>' : `<button class="${this.bf ? "blau" : ""}" data-a="zugang">${e.zugang ? "Link freigeben" : this.bf ? "Link für Einheitsführer" : "Link erstellen"}</button>`}<button data-a="aendern">Bearbeiten</button>${e.lese && (this.bf || e.zugang) ? '<button data-a="lneu">+ Nur-Lese-Link</button>' : ""}</span></div>${lese(e)}</div>`;
    const kopf = this.bf ? `<header class="kz"><h2>Einheiten</h2><button class="blau" data-a="neu">Einheit anlegen</button></header><p class="leise">Der <b>Einheitsführer</b> meldet über seinen Link Status, Rückmeldungen und Fotos. <b>Nur-Lese-Links</b> zeigen dasselbe ohne Knöpfe, zum Beispiel für Fahrer und Mannschaft. Davon gehen mehrere je Einheit.</p>${this.einheiten(d).map(zeile).join("") || '<p class="leer">Noch keine Einheit. Zum Beispiel „Florian BF 40/1“ mit der Besatzung als Zusatz.</p>'}`
      : `<header class="kz"><h2>Einheiten und Zugänge</h2><button data-a="hilfe">Anleitung</button><button class="blau" data-a="neu">Einheit anlegen</button></header><p class="leise">Mit Link und Passwort sieht eine Einheit nur ihre eigenen Einsätze und kann Status und Rückmeldungen senden. Ein HA-Konto braucht sie nicht.</p>
      ${Object.entries(ARTEN).filter(([a]) => a !== "bf").map(([a, t]) => { const l = d.einheiten.filter((e) => e.art === a); return `<header class="kz"><h2>${t}</h2></header>${l.map(zeile).join("") || '<p class="leise">Noch keine.</p>'}`; }).join("")}`;
    const h = `${kopf}<header class="kz"><h2>Vordefinierte Rückmeldungen</h2><button data-a="rueck">Bearbeiten</button></header><p>${this.bf ? "Gelten auch im Einsatzbetrieb: " : ""}${d.rueckmeldungen.map(esc).join(" · ")}</p>`;
    if (this._h !== h) { this._h = h; this._w.firstElementChild.innerHTML = h; }
  }
  async klick(ev) {
    const b = ev.target.closest("button"); if (!b || !quelle.d) return; const a = b.dataset.a, k = b.closest("[data-e]")?.dataset.e, e = quelle.d.einheiten.find((x) => x.id === k), lk = b.closest("[data-l]")?.dataset.l, l = lk && e.lese.find((x) => x.id === lk);
    if (a === "hilfe") this.anleitung("einheiten"); else if (a === "neu") this.bearbeiten(null); else if (a === "aendern") this.bearbeiten(e); else if (a === "rueck") this.rueck(); else if (a === "teilen") this.teilen(e, l); else if (a === "zugang") this.zugang(e, l);
    else if (a === "lneu") this.zugang(e, "neu");
    else if (a === "lweg" && await frage(this._w, `<h2>Link „${esc(l.name)}“ löschen?</h2><p>Er wird sofort ungültig.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Löschen</button></div>`)) this.tu("eafuest/zugang", { einheit: k, aktion: "loeschen", lese: lk }, "Link gelöscht");
    else if (a === "sperren" && await frage(this._w, `<h2>Link für ${esc(e.name)} sperren?</h2><p>Wer angemeldet ist, verliert den Zugriff sofort.${(e.lese || []).length ? " Die Nur-Lese-Links bleiben gültig." : ""}</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Sperren</button></div>`)) this.tu("eafuest/zugang", { einheit: k, aktion: "sperren" }, "Link gesperrt");
  }
  bearbeiten(e) {
    const bf = this.bf, neuteil = !!quelle.d.einstellungen;
    this.form(`<h2>${e ? "Einheit bearbeiten" : "Einheit anlegen"}</h2><div class="felder"><label>Name<input data-feld="name" maxlength="60" value="${esc(e ? e.name : "")}" placeholder="${bf ? "z. B. Florian BF 40/1" : "z. B. FF Selbitz"}"></label>${neuteil ? `<label>Zusatz, zum Beispiel Fahrzeug und Besatzung<input data-feld="info" maxlength="120" value="${esc(e ? e.info : "")}" placeholder="${bf ? "HLF 20, 1/8" : ""}"></label>` : ""}${bf ? "" : `<label>Gruppe<select data-feld="art">${Object.entries(ARTEN).filter(([k]) => k !== "bf").map(([k, t]) => `<option value="${k}"${(e ? e.art : "extern") === k ? " selected" : ""}>${t}</option>`).join("")}</select></label>`}${e && !bf ? `<label>Kritische Meldung bei neuem Einsatz<select data-feld="geraet"><option value="auto">Automatisch${e.geraet == null && e.meldet_an ? `: ${esc(e.meldet_an)}` : ""}</option><option value=""${e.geraet === "" ? " selected" : ""}>Keine Meldung</option>${(quelle.d.geraete || []).map((g) => `<option${e.geraet === g ? " selected" : ""}>${esc(g)}</option>`).join("")}</select></label>` : ""}</div>
      ${e && (e.meldet_an || e.push) ? '<div class="reihe"><button data-test="1">Testmeldung senden</button></div>' : ""}<div class="reihe">${e ? '<button data-weg="1">Löschen</button>' : ""}<button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`, async (x, w) => {
      if (x.weg) { if (!await frage(this._w, `<h2>${esc(e.name)} löschen?</h2><p>Auch der Link wird ungültig. Im Verlauf alter Einsätze bleibt der Name stehen.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Löschen</button></div>`)) return false; return !!await this.tu("eafuest/einheit", { aktion: "loeschen", einheit: e.id }, "Einheit gelöscht"); }
      if (x.test) { const r = await this.tu("eafuest/testmeldung", { einheit: e.id }); if (r) this.toast(`Testmeldung an ${r.geraet} gesendet`); return false; }
      const werte = { name: w("name").value.trim(), art: bf ? "bf" : w("art").value, ...(neuteil ? { info: w("info").value.trim() } : {}) };
      const r = await this.tu("eafuest/einheit", e ? { aktion: "aendern", einheit: e.id, ...(bf ? {} : { geraet: w("geraet").value }), ...werte } : { aktion: "anlegen", ...werte }, e ? "Gespeichert" : "Einheit angelegt");
      if (r && !e && (bf || werte.art === "extern")) setTimeout(() => { const n = quelle.d.einheiten.find((y) => y.id === r.id); if (n) this.zugang(n); }, 300);
      return !!r;
    });
  }
  // l: Nur-Lese-Link, „neu“ für einen weiteren, sonst der Link der Einheit selbst
  zugang(e, l) {
    const lneu = l === "neu", alt = lneu ? null : l || e.zugang, bf = this.bf, ohne = alt ? alt.passwort === false : bf, tage = bf ? "3" : e.art === "extern" ? "7" : "";
    const d = this.form(`<h2>${l ? `Nur-Lese-Link für ${esc(e.name)}` : bf ? `Link für den Einheitsführer ${esc(e.name)}` : `Zugang für ${esc(e.name)}`}</h2><div class="felder">${l ? `<label>Bezeichnung<input data-feld="name" maxlength="60" value="${esc(lneu ? "" : l.name)}" placeholder="z. B. Fahrer, Mannschaft, Tablet im Fahrzeug"></label>` : ""}
      ${bf ? `<label>Anmeldung<select data-feld="ohne"><option value="1"${ohne ? " selected" : ""}>Nur mit dem Link oder QR-Code</option><option value=""${ohne ? "" : " selected"}>Zusätzlich mit Passwort</option></select></label>` : ""}
      <label data-pw>Passwort${alt && !ohne ? " (leer lassen: bleibt gleich)" : ""}<span class="pw"><input data-feld="pw" maxlength="200" autocomplete="off" autocapitalize="off" spellcheck="false" value="${alt && !ohne ? "" : esc(vorschlag())}"><button data-wuerfeln="1">Vorschlagen</button></span></label>
      <label>Gültig<select data-feld="tage">${[["1", "1 Tag"], ["3", "3 Tage"], ["7", "7 Tage"], ["30", "30 Tage"], ["", "Bis zum Sperren"]].map(([k, t]) => `<option value="${k}"${k === tage ? " selected" : ""}>${t}</option>`).join("")}</select></label>
      ${alt ? '<label>Link<select data-feld="link"><option value="">Bisherigen Link behalten</option><option value="1">Neuen Link erzeugen, alter wird ungültig</option></select></label>' : ""}</div>
      <p class="leise">${bf ? "Wer den Link hat, ist angemeldet, wenn kein Passwort verlangt wird. „BF-Tag beenden“ sperrt alle Links. " : ""}<span data-pw>Das Passwort wird danach nicht mehr angezeigt.${alt ? " Bei neuem Passwort oder Link müssen sich alle neu anmelden." : ""}</span></p><div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">${alt ? "Speichern" : "Link erstellen"}</button></div>`, async (x, w) => {
      if (x.wuerfeln) { w("pw").value = vorschlag(); return false; }
      if (!x.ok) return false;
      const frei = !!(w("ohne") && w("ohne").value), pw = frei ? "" : w("pw").value.trim(); if (!frei && !pw && !(alt && !ohne)) { this.toast("Bitte ein Passwort eingeben", true); return false; }
      const r = await this.tu("eafuest/zugang", { einheit: e.id, aktion: "setzen", passwort: pw || null, tage: Number(w("tage").value) || null, neuer_link: !!(w("link") && w("link").value), ...(l ? { lese: lneu ? "neu" : l.id, name: w("name").value.trim() || null } : {}), ...(frei ? { ohne_passwort: true } : {}) });
      if (!r) return false; this.zeigen(e, r, pw, l ? w("name").value.trim() || "Mitlesen" : ""); return true;
    });
    const o = d.querySelector('[data-feld="ohne"]'), male = () => d.querySelectorAll("[data-pw]").forEach((x) => { x.hidden = !!(o && o.value); }); if (o) o.addEventListener("change", male); male();
  }
  async teilen(e, l) { const r = await this.tu("eafuest/zugang", { einheit: e.id, aktion: "zeigen", ...(l ? { lese: l.id } : {}) }); if (r) this.zeigen(e, r, "", l ? l.name : ""); }
  zeigen(e, r, pw, lese) {
    const lokal = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)|\.local$/.test(location.hostname), link = r.link || (lokal ? null : location.origin + r.pfad), mit = r.passwort !== false;
    if (!link) { this.form(`<h2>Öffentliche Adresse fehlt</h2><p>Der Zugang ist angelegt. Damit daraus ein Link wird, bitte unter Einstellungen › Geräte & Dienste › EAFüSt › Konfigurieren die Adresse des Tailscale Funnel eintragen.</p><div class="reihe"><button data-zu>Schließen</button></div>`, async () => false); return; }
    const wer = lese ? `${e.name}, ${lese} (nur ansehen)` : e.name, text = `EAFüSt Naila, ${this.bf ? "Berufsfeuerwehrtag" : "Einsätze"} für ${wer}:\n${link}\n${mit ? "Das Passwort kommt getrennt. " : ""}Seite im Browser öffnen und offen lassen, eine Anleitung steht darauf.`;
    this.form(`<h2>${lese ? "Nur-Lese-Link" : this.bf ? "Link für den Einheitsführer" : "Zugang"}: ${esc(e.name)}${lese ? `, ${esc(lese)}` : ""}</h2><img class="qr" alt="QR-Code mit dem Link" src="${esc(r.qr || "")}"${r.qr ? "" : " hidden"}><div class="link">${esc(link)}</div>${!mit ? '<p class="leise">Ohne Passwort. Bitte nur an die Teilnehmer weitergeben.</p>' : pw ? `<h3>Passwort, wird nur jetzt angezeigt</h3><div class="link">${esc(pw)}</div>` : '<p class="leise">Passwort vergessen? Über „Erneuern“ ein neues setzen.</p>'}
      <div class="reihe"><button class="blau" data-t="link">${navigator.share ? "Link teilen" : "Link kopieren"}</button>${pw ? '<button data-t="pw">Passwort kopieren</button>' : ""}<button data-zu>Schließen</button></div>${mit ? '<p class="leise">Link und Passwort am besten auf zwei Wegen weitergeben, das Passwort zum Beispiel am Telefon.</p>' : ""}`, async (x) => {
      if (x.t === "link" && navigator.share) { try { await navigator.share({ title: "EAFüSt Naila", text }); return false; } catch (f) { if (f.name === "AbortError") return false; } }
      if (x.t) this.toast(await kopieren(x.t === "pw" ? pw : text) ? "Kopiert" : "Kopieren nicht möglich, bitte markieren", false);
      return false;
    });
  }
  rueck() {
    this.form(`<h2>Vordefinierte Rückmeldungen</h2><div class="felder"><label>Eine je Zeile, gilt für Tablets und alle Links<textarea data-feld="liste" rows="16">${esc(quelle.d.rueckmeldungen.join("\n"))}</textarea></label></div><div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`,
      async (x, w) => !!await this.tu("eafuest/rueckmeldungen", { liste: w("liste").value.split("\n").map((t) => t.trim()).filter(Boolean) }, "Rückmeldungen gespeichert"));
  }
}

/* Einrichtung von Alarmmonitor und Durchsage, aufgerufen aus der Disposition */
const einrichten = async (wirt) => {
  const r = await wirt.tu("eafuest/monitor", { aktion: "link" }); if (!r) return;
  const e = quelle.d.einstellungen, S = wirt._hass.states, admin = !!(wirt._hass.user && wirt._hass.user.is_admin), aus = admin ? "" : " disabled";
  const name = (k) => `${(S[k] && S[k].attributes.friendly_name) || k}`, alle = (d) => Object.keys(S).filter((k) => d.some((x) => k.startsWith(x + "."))).sort((a, b) => (/eaf|monitor/i.test(b) - /eaf|monitor/i.test(a)) || name(a).localeCompare(name(b)));
  const wahl = (feld, l, leer) => `<select data-feld="${feld}"${aus}><option value="">${leer}</option>${l.map((k) => `<option value="${esc(k)}"${e[feld] === k ? " selected" : ""}>${esc(name(k))}</option>`).join("")}</select>`;
  const mp = alle(["media_player"]), listen = { bildschirme: new Set(e.bildschirme), ziele: new Set(e.ziele) }, schalter = { gong: e.gong, auto_bf: e.auto_bf, auto_echt: e.auto_echt, adressen_internet: e.adressen_internet };
  const knoepfe = (feld) => `<div class="wahl">${mp.map((k) => `<button data-mp="${esc(k)}" data-in="${feld}" class="${listen[feld].has(k) ? "an" : ""}" aria-pressed="${listen[feld].has(k)}"${aus}><span>${esc(name(k))}<small>${esc(k)}</small></span></button>`).join("")}</div>`;
  const knopfreihe = (l) => l.map(([k, t]) => `<button data-sch="${k}" class="${schalter[k] ? "an" : ""}" aria-pressed="${schalter[k]}"><span>${t}<small>${schalter[k] ? "an" : "aus"}</small></span></button>`).join("");
  const schalt = () => knopfreihe([["gong", "Gong vorweg"], ["auto_bf", "BF-Tag: automatisch bei jedem Alarm"], ["auto_echt", "Echte Einsätze: automatisch beim Zuweisen"]]);
  const dlg = wirt.form(`<style>.schritte { margin: 0; padding-left: 22px; } .schritte li { margin-bottom: 8px; } .lk { background: var(--eaf-feld); border-radius: 12px; padding: 10px 12px; overflow-wrap: anywhere; font-family: monospace; user-select: all; margin: 6px 0; } .mpl { max-height: 250px; overflow: auto; } .wahl + .felder { margin-top: 14px; }</style>
    <div class="kopfz"><h2>Alarmmonitor und Durchsage</h2><button data-zu>Schließen</button></div>${admin ? "" : '<p class="pruefen">Geräte wählt nur ein Administrator. Texte und Schalter kannst du ändern.</p>'}
    <details class="hilfe"${e.monitor_auf ? "" : " open"}><summary>Einmalig am Alarmmonitor-PC einrichten</summary><div class="hi"><ol class="schritte">
      <li>HASS.Agent am PC öffnen, Seite <b>Funktionen</b>, Bereich <b>Eigene Befehle</b>, <b>Hinzufügen</b>.</li>
      <li>Name <b>EAFüSt Monitor</b>, Typ <b>Popup-Fenster (WebView)</b>, als Adresse:<div class="lk">${esc(r.link)}</div><button data-kop="link">Adresse kopieren</button></li>
      <li>Fenstergröße <b>1920 × 1080</b>, Haken bei <b>Popup über dem Tray</b>, <b>Schließt sich nach</b> 43200 Sekunden. Das sind 12 Stunden, nur zur Sicherheit.</li>
      <li>Zweiten Befehl hinzufügen: Name <b>EAFüSt Monitor zu</b>, Typ <b>Popup-Fenster schließen</b>, Popup-Fenster: <b>EAFüSt Monitor</b>.</li>
      <li>In HASS.Agent <b>Speichern</b>. Beide Befehle erscheinen nach kurzer Zeit als Knöpfe in Home Assistant.</li>
      <li>Hier darunter die beiden Knöpfe auswählen und speichern.</li></ol>
      <p class="leise">Kommt ein echter Alarm über Alamos, wird die Ansicht von selbst geschlossen. Zum Mitschauen an einem anderen PC im Gerätehaus: ${esc(r.vorschau)}</p></div></details>
    <h3>Alarmmonitor</h3><div class="felder"><label>Knopf zum Öffnen${wahl("monitor_auf", alle(["button", "script"]), "Noch nicht gewählt")}</label><label>Knopf zum Schließen${wahl("monitor_zu", alle(["button", "script"]), "Noch nicht gewählt")}</label></div>
    <h3>Diese Monitore bei Alarm einschalten</h3><div class="mpl">${knoepfe("bildschirme")}</div>
    <h3>Durchsage auf diesen Lautsprechern</h3><div class="mpl">${knoepfe("ziele")}</div>
    <h3>Durchsage</h3><p class="leise" data-fehlt>${esc(e.fehlt || "")}</p><div class="wahl" data-schalt>${schalt()}</div>
    <div class="felder"><label>Stimme${wahl("stimme", alle(["tts"]), "Automatisch: lokale Sprachausgabe")}</label><label>Beginn der Durchsage beim BF-Tag<input data-feld="vorspann_bf" maxlength="200" value="${esc(e.vorspann_bf)}"></label><label>Beginn der Durchsage bei echten Einsätzen<input data-feld="vorspann_echt" maxlength="200" value="${esc(e.vorspann_echt)}"></label></div>
    <h3>Adressen und Karte</h3><p class="leise">${e.adressen ? `Adressen sucht die EAFüSt ohne Internet in der Adressdatei im Home Assistant (${e.adressen.toLocaleString("de-DE")} Hausnummern).` : "Im Home Assistant liegt keine Adressdatei (www/karte/adressen*.csv). Ohne sie und ohne den Schalter setzt ihr den Pin von Hand."} Mit dem Schalter wird zusätzlich beim Kartendienst Photon (OpenStreetMap) im Internet gesucht, wenn eine Adresse dort fehlt. Übertragen wird dann nur der Adresstext.</p><div class="wahl" data-schalt2>${knopfreihe([["adressen_internet", "Fehlende Adressen im Internet suchen"]])}</div>
    <div class="reihe"><button data-probe="1">Speichern und Probe abspielen</button><button class="blau" data-ok="1">Speichern</button></div>`, async (x, w, d, b) => {
    if (x.kop) { wirt.toast(await kopieren(r.link) ? "Adresse kopiert" : "Kopieren nicht möglich, bitte markieren"); return false; }
    if (x.mp) { const s = listen[x.in]; if (s.has(x.mp)) s.delete(x.mp); else s.add(x.mp); b.classList.toggle("an", s.has(x.mp)); b.setAttribute("aria-pressed", s.has(x.mp)); return false; }
    if (x.sch) { schalter[x.sch] = !schalter[x.sch]; dlg.querySelector("[data-schalt]").innerHTML = schalt(); dlg.querySelector("[data-schalt2]").innerHTML = knopfreihe([["adressen_internet", "Fehlende Adressen im Internet suchen"]]); return false; }
    if (!x.ok && !x.probe) return false;
    const werte = { ...schalter, vorspann_bf: w("vorspann_bf").value.trim(), vorspann_echt: w("vorspann_echt").value.trim(), ...(admin ? { monitor_auf: w("monitor_auf").value || null, monitor_zu: w("monitor_zu").value || null, stimme: w("stimme").value || null, bildschirme: [...listen.bildschirme], ziele: [...listen.ziele] } : {}) };
    if (!await wirt.tu("eafuest/einstellungen", { werte }, "Gespeichert")) return false;
    if (x.probe) { wirt.toast("Probe wird abgespielt"); wirt.tu("eafuest/durchsage", { text: "Dies ist eine Probedurchsage der EAFüSt." }); setTimeout(() => { const f = dlg.querySelector("[data-fehlt]"); if (f) f.textContent = quelle.d.einstellungen.fehlt || ""; }, 600); return false; }
    return true;
  }, true);
};

window.EAF_EINRICHTEN = einrichten;
customElements.define("eafuest-einheiten-card", Einheiten);
(window.customCards = window.customCards || []).push({ type: "eafuest-einheiten-card", name: "EAFüSt Einheiten und Zugänge", description: "Einheiten, Links, Passwörter und Rückmeldungen" });
});
