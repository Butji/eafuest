// Gemeinsamer Teil: Einsatzliste einer Einheit mit Status und Rückmeldungen.
// Wird von bauen.py in die externe Seite und in die Karten für Home Assistant eingesetzt.
const EAF = (() => {
  const STATUS = { 1: "Frei über Funk", 2: "Frei auf Wache", 3: "Einsatz übernommen", 4: "Am Einsatzort", 5: "Sprechwunsch", 6: "Nicht einsatzbereit", 0: "Dringender Sprechwunsch" };
  const KURZ = { 1: "Frei Funk", 2: "Frei Wache", 3: "Anfahrt", 4: "Vor Ort", 5: "Sprech\u00adwunsch", 6: "Nicht bereit", 0: "Dringend" };
  const FERTIG = 9;
  const GRUENDE = ["Im anderen Einsatz gebunden", "Keine Besatzung", "Gerät oder Material fehlt"];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const zwei = (n) => String(n).padStart(2, "0");
  const uhr = (t) => { const d = new Date(t); return `${zwei(d.getHours())}:${zwei(d.getMinutes())}`; };
  const tag = (t) => { const d = new Date(t); return `${zwei(d.getDate())}.${zwei(d.getMonth() + 1)}.`; };
  const wann = (t) => (!t ? "" : new Date(t).toDateString() === new Date().toDateString() ? uhr(t) : `${tag(t)} ${uhr(t)}`);
  const id = () => Date.now().toString(36) + Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(36)).join("");
  const navi = (adresse) => "https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent(adresse);
  const lesen = (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } };
  const merken = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ohne Speicher weiter */ } };
  const marke = (s, klein) => `<b class="marke s${s === FERTIG ? "f" : s ?? "n"}${klein ? " klein" : ""}">${s === FERTIG ? "✓" : s ?? "–"}</b>`;

  /*LISTE>*/
  // Meldungen gehen erst in den Ausgang und werden bei Funkloch später nachgesendet.
  class Ausgang {
    constructor(schluessel, senden, neu) {
      this.k = schluessel; this.senden = senden; this.neu = neu; this.fehler = null;
      this.liste = lesen(this.k, []).filter((x) => Date.now() - Date.parse(x.zeit) < 86400000);
      this.takt = setInterval(() => this.los(), 8000);
    }
    ende() { clearInterval(this.takt); }
    dazu(x) { this.liste.push({ kennung: id(), zeit: new Date().toISOString(), ...x }); this.sichern(); this.los(); }
    sichern() { merken(this.k, this.liste); this.neu(); }
    async los() {
      if (this.laeuft || !this.liste.length) return;
      this.laeuft = true;
      try {
        while (this.liste.length) {
          const x = this.liste[0];
          try { await this.senden(x); } catch (e) {
            if (!e.endgueltig) break;
            this.fehler = e.message;
          }
          this.liste = this.liste.filter((y) => y !== x); this.sichern();
        }
      } finally { this.laeuft = false; }
      if (this.fehler) { const f = this.fehler; this.fehler = null; this.neu(f); }
    }
    // noch nicht Übertragenes schon anzeigen
    auf(daten) {
      if (!this.liste.length) return daten;
      const d = structuredClone(daten);
      for (const x of this.liste) {
        const e = d.einsaetze.find((y) => y.id === x.einsatz);
        if (e && x.antwort) {
          e.antwort = x.antwort;
          if (x.antwort === "nein") { e.status = null; e.verlauf.push({ t: x.zeit, art: "antwort", antwort: "nein", text: x.text, offen: true }); continue; }
        } else if (e && (x.text || x.status != null)) e.antwort = e.antwort === "nein" && x.status == null ? "nein" : "ja";
        if (x.status != null) {
          if (x.status === 5 || x.status === 0) d.einheit.sprechwunsch = { status: x.status, zeit: x.zeit };
          else { d.einheit.status = x.status; d.einheit.status_zeit = x.zeit; d.einheit.sprechwunsch = null; }
          if (e) {
            if (x.status === 3 || x.status === 4) e.status = x.status;
            else if (x.fertig) e.status = FERTIG;
            else if (x.status === 1 || x.status === 2) e.status = null;
            e.verlauf.push({ t: x.zeit, art: "status", status: x.status, fertig: x.fertig, offen: true });
          }
        }
        if (x.text && e) e.verlauf.push({ t: x.zeit, art: "rueckmeldung", text: x.text, offen: true });
      }
      return d;
    }
  }

  /*<LISTE*/
  // Tippen neben das Fenster schließt es, Tippen auf den Rand im Fenster nicht.
  const daneben = (ev, d) => { if (ev.target !== d) return false; const r = d.getBoundingClientRect(); return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom; };

  // Fenster über der Seite. Rückgabe: Wert des gedrückten Knopfs, null bei Abbruch.
  function frage(wurzel, html, klasse = "") {
    return new Promise((fertig) => {
      const d = document.createElement("dialog");
      d.className = "eaf-fenster " + klasse; d.innerHTML = html; wurzel.append(d);
      let wert = null;
      d.addEventListener("click", (ev) => {
        const b = ev.target.closest("[data-w]");
        if (b) { wert = b.dataset.w || null; d.close(); } else if (daneben(ev, d)) d.close();
      });
      d.addEventListener("close", () => { d.remove(); fertig(wert); });
      d.showModal();
    });
  }

  /*LISTE>*/
  const zeile = (v) => {
    const text = v.art === "antwort" ? (v.antwort === "nein" ? `Nicht möglich${v.text ? `: ${v.text}` : ""}` : "Verstanden") : v.art === "status" ? `Status ${v.status} · ${STATUS[v.status]}${v.fertig ? " · Einsatz beendet" : ""}` : v.text;
    return `<li class="${v.art === "hinweis" ? "hinweis" : ""}"><b>${wann(v.t)}</b><span>${v.art === "hinweis" ? "<i>EAFüSt:</i> " : ""}${esc(text)}${v.offen ? ' <em>wird übertragen</em>' : ""}</span></li>`;
  };

  class Liste {
    // o: { wurzel, schluessel, senden(x), oben }
    constructor(o) {
      // Ohne Benachrichtigung aufs Gerät (externe Seite) erinnert die offene Seite selbst.
      if (o.erinnern) this.ruf = setInterval(() => { if (this.d && this.ausgang.auf(this.d).einsaetze.some((e) => this.wartet(e))) signal(2); }, 30000);
      this.o = o; this.w = o.wurzel; this.entwurf = {}; this.auf = new Set(); this.gesehen = new Set(lesen(o.schluessel + "-gesehen", []));
      this.ausgang = new Ausgang(o.schluessel + "-ausgang", o.senden, (f) => { if (f) this.hinweis(f, true); this.zeichnen(); });
      this.w.classList.add("eaf");
      this.w.innerHTML = `<div class="oben"></div><div class="liste"></div><div class="eaf-toast" role="status" hidden></div>`;
      this.w.addEventListener("click", (ev) => this.klick(ev));
      this.w.addEventListener("input", (ev) => { const f = ev.target.closest("[data-frei]"); if (f) this.entwurf[f.dataset.frei] = f.value; });
      this.w.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const f = ev.target.querySelector("[data-frei]"); if (!f || !f.value.trim()) return;
        const e = f.dataset.frei, t = f.value.trim(); f.value = ""; delete this.entwurf[e];
        this.ausgang.dazu({ einsatz: e, text: t }); this.hinweis("Rückmeldung: " + t);
      });
    }
    ende() { this.ausgang.ende(); clearInterval(this.ruf); }
    wartet(e) { return !e.antwort && e.status == null; }
    async antworten(e, a) {
      const x = { einsatz: e.id, antwort: "ja" };
      if (a === "drei") x.status = 3;
      if (a === "nein") {
        const w = await frage(this.w, `<h2>Einsatz nicht möglich?</h2><p class="leise">${esc(e.stichwort)}<br>${esc(e.adresse)}</p><div class="stapel">${GRUENDE.map((g) => `<button data-w="${g}">${g}</button>`).join("")}<button class="rot" data-w="-">Ohne Grund ablehnen</button><button data-w="">Zurück</button></div>`);
        if (!w) return;
        x.antwort = "nein"; if (w !== "-") x.text = w;
      }
      this.gesehen.add(e.id); merken(this.o.schluessel + "-gesehen", [...this.gesehen]);
      if (a !== "nein") this.auf.add(e.id);
      this.ausgang.dazu(x); this.hinweis(a === "nein" ? "Als nicht möglich gemeldet" : a === "drei" ? "Verstanden, Status 3" : "Verstanden");
    }
    hinweis(text, rot) {
      const t = this.w.querySelector(".eaf-toast"); t.textContent = text; t.classList.toggle("rot", !!rot); t.hidden = false;
      clearTimeout(this.tt); this.tt = setTimeout(() => { t.hidden = true; }, rot ? 8000 : 3000);
    }
    daten(d) {
      const alt = this.d; this.d = d;
      const offen = d.einsaetze.filter((e) => e.status !== FERTIG), neu = offen.filter((e) => !this.gesehen.has(e.id));
      if (!alt && offen.length === 1) this.auf.add(offen[0].id);
      if (alt && neu.some((e) => !alt.einsaetze.some((x) => x.id === e.id))) signal(2);
      const ids = new Set(d.einsaetze.map((e) => e.id));
      for (const g of [...this.gesehen]) if (!ids.has(g)) this.gesehen.delete(g);
      this.zeichnen();
    }
    async status(s, einsatz) {
      let fertig = false;
      if (s === 0) {
        if (!await frage(this.w, `<h2>Dringender Sprechwunsch</h2><p>Die Meldung geht nur an die EAFüSt, <b>nicht an die Leitstelle</b>. In einer Notlage den Notruf über Funk oder 112 absetzen.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">An EAFüSt melden</button></div>`)) return;
      } else if (einsatz && (s === 1 || s === 2)) {
        const a = await frage(this.w, `<h2>Status ${s} · ${STATUS[s]}</h2><p>Ist dieser Einsatz beendet?</p><p class="leise">${esc(einsatz.stichwort)}<br>${esc(einsatz.adresse)}</p><div class="stapel"><button class="gruen" data-w="ja">Ja, Einsatz beendet</button><button data-w="nein">Nein, Einsatz bleibt offen</button><button data-w="">Abbrechen</button></div>`);
        if (!a) return; fertig = a === "ja";
      }
      this.ausgang.dazu({ einsatz: einsatz ? einsatz.id : null, status: s, fertig });
      this.hinweis(`Status ${s} · ${STATUS[s]}`);
    }
    klick(ev) {
      if (ev.target.closest("dialog")) return;
      const b = ev.target.closest("button, [data-auf]"); if (!b || !this.d) return;
      const box = b.closest("[data-e]"), e = box && this.ausgang.auf(this.d).einsaetze.find((x) => x.id === box.dataset.e);
      if (b.dataset.auf !== undefined && e) {
        if (this.auf.has(e.id)) this.auf.delete(e.id); else this.auf.add(e.id);
        this.gesehen.add(e.id); merken(this.o.schluessel + "-gesehen", [...this.gesehen]); this.zeichnen();
      } else if (b.dataset.antwort !== undefined && e) this.antworten(e, b.dataset.antwort);
      else if (b.dataset.s !== undefined) this.status(Number(b.dataset.s), e);
      else if (b.dataset.r !== undefined && e) { const t = this.d.rueckmeldungen[Number(b.dataset.r)]; this.ausgang.dazu({ einsatz: e.id, text: t }); this.hinweis("Rückmeldung: " + t); }
      else if (b.dataset.einheitstatus !== undefined) this.einheitStatus();
    }
    async einheitStatus() {
      const s = await frage(this.w, `<h2>Status melden</h2><p class="leise">3 und 4 bitte direkt beim Einsatz drücken.</p>${this.tasten([1, 2, 6, 5, 0], null, "data-w")}<div class="reihe"><button data-w="">Abbrechen</button></div>`);
      if (s !== null) this.status(Number(s), null);
    }
    tasten(welche, an, attr = "data-s") {
      return `<div class="tasten">${welche.map((s) => `<button class="taste s${s}${an === s ? " an" : ""}" ${attr}="${s}" aria-label="Status ${s} ${STATUS[s]}"><b>${s}</b><small>${KURZ[s]}</small></button>`).join("")}</div>`;
    }
    einsatz(e, rueck) {
      const auf = this.auf.has(e.id), f = e.status === FERTIG, wartet = this.wartet(e), nein = e.antwort === "nein" && !f, neu = wartet || (!nein && !this.gesehen.has(e.id) && e.status == null);
      const letzte = [...e.verlauf].reverse().find((v) => v.art !== "status");
      const antwort = wartet ? `<div class="antwort"><b>Bitte antworten</b><div class="reihe"><button class="gruen" data-antwort="ja">Verstanden</button><button class="s3" data-antwort="drei">Verstanden, Status 3</button><button class="rot" data-antwort="nein">Nicht möglich</button></div></div>` : nein ? `<div class="antwort leise">Als nicht möglich gemeldet. <button data-antwort="ja">Doch übernehmen</button></div>` : "";
      return `<button class="kopf" data-auf aria-expanded="${auf}">${nein ? '<b class="marke s6">✗</b>' : marke(e.status)}<span class="was"><strong>${neu ? '<i class="neumarke">NEU</i> ' : ""}${esc(e.stichwort)}</strong><span>${esc(e.adresse || "Keine Adresse")}</span>${!auf && letzte ? `<small>${letzte.art === "hinweis" ? "EAFüSt: " : ""}${esc(letzte.text)}</small>` : ""}</span><span class="zeit">${wann(e.zeit)}</span></button>${antwort}`
        + (!auf ? "" : `<div class="rumpf">
          ${e.text ? `<p class="text">${esc(e.text)}</p>` : ""}
          <dl>${[["Art", e.beschreibung], ["Objekt", e.objekt], ["Nummer", e.nummer], ["Weitere Kräfte", (e.weitere || []).join(", ")]].filter((x) => x[1]).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
          ${e.adresse ? `<a class="navi" href="${esc(navi(e.adresse))}" target="_blank" rel="noopener noreferrer">Navigation starten</a>` : ""}
          ${f ? '<p class="leise">Dieser Einsatz ist beendet.</p>' : wartet || nein ? "" : `<h3>Status</h3>${this.tasten([3, 4, 1, 2, 5, 6, 0], e.status)}
          <h3>Rückmeldung</h3><form class="frei"><input data-frei="${esc(e.id)}" maxlength="1000" placeholder="Eigene Rückmeldung" aria-label="Eigene Rückmeldung" autocomplete="off"><button class="blau">Senden</button></form>
          <div class="rueck">${rueck.map((r, i) => `<button data-r="${i}">${esc(r)}</button>`).join("")}</div>`}
          ${e.verlauf.length ? `<h3>Verlauf</h3><ul class="verlauf">${[...e.verlauf].sort((a, b) => Date.parse(b.t) - Date.parse(a.t)).map(zeile).join("")}</ul>` : ""}
        </div>`);
    }
    zeichnen() {
      if (!this.d) return;
      const d = this.ausgang.auf(this.d);
      d.einsaetze = [...d.einsaetze].sort((a, b) => this.wartet(b) - this.wartet(a)); // Unbeantwortetes nach oben
      const h = d.einheit, sw = h.sprechwunsch, offen = d.einsaetze.filter((e) => e.status !== FERTIG), fertig = d.einsaetze.filter((e) => e.status === FERTIG);
      const oben = `${this.o.oben ? this.o.oben(d) : ""}<div class="meins"><button class="einheit" data-einheitstatus>${marke(h.status)}<span><strong>${esc(h.name)}</strong><span>${STATUS[h.status] || ""}</span></span><span class="aendern">Status ändern</span></button>${sw ? `<p class="wunsch${sw.status === 0 ? " dringend" : ""}">${STATUS[sw.status]} gemeldet ${wann(sw.zeit)}</p>` : ""}</div>`;
      const o = this.w.querySelector(".oben"); if (this.oh !== oben) { this.oh = oben; o.innerHTML = oben; }
      const l = this.w.querySelector(".liste"), soll = [...offen, ...fertig];
      if (!soll.length) { l.innerHTML = `<p class="leer">Zurzeit ist kein Einsatz zugewiesen. Neue Einsätze erscheinen hier von selbst.</p>`; return; }
      l.querySelector(".leer")?.remove();
      // Nur geänderte Einsätze neu zeichnen, damit Eingaben und Scrollstand bleiben.
      const da = new Map([...l.children].filter((x) => x.dataset.e).map((x) => [x.dataset.e, x]));
      for (const [k, x] of da) if (!soll.some((e) => e.id === k)) x.remove();
      soll.forEach((e, i) => {
        let x = da.get(e.id);
        if (!x) { x = document.createElement("section"); x.dataset.e = e.id; }
        const html = this.einsatz(e, d.rueckmeldungen);
        if (x._html !== html) {
          const feld = x.querySelector("[data-frei]"), aktiv = feld && feld.matches(":focus"), stelle = aktiv ? feld.selectionStart : 0;
          x._html = html; x.className = "einsatz" + (e.status === FERTIG || e.antwort === "nein" ? " fertig" : "") + (this.wartet(e) ? " wartet" : ""); x.innerHTML = html;
          const neu = x.querySelector("[data-frei]");
          if (neu) { neu.value = this.entwurf[e.id] || ""; if (aktiv) { neu.focus(); neu.setSelectionRange(stelle, stelle); } }
        }
        if (l.children[i] !== x) l.insertBefore(x, l.children[i] || null);
      });
    }
  }

  /*<LISTE*/
  // Kurzer Ton; Browser erlauben ihn erst nach dem ersten Antippen der Seite.
  let ton;
  function signal(n = 1) {
    try {
      if (navigator.vibrate) navigator.vibrate(Array(n).fill([250, 120]).flat());
      ton = ton || new AudioContext(); if (ton.state === "suspended") { ton.resume().catch(() => {}); }
      for (let i = 0; i < n; i++) {
        const o = ton.createOscillator(), g = ton.createGain(), t = ton.currentTime + i * 0.35;
        o.frequency.value = 880; g.gain.setValueAtTime(0.25, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.3);
        o.connect(g).connect(ton.destination); o.start(t); o.stop(t + 0.3);
      }
    } catch (e) { /* ohne Ton weiter */ }
  }
  return { STATUS, KURZ, FERTIG, esc, uhr, wann, id, navi, lesen, merken, marke, frage, daneben, signal, /*LISTE>*/ Liste, /*<LISTE*/ };
})();
// Externe Seite der EAFüSt. Läuft ohne Home-Assistant-Anmeldung.
(() => {
  "use strict";
  const link = location.pathname.split("/").filter(Boolean)[1] || "", $ = (i) => document.getElementById(i);
  let liste = null, summe = null, stand = 0, weg = false, takt = null;

  async function ruf(aktion, daten = {}) {
    let r;
    try {
      r = await fetch(`/api/eafuest/${encodeURIComponent(link)}/${aktion}`, { method: "POST", credentials: "same-origin", cache: "no-store", headers: { "Content-Type": "application/json" }, body: JSON.stringify(daten), signal: AbortSignal.timeout(15000) });
    } catch (e) { throw Object.assign(new Error("Keine Verbindung"), { netz: true }); }
    let j = {};
    try { j = await r.json(); } catch (e) { /* Fehlerseite statt JSON */ }
    if (r.ok) return j;
    throw Object.assign(new Error(j.fehler || `Fehler ${r.status}`), { nummer: r.status, anmelden: r.status === 401 && j.anmelden, ungueltig: j.link === false, endgueltig: r.status === 400 || r.status === 409 });
  }
  function zeige(was) { for (const i of ["anmelden", "einsaetze", "lade"]) $(i).hidden = i !== was; }
  function anmeldung(text) { zeige("anmelden"); $("fehler").hidden = !text; $("fehler").textContent = text || ""; if (matchMedia("(pointer: fine)").matches) $("passwort").focus(); }
  function ungueltig(text) { zeige("lade"); $("lade").textContent = text; clearInterval(takt); takt = null; }

  function uebernehmen(d) {
    stand = Date.now(); weg = false;
    if (!d.unveraendert) {
      summe = d.summe;
      liste = liste || new EAF.Liste({
        wurzel: $("einsaetze"), schluessel: "eaf-" + link.slice(0, 8), oben, erinnern: true,
        senden: async (x) => { try { uebernehmen(await ruf("melden", x)); } catch (e) { if (e.anmelden) anmeldung("Bitte neu anmelden, deine Meldung wird danach übertragen."); if (e.ungueltig) ungueltig(e.message); throw e; } },
      });
      liste.daten(d); document.title = `${d.einheit.name} · EAFüSt`;
    } else if (liste) liste.zeichnen();
    if ($("einsaetze").hidden) zeige("einsaetze");
  }
  const oben = () => `<div class="leiste">${weg ? `<span class="weg">Keine Verbindung seit ${EAF.uhr(stand)}</span>` : "<span>EAFüSt Naila</span>"}<button id="abmelden">Abmelden</button></div>`;

  async function holen() {
    if (holen.laeuft) return; holen.laeuft = true;
    try { uebernehmen(await ruf("daten", { summe })); } catch (e) {
      if (e.anmelden) { summe = null; anmeldung(""); }
      else if (e.ungueltig) ungueltig(e.message);
      else if (liste) { weg = weg || Date.now() - stand > 15000; liste.zeichnen(); }
      else { $("lade").textContent = e.message + ". Neuer Versuch läuft …"; }
    } finally { holen.laeuft = false; }
  }
  function starten() { clearInterval(takt); takt = setInterval(() => { if ($("anmelden").hidden) holen(); }, 8000); holen(); }

  $("anmelden").addEventListener("submit", async (ev) => {
    ev.preventDefault(); const b = ev.target.querySelector("button"); b.disabled = true;
    try { await ruf("anmelden", { passwort: $("passwort").value }); $("passwort").value = ""; summe = null; zeige("lade"); starten(); if (liste) liste.ausgang.los(); }
    catch (e) { if (e.ungueltig) ungueltig(e.message); else anmeldung(e.message); }
    b.disabled = false;
  });
  $("zeigen").addEventListener("change", (ev) => { $("passwort").type = ev.target.checked ? "text" : "password"; });
  document.addEventListener("click", async (ev) => {
    if (ev.target.id !== "abmelden") return;
    try { await ruf("abmelden"); } catch (e) { if (e.netz) return; }
    location.reload();
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && $("anmelden").hidden) holen(); });
  starten();
})();
