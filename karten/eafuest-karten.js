// EAFüSt-Karten für Home Assistant (FF Naila) – erstellt von Claude
// Karten: eafuest-dispo-card (Einsätze verteilen), eafuest-einheiten-card (Einheiten, Links, Passwörter),
// eafuest-einsaetze-card (Fahrzeug-Tablet). Daten kommen aus der Integration „EAFüSt“ (GitHub Butji/eafuest).
// Quelle: Ordner „quelle“ im Repository, zusammengesetzt mit bauen.py.
(() => {
const VERSION = "0.1.0";
// Gemeinsamer Teil: Einsatzliste einer Einheit mit Status und Rückmeldungen.
// Wird von bauen.py in die externe Seite und in die Karten für Home Assistant eingesetzt.
const EAF = (() => {
  const STATUS = { 1: "Frei über Funk", 2: "Frei auf Wache", 3: "Einsatz übernommen", 4: "Am Einsatzort", 5: "Sprechwunsch", 6: "Nicht einsatzbereit", 0: "Dringender Sprechwunsch" };
  const KURZ = { 1: "Frei Funk", 2: "Frei Wache", 3: "Anfahrt", 4: "Vor Ort", 5: "Sprech\u00adwunsch", 6: "Nicht bereit", 0: "Dringend" };
  const FERTIG = 9;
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

  const zeile = (v) => {
    const text = v.art === "status" ? `Status ${v.status} · ${STATUS[v.status]}${v.fertig ? " · Einsatz beendet" : ""}` : v.text;
    return `<li class="${v.art === "hinweis" ? "hinweis" : ""}"><b>${wann(v.t)}</b><span>${v.art === "hinweis" ? "<i>EAFüSt:</i> " : ""}${esc(text)}${v.offen ? ' <em>wird übertragen</em>' : ""}</span></li>`;
  };

  class Liste {
    // o: { wurzel, schluessel, senden(x), oben }
    constructor(o) {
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
    ende() { this.ausgang.ende(); }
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
      } else if (b.dataset.s !== undefined) this.status(Number(b.dataset.s), e);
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
      const auf = this.auf.has(e.id), neu = !this.gesehen.has(e.id) && e.status == null, f = e.status === FERTIG;
      const letzte = [...e.verlauf].reverse().find((v) => v.art !== "status");
      return `<button class="kopf" data-auf aria-expanded="${auf}">${marke(e.status)}<span class="was"><strong>${neu ? '<i class="neumarke">NEU</i> ' : ""}${esc(e.stichwort)}</strong><span>${esc(e.adresse || "Keine Adresse")}</span>${!auf && letzte ? `<small>${letzte.art === "hinweis" ? "EAFüSt: " : ""}${esc(letzte.text)}</small>` : ""}</span><span class="zeit">${wann(e.zeit)}</span></button>`
        + (!auf ? "" : `<div class="rumpf">
          ${e.text ? `<p class="text">${esc(e.text)}</p>` : ""}
          <dl>${[["Art", e.beschreibung], ["Objekt", e.objekt], ["Nummer", e.nummer], ["Weitere Kräfte", (e.weitere || []).join(", ")]].filter((x) => x[1]).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
          ${e.adresse ? `<a class="navi" href="${esc(navi(e.adresse))}" target="_blank" rel="noopener noreferrer">Navigation starten</a>` : ""}
          ${f ? '<p class="leise">Dieser Einsatz ist beendet.</p>' : `<h3>Status</h3>${this.tasten([3, 4, 1, 2, 5, 6, 0], e.status)}
          <h3>Rückmeldung</h3><form class="frei"><input data-frei="${esc(e.id)}" maxlength="1000" placeholder="Eigene Rückmeldung" aria-label="Eigene Rückmeldung" autocomplete="off"><button class="blau">Senden</button></form>
          <div class="rueck">${rueck.map((r, i) => `<button data-r="${i}">${esc(r)}</button>`).join("")}</div>`}
          ${e.verlauf.length ? `<h3>Verlauf</h3><ul class="verlauf">${[...e.verlauf].sort((a, b) => Date.parse(b.t) - Date.parse(a.t)).map(zeile).join("")}</ul>` : ""}
        </div>`);
    }
    zeichnen() {
      if (!this.d) return;
      const d = this.ausgang.auf(this.d), h = d.einheit, sw = h.sprechwunsch, offen = d.einsaetze.filter((e) => e.status !== FERTIG), fertig = d.einsaetze.filter((e) => e.status === FERTIG);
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
          x._html = html; x.className = "einsatz" + (e.status === FERTIG ? " fertig" : ""); x.innerHTML = html;
          const neu = x.querySelector("[data-frei]");
          if (neu) { neu.value = this.entwurf[e.id] || ""; if (aktiv) { neu.focus(); neu.setSelectionRange(stelle, stelle); } }
        }
        if (l.children[i] !== x) l.insertBefore(x, l.children[i] || null);
      });
    }
  }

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
  return { STATUS, KURZ, FERTIG, esc, uhr, wann, id, navi, lesen, merken, marke, frage, daneben, Liste, signal };
})();

const CSS = `.eaf { --rot: #c62828; --gruen: #2e7d32; --blau: #1565c0; --gelb: #b26a00; --grau: #5f6368; --lila: #ad1457; color: var(--eaf-text); font-size: 16px; line-height: 1.4; position: relative; }
.eaf *, .eaf-fenster * { box-sizing: border-box; }
.eaf button, .eaf input, .eaf textarea, .eaf select { font: inherit; color: inherit; border: 0; }
.eaf button { cursor: pointer; background: var(--eaf-knopf); border-radius: 14px; padding: 10px 16px; min-height: 48px; }
.eaf button:active { filter: brightness(1.2); }
.eaf button:focus-visible, .eaf input:focus-visible, .eaf textarea:focus-visible, .eaf select:focus-visible, .eaf a:focus-visible { outline: 3px solid #64b5f6; outline-offset: 2px; }
.eaf input, .eaf textarea, .eaf select { background: var(--eaf-feld); border-radius: 14px; padding: 10px 14px; min-height: 48px; width: 100%; font-size: 16px; }
.eaf .rot { background: var(--rot); color: #fff; } .eaf .gruen { background: var(--gruen); color: #fff; } .eaf .blau { background: var(--blau); color: #fff; }
.eaf h2 { font-size: 20px; margin: 0 0 8px; } .eaf h3 { font-size: 14px; margin: 18px 0 8px; color: var(--eaf-leise); font-weight: 600; }
.eaf .leise { color: var(--eaf-leise); } .eaf .leer { color: var(--eaf-leise); padding: 24px 4px; }
.eaf .marke { display: inline-flex; flex: none; align-items: center; justify-content: center; width: 44px; height: 44px; border-radius: 12px; background: var(--grau); color: #fff; font-size: 22px; }
.eaf .marke.klein { width: 26px; height: 26px; border-radius: 7px; font-size: 15px; }
.eaf .s1, .eaf .s2, .eaf .sf { background: var(--gruen); color: #fff; } .eaf .s3 { background: var(--gelb); color: #fff; } .eaf .s4 { background: var(--rot); color: #fff; }
.eaf .s5 { background: var(--blau); color: #fff; } .eaf .s6 { background: var(--grau); color: #fff; } .eaf .s0 { background: var(--lila); color: #fff; }
.eaf .marke.sn { background: transparent; color: var(--eaf-leise); border: 2px dashed var(--eaf-linie); }
.eaf .meins { margin-bottom: 12px; }
.eaf .einheit { display: flex; align-items: center; gap: 12px; width: 100%; text-align: left; background: var(--eaf-karte); border-radius: 20px; padding: 12px 16px; }
.eaf .einheit > span:nth-child(2) { flex: 1; min-width: 0; } .eaf .einheit strong { display: block; font-size: 19px; overflow-wrap: anywhere; }
.eaf .aendern { color: var(--eaf-link); font-size: 14px; }
.eaf .wunsch { margin: 8px 0 0; padding: 10px 16px; border-radius: 14px; background: var(--blau); color: #fff; } .eaf .wunsch.dringend { background: var(--lila); }
.eaf .einsatz { background: var(--eaf-karte); border-radius: 20px; margin-bottom: 12px; overflow: hidden; } .eaf .einsatz.fertig { opacity: .75; }
.eaf .einsatz .kopf { display: flex; gap: 12px; align-items: flex-start; width: 100%; text-align: left; background: none; padding: 14px 16px; border-radius: 20px; }
.eaf .was { flex: 1; min-width: 0; overflow-wrap: anywhere; } .eaf .was strong { display: block; font-size: 18px; line-height: 1.25; } .eaf .was small { display: block; color: var(--eaf-leise); margin-top: 2px; }
.eaf .zeit { color: var(--eaf-leise); font-size: 14px; white-space: nowrap; } .eaf .neumarke { font-style: normal; background: var(--rot); color: #fff; border-radius: 7px; padding: 1px 7px; font-size: 13px; vertical-align: 2px; }
.eaf .rumpf { padding: 0 16px 16px; } .eaf .text { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 0 12px; font-size: 17px; }
.eaf dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 4px 14px; margin: 0 0 12px; } .eaf dt { color: var(--eaf-leise); } .eaf dd { margin: 0; overflow-wrap: anywhere; }
.eaf .navi { display: flex; align-items: center; justify-content: center; min-height: 52px; border-radius: 14px; background: var(--blau); color: #fff; text-decoration: none; font-weight: 600; }
.eaf .tasten { display: grid; grid-template-columns: repeat(auto-fit, minmax(74px, 1fr)); gap: 8px; }
.eaf .taste { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 68px; padding: 6px 4px; line-height: 1.15; } .eaf .taste b { font-size: 24px; } .eaf .taste small { font-size: 12px; }
.eaf .taste.an { box-shadow: inset 0 0 0 4px #fff; }
.eaf .frei { display: flex; gap: 8px; margin-bottom: 10px; } .eaf .frei input { flex: 1; min-width: 0; }
.eaf .rueck { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; } .eaf .rueck button { text-align: left; font-size: 15px; line-height: 1.25; padding: 8px 12px; overflow-wrap: anywhere; }
.eaf .verlauf { list-style: none; margin: 0; padding: 0; } .eaf .verlauf li { display: flex; gap: 12px; padding: 7px 0; border-top: 1px solid var(--eaf-linie); } .eaf .verlauf b { flex: none; min-width: 46px; font-variant-numeric: tabular-nums; } .eaf .verlauf span { min-width: 0; overflow-wrap: anywhere; white-space: pre-wrap; } .eaf .verlauf em { color: var(--eaf-leise); font-size: 14px; } .eaf .verlauf .hinweis span { color: var(--eaf-link); font-weight: 600; }
.eaf dialog.eaf-fenster { border: 0; border-radius: 24px; padding: 20px; width: min(560px, calc(100vw - 24px)); max-height: calc(100vh - 32px); overflow-y: auto; background: var(--eaf-karte); color: var(--eaf-text); overscroll-behavior: contain; }
.eaf dialog.eaf-fenster.gross { width: min(860px, calc(100vw - 24px)); }
.eaf dialog::backdrop { background: rgba(0, 0, 0, .6); }
.eaf .reihe { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; } .eaf .reihe > button { flex: 1 1 140px; } .eaf .stapel { display: grid; gap: 8px; margin-top: 16px; }
.eaf .eaf-toast { position: fixed; left: 50%; bottom: 20px; transform: translateX(-50%); z-index: 5; background: var(--gruen); color: #fff; border-radius: 16px; padding: 12px 18px; max-width: calc(100vw - 32px); box-shadow: 0 4px 16px rgba(0, 0, 0, .4); } .eaf .eaf-toast.rot { background: var(--rot); }
.eaf [hidden] { display: none !important; }
`;
const { STATUS, FERTIG, esc, uhr, wann, marke, frage, daneben, lesen, merken, signal } = EAF;
const ARTEN = { fahrzeug: "Fahrzeuge Naila", ort: "Außenorte", extern: "Externe Kräfte" };
const STAND = { neu: "Neu", zugewiesen: "Zugewiesen", anfahrt: "Übernommen", vor_ort: "Vor Ort", erledigt: "Erledigt" };
const THEMA = `:host { display: block; --eaf-bg: var(--primary-background-color); --eaf-karte: var(--card-background-color, #1e2126); --eaf-text: var(--primary-text-color); --eaf-leise: var(--secondary-text-color); --eaf-linie: var(--divider-color); --eaf-knopf: color-mix(in srgb, var(--primary-text-color) 11%, var(--card-background-color, #1e2126)); --eaf-feld: color-mix(in srgb, var(--primary-text-color) 7%, var(--card-background-color, #1e2126)); --eaf-link: var(--primary-color); }
[hidden] { display: none !important; }
.flaeche { background: var(--eaf-bg); overflow-y: auto; overscroll-behavior: contain; padding: 12px; box-sizing: border-box; }`;

// Eine Verbindung je Browserfenster, gemeinsam für alle Karten.
const quelle = {
  hoerer: new Set(), d: null, fehler: null, conn: null,
  dazu(k, hass) { this.hoerer.add(k); this.hass = hass; if (hass.connection !== this.conn) this.verbinden(hass.connection); else if (this.d || this.fehler) k.neu(); },
  weg(k) { this.hoerer.delete(k); if (!this.hoerer.size) setTimeout(() => { if (!this.hoerer.size) this.trennen(); }, 5000); },
  trennen() { clearTimeout(this.wieder); if (this.conn) this.conn.removeEventListener("ready", this.bereit); if (this.ab) this.ab.then((f) => f()).catch(() => {}); this.ab = null; this.conn = null; this.d = null; },
  verbinden(conn) {
    this.trennen(); this.conn = conn; this.bereit = () => this.abo(); conn.addEventListener("ready", this.bereit); this.abo();
  },
  abo() {
    clearTimeout(this.wieder); const conn = this.conn; if (!conn) return;
    this.ab = conn.subscribeMessage((m) => this.kommt(m), { type: "eafuest/abonnieren" }, { resubscribe: false });
    this.ab.then(() => { this.fehler = null; }).catch((e) => {
      this.ab = null; this.fehler = e && e.code === "unknown_command" ? "Die Integration „EAFüSt“ ist noch nicht installiert." : (e && e.message) || "Keine Verbindung zur EAFüSt";
      this.sagen(); this.wieder = setTimeout(() => this.abo(), 10000);
    });
  },
  kommt(m) {
    const d = this.d;
    if (m.art === "alles") this.d = { ...m, einsaetze: new Map(m.einsaetze.map((e) => [e.id, e])) };
    else if (m.art === "ende") { this.wieder = setTimeout(() => this.abo(), 3000); return; }
    else if (!d) return;
    else if (m.art === "einsatz") { const neu = !d.einsaetze.has(m.einsatz.id); d.einsaetze.set(m.einsatz.id, m.einsatz); if (neu && m.einsatz.stand === "neu") this.hoerer.forEach((k) => k.eingang && k.eingang(m.einsatz)); }
    else if (m.art === "weg") d.einsaetze.delete(m.id);
    else if (m.art === "einheiten") {
      const vorher = new Map(d.einheiten.map((e) => [e.id, e.sprechwunsch]));
      d.einheiten = m.einheiten;
      const w = m.einheiten.find((e) => e.sprechwunsch && e.sprechwunsch.zeit !== vorher.get(e.id)?.zeit);
      if (w) this.hoerer.forEach((k) => k.wunsch && k.wunsch(w));
    } else d[m.art] = m[m.art];
    this.sagen();
  },
  sagen() { if (this.plan) return; this.plan = requestAnimationFrame(() => { this.plan = null; this.hoerer.forEach((k) => k.neu()); }); },
  async ruf(befehl, daten = {}) {
    const h = this.hass;
    if (!h || h.connected === false) throw new Error("Keine Verbindung zu Home Assistant");
    return Promise.race([h.callWS({ type: befehl, ...daten }), new Promise((_, f) => setTimeout(() => f(new Error("Zeitüberschreitung")), 20000))]);
  },
};

class Basis extends HTMLElement {
  setConfig(c) { this._c = { hoehe: "calc(100vh - var(--header-height, 56px))", ...c }; }
  getCardSize() { return 12; }
  getGridOptions() { return { columns: "full", rows: "auto" }; }
  set hass(h) {
    this._hass = h; quelle.hass = h;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.innerHTML = `<style>${CSS}\n${THEMA}\n${this.stil()}</style><div class="flaeche eaf" lang="de"></div>`;
      this._w = this.shadowRoot.querySelector(".flaeche"); this._w.style.height = this._c.hoehe;
      this.aufbau();
    }
    if (this.isConnected && !this._an) { this._an = true; quelle.dazu(this, h); }
  }
  connectedCallback() { if (this._hass && !this._an) { this._an = true; quelle.dazu(this, this._hass); } }
  disconnectedCallback() { if (this._an) { this._an = false; quelle.weg(this); } }
  stil() { return ""; }
  neu() {
    if (!quelle.d) { this.leer(quelle.fehler || "Verbindet …"); return; }
    this.zeichnen(quelle.d);
  }
  toast(text, rot) {
    let t = this._w.querySelector(".eaf-toast"); if (!t) { t = document.createElement("div"); t.className = "eaf-toast"; t.setAttribute("role", "status"); this._w.append(t); }
    t.textContent = text; t.classList.toggle("rot", !!rot); t.hidden = false; clearTimeout(this._tt); this._tt = setTimeout(() => { t.hidden = true; }, rot ? 8000 : 3500);
  }
  async tu(befehl, daten, ok) {
    try { const r = await quelle.ruf(befehl, daten); if (ok) this.toast(ok); return r === undefined || r === null ? true : r; }
    catch (e) { this.toast(e.message || "Das hat nicht geklappt", true); return false; }
  }
}

const einheit = (d, z) => d.einheiten.find((x) => x.id === z.e) || { id: z.e, name: z.name || "Gelöschte Einheit", art: "extern", status: 2 };
const lage = (d, k) => { let offen = 0; for (const e of d.einsaetze.values()) if (e.stand !== "erledigt" && e.zuweisungen.some((z) => z.e === k && z.status !== FERTIG)) offen++; return offen; };
const kopieren = async (text) => {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {
    const t = document.createElement("textarea"); t.value = text; t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
    const ok = document.execCommand("copy"); t.remove(); return ok;
  }
};

/* ---------------------------------------------------------------- Disposition */
class Dispo extends Basis {
  stil() { return `
    .leiste { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; } .leiste h1 { font-size: 24px; margin: 0; flex: 1 1 auto; }
    .post { display: inline-flex; align-items: center; min-height: 40px; padding: 4px 12px; border-radius: 12px; color: var(--eaf-leise); font-size: 14px; } .post.aus { background: var(--gelb); color: #fff; } .post.rot { color: #fff; }
    .wunsch { display: flex; align-items: center; gap: 12px; margin: 0 0 10px; font-size: 18px; } .wunsch span { flex: 1; } .wunsch button { background: rgba(255,255,255,.22); }
    .reiter { display: none; gap: 6px; margin-bottom: 10px; } .reiter button { flex: 1; padding: 8px 4px; font-size: 15px; } .reiter button.an { background: var(--blau); color: #fff; }
    .spalten { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1.2fr) minmax(250px, .7fr); gap: 14px; align-items: start; }
    .schmal .reiter { display: flex; } .schmal .spalten { grid-template-columns: minmax(0, 1fr); } .schmal .spalte:not(.an) { display: none; }
    .spalte > header { display: flex; align-items: center; gap: 8px; min-height: 48px; margin-bottom: 6px; } .spalte > header h2 { margin: 0; flex: 1; }
    .zahl { background: var(--rot); color: #fff; border-radius: 10px; padding: 1px 9px; font-size: 17px; } .zahl.ruhig { background: var(--grau); }
    .orte { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; } .orte button { min-height: 40px; padding: 4px 12px; font-size: 14px; } .orte .an { background: var(--blau); color: #fff; }
    .ek { background: var(--eaf-karte); border-radius: 18px; margin-bottom: 10px; padding: 12px 14px; border-left: 6px solid var(--grau); } .ek.neu { border-color: var(--rot); } .ek.zugewiesen { border-color: var(--blau); } .ek.anfahrt { border-color: var(--gelb); } .ek.vor_ort { border-color: var(--rot); } .ek.erledigt { border-color: var(--gruen); opacity: .8; }
    .ek .inhalt { display: block; width: 100%; text-align: left; background: none; padding: 0; min-height: 0; border-radius: 8px; }
    .ek .z1 { display: flex; gap: 10px; justify-content: space-between; color: var(--eaf-leise); font-size: 14px; } .ek strong { display: block; font-size: 18px; line-height: 1.25; margin: 2px 0; overflow-wrap: anywhere; } .ek .t { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; color: var(--eaf-leise); overflow-wrap: anywhere; }
    .ek .rm { display: block; margin-top: 6px; overflow-wrap: anywhere; } .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; } .chip { display: inline-flex; align-items: center; gap: 6px; background: var(--eaf-knopf); border-radius: 9px; padding: 3px 10px 3px 4px; font-size: 15px; }
    .ek .zu { width: 100%; margin-top: 10px; } .pruefen { background: var(--gelb); color: #fff; border-radius: 7px; padding: 1px 7px; font-size: 13px; }
    .eh { display: flex; align-items: center; gap: 10px; width: 100%; text-align: left; background: var(--eaf-karte) !important; margin-bottom: 6px; padding: 8px 12px !important; } .eh span { flex: 1; min-width: 0; overflow-wrap: anywhere; } .eh small { color: var(--eaf-leise); } .eh .marke { width: 36px; height: 36px; font-size: 19px; }
    .wahl { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; } .wahl button { display: flex; align-items: center; gap: 8px; text-align: left; padding: 6px 10px; min-height: 54px; line-height: 1.2; } .wahl button span { min-width: 0; overflow-wrap: anywhere; } .wahl button small { display: block; opacity: .8; } .wahl .an { background: var(--blau); color: #fff; } .wahl .an small { opacity: 1; } .wahl .vor { box-shadow: inset 0 0 0 2px var(--eaf-link); }
    .felder { display: grid; gap: 10px; } .felder label { display: grid; gap: 4px; color: var(--eaf-leise); font-size: 14px; } .felder label > * { color: var(--eaf-text); } textarea { resize: vertical; }
    .zf { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-top: 1px solid var(--eaf-linie); } .zf span { flex: 1; min-width: 0; overflow-wrap: anywhere; } .zf small { display: block; color: var(--eaf-leise); }
    .vorschau { background: var(--eaf-feld); border-radius: 14px; padding: 10px 14px; white-space: pre-wrap; overflow-wrap: anywhere; } .kopfz { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; } .kopfz button { flex: none; }`; }
  aufbau() {
    this._r = "neu"; this._ort = null; this._zeig = "laufend";
    this._w.innerHTML = `<div class="inhalt-aussen"><div class="leiste"><h1>Einsätze</h1><span class="post"></span><button data-a="hand">Einsatz anlegen</button><button data-a="pdf">PDF einlesen</button><button data-a="mehr">Mehr</button></div><div class="wuensche"></div>
      <div class="reiter"></div><div class="spalten"><div class="spalte" data-sp="neu"></div><div class="spalte" data-sp="laufend"></div><div class="spalte" data-sp="einheiten"></div></div></div><input type="file" accept="application/pdf,.pdf" multiple hidden>`;
    const b = this._w.querySelector(".inhalt-aussen");
    new ResizeObserver(() => b.classList.toggle("schmal", b.clientWidth < 900)).observe(b);
    this._w.addEventListener("click", (ev) => { if (!ev.target.closest("dialog")) this.klick(ev); });
    this._w.querySelector("input[type=file]").addEventListener("change", (ev) => { this.pdf([...ev.target.files]); ev.target.value = ""; });
    this._uhr = setInterval(() => { if (this._an && quelle.d) this.neu(); }, 30000);
  }
  leer(t) { this._w.querySelector(".wuensche").innerHTML = `<p class="leer">${esc(t)}</p>`; this._w.querySelector(".spalten").hidden = true; }
  eingang() { signal(2); }
  wunsch(e) { signal(e.sprechwunsch.status === 0 ? 4 : 1); }
  setze(el, html) { if (el._h !== html) { el._h = html; el.innerHTML = html; } }
  zeichnen(d) {
    const $ = (s) => this._w.querySelector(s);
    if (!d.dispo) { this.leer("Dieses Konto darf keine Einsätze zuweisen. Freischalten: Einstellungen › Geräte & Dienste › EAFüSt › Konfigurieren."); return; }
    $(".spalten").hidden = false;
    const p = d.postfach, post = $(".post");
    post.className = "post" + (!p.aktiv ? " aus" : p.ok === false ? " rot" : "");
    post.textContent = !p.aktiv ? "Kein Postfach eingerichtet" : p.ok === false ? `Postfach gestört: ${p.fehler}` : p.geprueft ? `Postfach geprüft ${uhr(p.geprueft)}` : "Postfach wird geprüft …";
    this.setze($(".wuensche"), d.einheiten.filter((e) => e.sprechwunsch).map((e) => { const x = d.einsaetze.get(e.sprechwunsch.einsatz); return `<div class="wunsch${e.sprechwunsch.status === 0 ? " dringend" : ""}"><b class="marke s${e.sprechwunsch.status}">${e.sprechwunsch.status}</b><span><b>${esc(e.name)}</b> · ${STATUS[e.sprechwunsch.status]} · ${wann(e.sprechwunsch.zeit)}${x ? `<br>${esc(x.stichwort)}, ${esc(x.adresse)}` : ""}</span><button data-q="${esc(e.id)}">Erledigt</button></div>`; }).join(""));
    const alle = [...d.einsaetze.values()], neu = alle.filter((e) => e.stand === "neu").sort((a, b) => a.zeit.localeCompare(b.zeit));
    const lauf = alle.filter((e) => ["zugewiesen", "anfahrt", "vor_ort"].includes(e.stand)).sort((a, b) => a.zeit.localeCompare(b.zeit));
    const erl = alle.filter((e) => e.stand === "erledigt").sort((a, b) => b.erledigt.localeCompare(a.erledigt));
    if (this._r === "erledigt") this._zeig = "erledigt"; else if (this._r === "laufend") this._zeig = "laufend";
    this.setze($(".reiter"), [["neu", `Neu (${neu.length})`], ["laufend", `In Arbeit (${lauf.length})`], ["erledigt", `Erledigt (${erl.length})`], ["einheiten", "Einheiten"]].map(([k, t]) => `<button data-reiter="${k}" class="${this._r === k ? "an" : ""}">${t}</button>`).join(""));
    this._w.querySelectorAll(".spalte").forEach((s) => s.classList.toggle("an", s.dataset.sp === (this._r === "erledigt" ? "laufend" : this._r)));
    const orte = {}; neu.forEach((e) => { const o = e.ort || "Ohne Ort"; orte[o] = (orte[o] || 0) + 1; });
    if (this._ort && !orte[this._ort]) this._ort = null;
    this.setze($('[data-sp="neu"]'), `<header><h2>Neu</h2><span class="zahl${neu.length ? "" : " ruhig"}">${neu.length}</span></header>
      ${Object.keys(orte).length > 1 ? `<div class="orte"><button data-ort="" class="${this._ort ? "" : "an"}">Alle</button>${Object.entries(orte).sort((a, b) => b[1] - a[1]).map(([o, n]) => `<button data-ort="${esc(o)}" class="${this._ort === o ? "an" : ""}">${esc(o)} (${n})</button>`).join("")}</div>` : ""}
      ${neu.filter((e) => !this._ort || (e.ort || "Ohne Ort") === this._ort).map((e) => this.karte(d, e)).join("") || '<p class="leer">Keine neuen Einsätze.</p>'}`);
    const l = this._zeig === "erledigt" ? erl : lauf;
    this.setze($('[data-sp="laufend"]'), `<header><h2>${this._zeig === "erledigt" ? "Erledigt" : "In Arbeit"}</h2><span class="zahl ruhig">${l.length}</span><button data-a="umschalten">${this._zeig === "erledigt" ? "In Arbeit zeigen" : `Erledigte (${erl.length})`}</button></header>${l.map((e) => this.karte(d, e)).join("") || `<p class="leer">${this._zeig === "erledigt" ? "In den letzten 48 Stunden wurde nichts erledigt." : "Kein Einsatz in Arbeit."}</p>`}`);
    this.setze($('[data-sp="einheiten"]'), Object.entries(ARTEN).map(([a, t]) => { const x = d.einheiten.filter((e) => e.art === a); return x.length ? `<header><h2>${t}</h2></header>${x.map((e) => { const n = lage(d, e.id); return `<button class="eh" data-einheit="${esc(e.id)}">${marke(e.status)}<span>${esc(e.name)}<br><small>${n ? `${n} offene${n === 1 ? "r Einsatz" : " Einsätze"}` : "kein Einsatz"}</small></span></button>`; }).join("")}` : ""; }).join(""));
    if (this._offen) this._offen();
  }
  karte(d, e) {
    const rm = [...e.verlauf].reverse().find((v) => v.art === "rueckmeldung"), min = Math.floor((Date.now() - Date.parse(e.zeit)) / 60000);
    const text = [e.alarmtext, e.objekt].filter((t) => t && t !== e.stichwort).join(" · ");
    return `<article class="ek ${e.stand}"><button class="inhalt" data-einsatz="${esc(e.id)}"><span class="z1"><span>${wann(e.zeit)}${e.stand === "neu" && min < 600 ? ` · seit ${min} min` : ""}</span><span>${e.stand === "neu" ? esc(e.nummer) : STAND[e.stand]}</span></span>
      <strong>${e.pruefen ? '<i class="pruefen">Bitte prüfen</i> ' : ""}${esc(e.stichwort)}</strong><span>${esc(e.adresse || "Keine Adresse")}</span>${text ? `<span class="t">${esc(text)}</span>` : ""}${rm ? `<span class="rm"><b>${wann(rm.t)}</b> ${esc(einheit(d, rm).name)}: ${esc(rm.text)}</span>` : ""}
      ${e.zuweisungen.length ? `<span class="chips">${e.zuweisungen.map((z) => `<span class="chip">${marke(z.status, true)}${esc(einheit(d, z).name)}</span>`).join("")}</span>` : ""}</button>
      ${e.stand === "neu" ? `<button class="zu blau" data-zuweisen="${esc(e.id)}">Zuweisen</button>` : ""}</article>`;
  }
  async klick(ev) {
    const b = ev.target.closest("button"); if (!b || !quelle.d) return; const x = b.dataset;
    if (x.reiter) { this._r = x.reiter; this.neu(); this._w.scrollTop = 0; }
    else if (x.ort !== undefined) { this._ort = x.ort || null; this.neu(); }
    else if (x.q) this.tu("eafuest/quittieren", { einheit: x.q });
    else if (x.zuweisen) this.zuweisen(x.zuweisen);
    else if (x.einsatz) this.einsatz(x.einsatz);
    else if (x.einheit) this.einheit(x.einheit);
    else if (x.a === "umschalten") { this._zeig = this._zeig === "erledigt" ? "laufend" : "erledigt"; if (this._r === "erledigt" || this._r === "laufend") this._r = this._zeig; this.neu(); }
    else if (x.a === "hand") this.felder(null);
    else if (x.a === "pdf") this._w.querySelector("input[type=file]").click();
    else if (x.a === "mehr") this.mehr();
  }
  // Fenster mit eigenem Ablauf; html wird bei neuen Daten nachgezogen, solange niemand tippt.
  fenster(inhalt, aktion, gross) {
    const d = document.createElement("dialog"); d.className = "eaf-fenster" + (gross ? " gross" : ""); this._w.append(d);
    let letzte = null;
    const malen = (zwang) => {
      const h = inhalt(); if (h === null) { d.close(); return; }
      if (h === letzte || (!zwang && d.querySelector(":is(input,textarea,select):focus"))) return;
      const alt = {}; d.querySelectorAll("[data-feld]").forEach((f) => { alt[f.dataset.feld] = f.value; });
      const s = d.scrollTop; letzte = h; d.innerHTML = h; d.scrollTop = s;
      d.querySelectorAll("[data-feld]").forEach((f) => { if (alt[f.dataset.feld] !== undefined) f.value = alt[f.dataset.feld]; });
    };
    const vorher = this._offen; this._offen = () => malen(false);
    d.addEventListener("click", async (ev) => {
      if (ev.target.closest("dialog") !== d) return;
      if (daneben(ev, d)) { d.close(); return; }
      const b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.zu !== undefined) { d.close(); return; }
      if (await aktion(b.dataset, d, () => malen(true)) === true) d.close();
    });
    d.addEventListener("close", () => { d.remove(); this._offen = vorher; });
    malen(true); d.showModal(); return d;
  }
  zuweisen(k) {
    const e0 = quelle.d.einsaetze.get(k); if (!e0) return;
    const an = new Set(e0.zuweisungen.map((z) => z.e));
    this.fenster(() => {
      const d = quelle.d, e = d.einsaetze.get(k); if (!e) return null;
      const vor = d.einheiten.find((x) => x.art !== "fahrzeug" && e.ort && x.name.toLowerCase().includes(e.ort.toLowerCase()));
      const knopf = (x, v) => { const n = lage(d, x.id); return `<button data-e="${esc(x.id)}" class="${an.has(x.id) ? "an" : ""}${v ? " vor" : ""}" aria-pressed="${an.has(x.id)}">${marke(x.status, true)}<span>${esc(x.name)}<small>${n ? `${n} offen` : x.status === 6 ? "nicht bereit" : "frei"}</small></span></button>`; };
      return `<h2>Zuweisen</h2><p><b>${esc(e.stichwort)}</b><br>${esc(e.adresse)}</p>${vor ? `<h3>Zuständiger Ort</h3><div class="wahl">${knopf(vor, true)}</div>` : ""}
        ${Object.entries(ARTEN).map(([a, t]) => { const l = d.einheiten.filter((x) => x.art === a && x !== vor); return l.length ? `<h3>${t}</h3><div class="wahl">${l.map((x) => knopf(x)).join("")}</div>` : ""; }).join("")}
        <div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">Zuweisen${an.size ? ` (${an.size})` : ""}</button></div>`;
    }, async (x, _d, malen) => {
      if (x.e) { if (an.has(x.e)) an.delete(x.e); else an.add(x.e); malen(); return false; }
      if (!an.size && !e0.zuweisungen.length) { this.toast("Bitte mindestens eine Einheit antippen", true); return false; }
      return !!await this.tu("eafuest/zuweisen", { einsatz: k, einheiten: [...an] }, "Zuweisung gespeichert");
    }, true);
  }
  einsatz(k, fest) {
    const VT = { eingang: "Eingegangen", protokoll: "", geaendert: "Angaben geändert", zugewiesen: "zugewiesen", abgezogen: "abgezogen", erledigt: "Einsatz erledigt", geoeffnet: "Einsatz wieder geöffnet" };
    this.fenster(() => {
      const d = quelle.d, e = fest || d.einsaetze.get(k); if (!e) return null; const zu = e.stand === "erledigt";
      return `<div class="kopfz"><h2>${esc(e.stichwort)}</h2><button data-zu>Schließen</button></div><p>${esc(e.adresse || "Keine Adresse")}${e.adresse ? ` · <a style="color:var(--eaf-link)" href="${esc(EAF.navi(e.adresse))}" target="_blank" rel="noopener noreferrer">Karte</a>` : ""}</p>
        ${e.pruefen ? '<p><i class="pruefen">Bitte prüfen</i> Das Protokoll ließ sich nicht vollständig auslesen.</p>' : ""}
        ${e.alarmtext ? `<p class="text">${esc(e.alarmtext)}</p>` : ""}
        <dl>${[["Stand", STAND[e.stand]], ["Nummer", e.nummer], ["Zeit", wann(e.zeit)], ["Art", e.beschreibung], ["Objekt", e.objekt], ["Kategorie", e.kategorie], ["Zusatz", e.zusatz], ["Lagemeldungen", e.lagemeldungen]].filter((x) => x[1]).map(([a, b]) => `<dt>${a}</dt><dd>${esc(b)}</dd>`).join("")}</dl>
        <h3>Einheiten</h3>${e.zuweisungen.map((z) => { const u = einheit(d, z); return `<div class="zf">${marke(z.status)}<span>${esc(u.name)}<small>${z.status === FERTIG ? `beendet ${wann(z.ende)}` : [["zugewiesen", z.seit], ["übernommen", z.t3], ["vor Ort", z.t4]].filter((x) => x[1]).map((x) => `${x[0]} ${wann(x[1])}`).join(" · ")}</small></span>${zu || fest ? "" : `<button data-melden="${esc(z.e)}">Status</button>`}</div>`; }).join("") || '<p class="leise">Noch keine Einheit zugewiesen.</p>'}
        ${fest ? "" : `<div class="reihe"><button class="blau" data-tun="zuweisen">${e.zuweisungen.length ? "Zuweisung ändern" : "Zuweisen"}</button><button data-tun="felder">Bearbeiten</button><button data-tun="${zu ? "oeffnen" : "erledigt"}">${zu ? "Wieder öffnen" : "Als erledigt abschließen"}</button></div>
        <h3>Eintrag der EAFüSt</h3><textarea data-feld="notiz" rows="2" maxlength="1000" placeholder="Text"></textarea><div class="reihe"><button data-tun="hinweis">An Einheiten senden</button><button data-tun="notiz">Nur intern notieren</button></div>`}
        <h3>So sehen externe Kräfte den Text</h3><div class="vorschau">${esc(e.text_extern ?? e.text_automatisch) || '<span class="leise">Kein Text, nur Stichwort und Adresse.</span>'}</div>
        <h3>Verlauf</h3><ul class="verlauf">${[...e.verlauf].reverse().map((v) => { const n = v.e ? esc(einheit(d, v).name) : ""; const t = v.art === "status" ? `Status ${v.status} · ${STATUS[v.status]}${v.fertig ? " · beendet" : ""}` : v.art === "hinweis" ? `An Einheiten: ${v.text}` : v.art === "notiz" ? `Intern: ${v.text}` : v.text || VT[v.art] || v.art; return `<li><b>${wann(v.t)}</b><span>${n ? `${n}: ` : ""}${esc(t)} <em>${esc(v.von)}</em></span></li>`; }).join("")}</ul>
        ${fest ? "" : '<div class="reihe"><button data-tun="loeschen">Einsatz löschen</button></div>'}`;
    }, async (x, dlg, malen) => {
      if (x.melden) { this.melden(x.melden, k); return false; }
      if (x.tun === "zuweisen") { this.zuweisen(k); return false; }
      if (x.tun === "felder") { this.felder(quelle.d.einsaetze.get(k)); return false; }
      if (x.tun === "erledigt" || x.tun === "oeffnen") {
        const e = quelle.d.einsaetze.get(k), off = e.zuweisungen.filter((z) => z.status !== FERTIG);
        if (x.tun === "erledigt" && off.length && !await frage(this._w, `<h2>Einsatz abschließen?</h2><p>${off.map((z) => esc(einheit(quelle.d, z).name)).join(", ")} ${off.length === 1 ? "hat" : "haben"} den Einsatz noch nicht beendet.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="blau" data-w="1">Trotzdem abschließen</button></div>`)) return false;
        await this.tu("eafuest/einsatz", { aktion: x.tun, einsatz: k }, x.tun === "erledigt" ? "Einsatz abgeschlossen" : "Einsatz wieder geöffnet"); return x.tun === "erledigt";
      }
      if (x.tun === "notiz" || x.tun === "hinweis") {
        const f = dlg.querySelector('[data-feld="notiz"]'), t = f.value.trim(); if (!t) { f.focus(); return false; }
        if (await this.tu("eafuest/notiz", { einsatz: k, text: t, an_einheiten: x.tun === "hinweis" }, x.tun === "hinweis" ? "An die Einheiten gesendet" : "Notiz gespeichert")) { f.value = ""; f.blur(); malen(); } return false;
      }
      if (x.tun === "loeschen") {
        if (!await frage(this._w, `<h2>Einsatz löschen?</h2><p>Einsatz, Rückmeldungen und Verlauf werden endgültig entfernt.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Endgültig löschen</button></div>`)) return false;
        return !!await this.tu("eafuest/einsatz", { aktion: "loeschen", einsatz: k }, "Einsatz gelöscht");
      }
      return false;
    }, true);
  }
  tasten(l) { return `<div class="tasten">${l.map((s) => `<button class="taste s${s}" data-w="${s}"><b>${s}</b><small>${EAF.KURZ[s]}</small></button>`).join("")}</div>`; }
  async melden(u, k) {
    const e = k && quelle.d.einsaetze.get(k), x = quelle.d.einheiten.find((y) => y.id === u); if (!x) return;
    const s = await frage(this._w, `<h2>Status für ${esc(x.name)}</h2><p class="leise">${e ? `${esc(e.stichwort)}, ${esc(e.adresse)}` : "Ohne Bezug zu einem Einsatz"}</p>${this.tasten(e ? [3, 4, 1, 2, 5, 6] : [1, 2, 6, 5])}<div class="reihe"><button data-w="">Abbrechen</button></div>`);
    if (s === null) return; let fertig = false;
    if (e && (s === "1" || s === "2")) { const a = await frage(this._w, `<h2>Ist der Einsatz für ${esc(x.name)} beendet?</h2><div class="stapel"><button class="gruen" data-w="ja">Ja, beendet</button><button data-w="nein">Nein, bleibt offen</button></div>`); if (!a) return; fertig = a === "ja"; }
    this.tu("eafuest/melden", { einheit: u, einsatz: k || null, status: Number(s), fertig }, `${x.name}: Status ${s}`);
  }
  einheit(u) {
    this.fenster(() => {
      const d = quelle.d, x = d.einheiten.find((y) => y.id === u); if (!x) return null;
      const l = [...d.einsaetze.values()].filter((e) => e.stand !== "erledigt" && e.zuweisungen.some((z) => z.e === u && z.status !== FERTIG));
      return `<div class="kopfz"><h2>${esc(x.name)}</h2><button data-zu>Schließen</button></div><div class="zf">${marke(x.status)}<span>${STATUS[x.status]}${x.status_zeit ? `<small>seit ${wann(x.status_zeit)}</small>` : ""}</span><button data-st="1">Status ändern</button></div>
        <h3>Offene Einsätze</h3>${l.map((e) => `<div class="zf">${marke(e.zuweisungen.find((z) => z.e === u).status)}<span>${esc(e.stichwort)}<small>${esc(e.adresse)}</small></span><button data-oe="${esc(e.id)}">Öffnen</button></div>`).join("") || '<p class="leise">Kein offener Einsatz.</p>'}`;
    }, async (x) => { if (x.st) this.melden(u, null); if (x.oe) this.einsatz(x.oe); return false; });
  }
  felder(e) {
    const f = [["stichwort", "Stichwort"], ["adresse", "Adresse (Straße Nr, PLZ Ort)"], ["objekt", "Objekt"], ["beschreibung", "Art"]];
    this.fenster(() => `<h2>${e ? "Einsatz bearbeiten" : "Einsatz anlegen"}</h2><div class="felder">${f.map(([k, t]) => `<label>${t}<input data-feld="${k}" maxlength="250" value="${esc(e ? e[k] : "")}"></label>`).join("")}<label>Text<textarea data-feld="alarmtext" rows="4" maxlength="4000">${esc(e ? e.alarmtext : "")}</textarea></label>
      ${e ? `<label>Text für externe Kräfte. Beschriftete Meldernamen und Telefonnummern sind schon entfernt.<textarea data-feld="extern" rows="4" maxlength="4000">${esc(e.text_extern ?? e.text_automatisch)}</textarea></label>` : ""}</div>
      <div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`,
    async (x, dlg) => {
      const w = Object.fromEntries([...dlg.querySelectorAll("[data-feld]")].map((y) => [y.dataset.feld, y.value.trim()]));
      if (!w.stichwort) { this.toast("Bitte ein Stichwort eingeben", true); return false; }
      const ext = w.extern; delete w.extern;
      if (e && ext !== (e.text_extern ?? e.text_automatisch).trim()) w.text_extern = ext;
      return !!await this.tu("eafuest/einsatz", e ? { aktion: "aendern", einsatz: e.id, werte: w } : { aktion: "neu", werte: w }, e ? "Gespeichert" : "Einsatz angelegt");
    });
  }
  async pdf(dateien) {
    const z = {}; let letzter = "";
    for (const f of dateien) {
      try {
        if (f.size > 3000000) throw new Error(`„${f.name}“ ist zu groß`);
        const b = new Uint8Array(await f.arrayBuffer()); let s = ""; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
        const r = await quelle.ruf("eafuest/pdf", { name: f.name, daten: btoa(s) }); z[r.ergebnis] = (z[r.ergebnis] || 0) + 1;
      } catch (e) { z.fehler = (z.fehler || 0) + 1; letzter = e.message; }
    }
    this.toast(this.zahlen(z) + (letzter ? `. ${letzter}` : ""), !!z.fehler);
  }
  zahlen(z) { const t = { neu: "neu", ergaenzt: "ergänzt", bekannt: "schon vorhanden", fremd: "andere Organisation", geloescht: "früher gelöscht", unlesbar: "nicht lesbar", fehler: "abgelehnt" }; return Object.entries(t).filter(([k]) => z[k]).map(([k, n]) => `${z[k]} ${n}`).join(", ") || "Keine Einsatzprotokolle gefunden"; }
  async mehr() {
    const w = await frage(this._w, `<h2>Mehr</h2><div class="stapel"><button data-w="24">Mails der letzten 24 Stunden nachlesen</button><button data-w="archiv">Archiv aller erledigten Einsätze</button><button data-w="">Schließen</button></div>`);
    if (w === "24") { this.toast("Postfach wird gelesen …"); const r = await this.tu("eafuest/nachlesen", { stunden: 24 }); if (r) this.toast(this.zahlen(r)); }
    if (w === "archiv") {
      const r = await this.tu("eafuest/archiv"); if (!r) return;
      this.fenster(() => `<div class="kopfz"><h2>Archiv (${r.einsaetze.length})</h2><button data-zu>Schließen</button></div>${r.einsaetze.map((e, i) => `<div class="zf"><span>${esc(e.stichwort)}, ${esc(e.adresse)}<small>${wann(e.zeit)} · ${esc(e.nummer)} · ${e.zuweisungen.map((z) => esc(einheit(quelle.d, z).name)).join(", ")}</small></span><button data-i="${i}">Öffnen</button></div>`).join("") || '<p class="leer">Noch leer.</p>'}`, async (x) => { if (x.i) this.einsatz(null, r.einsaetze[Number(x.i)]); return false; }, true);
    }
  }
}

/* ------------------------------------------------------- Einheiten und Zugänge */
const WOERTER = "Ahorn Amsel Anker Biber Birke Buche Dachs Distel Eiche Erle Esche Falke Fichte Forelle Garten Giebel Hafer Hammer Hasel Igel Kanne Kiefer Kirsche Kogel Kompass Lampe Laterne Leiter Linde Lupine Nebel Otter Pappel Pfeffer Pilz Pumpe Quelle Rabe Regen Reiher Roggen Schiefer Schlauch Segel Specht Spaten Stiefel Tanne Teich Trommel Ulme Wacholder Waage Weide Weiher Wiesel Winter Wolke Ziegel Zirbel".split(" ");
const zufall = (n) => { const g = Math.floor(4294967296 / n) * n, a = new Uint32Array(1); do crypto.getRandomValues(a); while (a[0] >= g); return a[0] % n; };
const vorschlag = () => `${WOERTER[zufall(WOERTER.length)]}-${String(zufall(10000)).padStart(4, "0")}-${WOERTER[zufall(WOERTER.length)]}`;

class Einheiten extends Basis {
  stil() { return `.mitte { max-width: 900px; margin: 0 auto; } .ez { background: var(--eaf-karte); border-radius: 18px; padding: 12px 16px; margin-bottom: 8px; display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; } .ez .n { flex: 1 1 220px; min-width: 0; } .ez strong { font-size: 18px; overflow-wrap: anywhere; } .ez small { display: block; color: var(--eaf-leise); } .ez small.an { color: var(--success-color, #43a047); } .ez .kn { display: flex; flex-wrap: wrap; gap: 8px; }
    header.kz { display: flex; align-items: center; gap: 12px; margin: 20px 0 8px; } header.kz h2 { flex: 1; margin: 0; } .felder { display: grid; gap: 12px; } .felder label { display: grid; gap: 4px; color: var(--eaf-leise); font-size: 14px; } .felder label > * { color: var(--eaf-text); } .pw { display: flex; gap: 8px; } .pw input { flex: 1; min-width: 0; font-family: monospace; } .link { background: var(--eaf-feld); border-radius: 14px; padding: 12px; overflow-wrap: anywhere; font-family: monospace; user-select: all; } .qr { display: block; width: min(260px, 70vw); margin: 12px auto; border-radius: 12px; background: #fff; } textarea { resize: vertical; }`; }
  aufbau() { this._w.innerHTML = `<div class="mitte"></div>`; this._w.addEventListener("click", (ev) => { if (!ev.target.closest("dialog")) this.klick(ev); }); }
  leer(t) { this._w.firstElementChild.innerHTML = `<p class="leer">${esc(t)}</p>`; this._h = null; }
  zeichnen(d) {
    if (!d.dispo) { this.leer("Dieses Konto darf keine Einheiten verwalten. Freischalten: Einstellungen › Geräte & Dienste › EAFüSt › Konfigurieren."); return; }
    const jetzt = Date.now(), zug = (z) => (!z ? "Kein Zugang per Link" : !z.aktiv ? "Link gesperrt" : z.bis && Date.parse(z.bis) < jetzt ? `Link abgelaufen seit ${wann(z.bis)}` : `Link aktiv${z.bis ? ` bis ${wann(z.bis)}` : ""}${z.zuletzt ? ` · letzte Anmeldung ${wann(z.zuletzt)}` : " · noch nicht benutzt"}`);
    const gilt = (z) => z && z.aktiv && !(z.bis && Date.parse(z.bis) < jetzt);
    const h = `<header class="kz"><h2>Einheiten und Zugänge</h2><button class="blau" data-a="neu">Einheit anlegen</button></header><p class="leise">Mit Link und Passwort sieht eine Einheit nur ihre eigenen Einsätze und kann Status und Rückmeldungen senden. Ein HA-Konto braucht sie nicht.</p>
      ${Object.entries(ARTEN).map(([a, t]) => { const l = d.einheiten.filter((e) => e.art === a); return `<header class="kz"><h2>${t}</h2></header>${l.map((e) => `<div class="ez" data-e="${esc(e.id)}"><span class="n"><strong>${esc(e.name)}</strong><small class="${gilt(e.zugang) ? "an" : ""}">${zug(e.zugang)}</small></span><span class="kn">${gilt(e.zugang) ? '<button class="blau" data-a="teilen">Teilen</button><button data-a="zugang">Erneuern</button><button data-a="sperren">Sperren</button>' : `<button data-a="zugang">${e.zugang ? "Link freigeben" : "Link erstellen"}</button>`}<button data-a="aendern">Bearbeiten</button></span></div>`).join("") || '<p class="leise">Noch keine.</p>'}`; }).join("")}
      <header class="kz"><h2>Vordefinierte Rückmeldungen</h2><button data-a="rueck">Bearbeiten</button></header><p>${d.rueckmeldungen.map(esc).join(" · ")}</p>`;
    if (this._h !== h) { this._h = h; this._w.firstElementChild.innerHTML = h; }
  }
  async klick(ev) {
    const b = ev.target.closest("button"); if (!b || !quelle.d) return; const a = b.dataset.a, k = b.closest("[data-e]")?.dataset.e, e = quelle.d.einheiten.find((x) => x.id === k);
    if (a === "neu") this.bearbeiten(null); else if (a === "aendern") this.bearbeiten(e); else if (a === "rueck") this.rueck(); else if (a === "teilen") this.teilen(e); else if (a === "zugang") this.zugang(e);
    else if (a === "sperren" && await frage(this._w, `<h2>Link für ${esc(e.name)} sperren?</h2><p>Wer angemeldet ist, verliert den Zugriff sofort.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Sperren</button></div>`)) this.tu("eafuest/zugang", { einheit: k, aktion: "sperren" }, "Link gesperrt");
  }
  form(html, tun) {
    const d = document.createElement("dialog"); d.className = "eaf-fenster"; d.innerHTML = html; this._w.append(d);
    const w = (n) => d.querySelector(`[data-feld="${n}"]`);
    d.addEventListener("click", async (ev) => { if (daneben(ev, d)) { d.close(); return; } const b = ev.target.closest("button"); if (!b) return; if (b.dataset.zu !== undefined || await tun(b.dataset, w, d, b) === true) d.close(); });
    d.addEventListener("close", () => d.remove()); d.showModal(); return d;
  }
  bearbeiten(e) {
    this.form(`<h2>${e ? "Einheit bearbeiten" : "Einheit anlegen"}</h2><div class="felder"><label>Name<input data-feld="name" maxlength="60" value="${esc(e ? e.name : "")}" placeholder="z. B. FF Selbitz"></label><label>Gruppe<select data-feld="art">${Object.entries(ARTEN).map(([k, t]) => `<option value="${k}"${(e ? e.art : "extern") === k ? " selected" : ""}>${t}</option>`).join("")}</select></label></div>
      <div class="reihe">${e ? '<button data-weg="1">Löschen</button>' : ""}<button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`, async (x, w) => {
      if (x.weg) { if (!await frage(this._w, `<h2>${esc(e.name)} löschen?</h2><p>Auch der Link wird ungültig. Im Verlauf alter Einsätze bleibt der Name stehen.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Löschen</button></div>`)) return false; return !!await this.tu("eafuest/einheit", { aktion: "loeschen", einheit: e.id }, "Einheit gelöscht"); }
      const werte = { name: w("name").value.trim(), art: w("art").value };
      const r = await this.tu("eafuest/einheit", e ? { aktion: "aendern", einheit: e.id, ...werte } : { aktion: "anlegen", ...werte }, e ? "Gespeichert" : "Einheit angelegt");
      if (r && !e && werte.art === "extern") setTimeout(() => { const n = quelle.d.einheiten.find((y) => y.id === r.id); if (n) this.zugang(n); }, 300);
      return !!r;
    });
  }
  zugang(e) {
    const alt = e.zugang;
    this.form(`<h2>Zugang für ${esc(e.name)}</h2><div class="felder"><label>Passwort${alt ? " (leer lassen: bleibt gleich)" : ""}<span class="pw"><input data-feld="pw" maxlength="200" autocomplete="off" autocapitalize="off" spellcheck="false" value="${alt ? "" : esc(vorschlag())}"><button data-wuerfeln="1">Vorschlagen</button></span></label>
      <label>Gültig<select data-feld="tage"><option value="1">1 Tag</option><option value="3">3 Tage</option><option value="7"${e.art === "extern" ? " selected" : ""}>7 Tage</option><option value="30">30 Tage</option><option value=""${e.art === "extern" ? "" : " selected"}>Bis zum Sperren</option></select></label>
      ${alt ? '<label>Link<select data-feld="link"><option value="">Bisherigen Link behalten</option><option value="1">Neuen Link erzeugen, alter wird ungültig</option></select></label>' : ""}</div>
      <p class="leise">Das Passwort wird danach nicht mehr angezeigt.${alt ? " Bei neuem Passwort oder Link müssen sich alle neu anmelden." : ""}</p><div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">${alt ? "Speichern" : "Link erstellen"}</button></div>`, async (x, w) => {
      if (x.wuerfeln) { w("pw").value = vorschlag(); return false; }
      const pw = w("pw").value.trim(); if (!pw && !alt) { this.toast("Bitte ein Passwort eingeben", true); return false; }
      const r = await this.tu("eafuest/zugang", { einheit: e.id, aktion: "setzen", passwort: pw || null, tage: Number(w("tage").value) || null, neuer_link: !!(w("link") && w("link").value) });
      if (!r) return false; this.zeigen(e, r, pw); return true;
    });
  }
  async teilen(e) { const r = await this.tu("eafuest/zugang", { einheit: e.id, aktion: "zeigen" }); if (r) this.zeigen(e, r, ""); }
  zeigen(e, r, pw) {
    const lokal = /^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)|\.local$/.test(location.hostname), link = r.link || (lokal ? null : location.origin + r.pfad);
    if (!link) { this.form(`<h2>Öffentliche Adresse fehlt</h2><p>Der Zugang ist angelegt. Damit daraus ein Link wird, bitte unter Einstellungen › Geräte & Dienste › EAFüSt › Konfigurieren die Adresse des Tailscale Funnel eintragen.</p><div class="reihe"><button data-zu>Schließen</button></div>`, async () => false); return; }
    const text = `EAFüSt Naila, Einsätze für ${e.name}:\n${link}\nDas Passwort kommt getrennt.`;
    this.form(`<h2>Zugang für ${esc(e.name)}</h2><img class="qr" alt="QR-Code mit dem Link" src="${esc(r.qr || "")}"${r.qr ? "" : " hidden"}><div class="link">${esc(link)}</div>${pw ? `<h3>Passwort, wird nur jetzt angezeigt</h3><div class="link">${esc(pw)}</div>` : '<p class="leise">Passwort vergessen? Über „Erneuern“ ein neues setzen.</p>'}
      <div class="reihe"><button class="blau" data-t="link">${navigator.share ? "Link teilen" : "Link kopieren"}</button>${pw ? '<button data-t="pw">Passwort kopieren</button>' : ""}<button data-zu>Schließen</button></div><p class="leise">Link und Passwort am besten auf zwei Wegen weitergeben, das Passwort zum Beispiel am Telefon.</p>`, async (x) => {
      if (x.t === "link" && navigator.share) { try { await navigator.share({ title: "EAFüSt Naila", text }); return false; } catch (f) { if (f.name === "AbortError") return false; } }
      if (x.t) this.toast(await kopieren(x.t === "pw" ? pw : text) ? "Kopiert" : "Kopieren nicht möglich, bitte markieren", false);
      return false;
    });
  }
  rueck() {
    this.form(`<h2>Vordefinierte Rückmeldungen</h2><div class="felder"><label>Eine je Zeile, gilt für Tablets und externe Seite<textarea data-feld="liste" rows="16">${esc(quelle.d.rueckmeldungen.join("\n"))}</textarea></label></div><div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`,
      async (x, w) => !!await this.tu("eafuest/rueckmeldungen", { liste: w("liste").value.split("\n").map((t) => t.trim()).filter(Boolean) }, "Rückmeldungen gespeichert"));
  }
}

/* ------------------------------------------------------------- Fahrzeug-Tablet */
class Einsaetze extends Basis {
  stil() { return `.mitte { max-width: 900px; margin: 0 auto; } .wer { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; color: var(--eaf-leise); } .wer select { flex: 1; font-weight: 600; } .weg { background: var(--rot); color: #fff; border-radius: 12px; padding: 8px 14px; margin: 0 0 10px; }`; }
  aufbau() {
    this._w.innerHTML = `<div class="mitte"><label class="wer" hidden>Einheit <select></select></label><p class="weg" hidden>Keine Verbindung. Meldungen werden gespeichert und später übertragen.</p><p class="leer" hidden></p><div class="l"></div></div>`;
    this._w.querySelector("select").addEventListener("change", (ev) => { merken("eaf-einheit", ev.target.value); this._wahl = ev.target.value; this.neu(); });
    this._takt = setInterval(() => { if (this._an) this.verbindung(); }, 3000);
  }
  verbindung() { this._w.querySelector(".weg").hidden = !quelle.d || this._hass.connected !== false; }
  leer(t) { const l = this._w.querySelector(".leer"); l.hidden = false; l.textContent = t; }
  // Das Tablet kennt seine Einheit am Namen des Benutzers oder der Person, sonst wird gewählt.
  meine(d) {
    const u = this._hass.user || {}, p = Object.values(this._hass.states).find((s) => s.entity_id.startsWith("person.") && u.id && s.attributes.user_id === u.id);
    const n = ` ${(p && p.attributes.friendly_name) || ""} ${u.name || ""} `.toLowerCase(), m = n.match(/\b\d{2}\/\d\b/);
    return d.einheiten.find((e) => (m ? e.art === "fahrzeug" && e.name.includes(m[0]) : e.art === "ort" && n.includes(e.name.toLowerCase())));
  }
  zeichnen(d) {
    this._w.querySelector(".leer").hidden = true; this.verbindung();
    const fest = this._c.einheit ? d.einheiten.find((e) => e.name === this._c.einheit) : this.meine(d), wer = this._w.querySelector(".wer"), s = wer.querySelector("select");
    let u = fest;
    if (!u) {
      const moegl = d.einheiten.filter((e) => d.dispo || e.art !== "extern"); this._wahl = this._wahl || lesen("eaf-einheit", null); u = moegl.find((e) => e.id === this._wahl) || moegl[0];
      const h = Object.entries(ARTEN).map(([a, t]) => { const l = moegl.filter((e) => e.art === a); return l.length ? `<optgroup label="${t}">${l.map((e) => `<option value="${esc(e.id)}">${esc(e.name)}</option>`).join("")}</optgroup>` : ""; }).join("");
      if (this._sh !== h) { this._sh = h; s.innerHTML = h; } if (u) s.value = u.id;
    }
    wer.hidden = !!fest; if (!u) { this.leer("Noch keine Einheit angelegt."); return; }
    if (this._u !== u.id) {
      this._u = u.id; if (this._l) this._l.ende(); const alt = this._w.querySelector(".l"), w = document.createElement("div"); w.className = "l"; alt.replaceWith(w); const k = u.id;
      this._l = new EAF.Liste({ wurzel: w, schluessel: "eaf-" + k, senden: async (x) => {
        try { await quelle.ruf("eafuest/melden", { ...x, einheit: k }); } catch (e) { if (e && (e.code === "fehler" || e.code === "invalid_format")) e.endgueltig = true; throw e instanceof Error ? e : Object.assign(new Error(e.message || "Fehler"), e); }
      } });
    }
    const namen = (e) => e.zuweisungen.filter((z) => z.e !== u.id && z.status !== FERTIG).map((z) => einheit(d, z).name).sort();
    this._l.daten({
      einheit: { name: u.name, status: u.status, status_zeit: u.status_zeit, sprechwunsch: u.sprechwunsch }, rueckmeldungen: d.rueckmeldungen,
      einsaetze: [...d.einsaetze.values()].map((e) => ({ e, z: e.zuweisungen.find((z) => z.e === u.id) })).filter((x) => x.z && !(x.z.status === FERTIG && Date.now() - Date.parse(x.z.ende) > 43200000))
        .sort((a, b) => (a.z.status === FERTIG) - (b.z.status === FERTIG) || a.z.seit.localeCompare(b.z.seit) || a.e.zeit.localeCompare(b.e.zeit))
        .map(({ e, z }) => ({ id: e.id, nummer: e.nummer, stichwort: e.stichwort, beschreibung: e.beschreibung, adresse: e.adresse, objekt: e.objekt, zeit: e.zeit, status: z.status, weitere: namen(e),
          text: [e.alarmtext, e.zusatz, e.lagemeldungen].filter((t) => t && t !== e.stichwort).join("\n"),
          verlauf: e.verlauf.filter((v) => v.art === "hinweis" || (v.art === "rueckmeldung" || v.art === "status") && v.e === u.id || v.art === "rueckmeldung").map((v) => (v.e && v.e !== u.id ? { ...v, text: `${einheit(d, v).name}: ${v.text}` } : v)) })),
    });
  }
}

const zeigen = (type, name, description) => (window.customCards = window.customCards || []).push({ type, name, description });
if (!customElements.get("eafuest-dispo-card")) {
  customElements.define("eafuest-dispo-card", Dispo);
  customElements.define("eafuest-einheiten-card", Einheiten);
  customElements.define("eafuest-einsaetze-card", Einsaetze);
  zeigen("eafuest-dispo-card", "EAFüSt Disposition", "Neue Einsätze ansehen und Einheiten zuweisen");
  zeigen("eafuest-einheiten-card", "EAFüSt Einheiten und Zugänge", "Einheiten, Links, Passwörter und Rückmeldungen");
  zeigen("eafuest-einsaetze-card", "EAFüSt Einsätze (Tablet)", "Zugewiesene Einsätze mit Status und Rückmeldung");
}
console.info(`%c eafuest-karten ${VERSION} `, "background:#1565c0;color:#fff");
})();
