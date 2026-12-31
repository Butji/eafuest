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
  // Einen von Hand gesetzten Pin genau anfahren, sonst zählt die Adresse.
  const navi = (adresse, geo) => "https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent(geo && (geo.art === "pin" || !adresse) ? `${geo.lat},${geo.lon}` : adresse);
  const lesen = (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } };
  const merken = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ohne Speicher weiter */ } };
  const marke = (s, klein) => `<b class="marke s${s === FERTIG ? "f" : s ?? "n"}${klein ? " klein" : ""}">${s === FERTIG ? "✓" : s ?? "–"}</b>`;

  // --- Bilder: Kamera des Geräts öffnen, verkleinern, anzeigen ---
  function waehlen(wo, kamera) {
    return new Promise((fertig) => {
      const i = document.createElement("input"); i.type = "file"; i.accept = "image/*"; i.hidden = true;
      if (kamera) i.setAttribute("capture", "environment"); else i.multiple = true;
      i.addEventListener("change", () => { fertig([...i.files]); i.remove(); }); i.addEventListener("cancel", () => { fertig([]); i.remove(); });
      wo.append(i); i.click();
    });
  }
  // Neu gezeichnet als JPEG: kleiner für schlechtes Netz und ohne Standort in den Bilddaten.
  async function verkleinern(datei) {
    const u = URL.createObjectURL(datei);
    try {
      const b = new Image(); b.src = u; await b.decode();
      const f = Math.min(1, 1920 / Math.max(b.naturalWidth, b.naturalHeight)), c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(b.naturalWidth * f)); c.height = Math.max(1, Math.round(b.naturalHeight * f)); c.getContext("2d").drawImage(b, 0, 0, c.width, c.height);
      const blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.82)); if (!blob) throw new Error(); return blob;
    } catch (e) { throw new Error(`„${datei.name || "Bild"}“ ließ sich nicht lesen`); } finally { URL.revokeObjectURL(u); }
  }
  const bildListe = (l, einsatz, wer) => (l.length ? `<div class="bilder">${l.map((b) => `<button class="bild" data-bild="${esc(einsatz)}/${esc(b.id)}" aria-label="Bild von ${wann(b.t)} groß anzeigen"><img alt="" ${b.lokal ? `src="${esc(b.lokal)}"` : ""}><span>${wann(b.t)}${wer ? ` · ${esc(wer(b))}` : ""}${b.lokal ? "<em>wird übertragen</em>" : ""}</span></button>`).join("")}</div>` : "");
  // Vorschaubilder nachladen; url(pfad, groesse) liefert die Adresse.
  function bilderFuellen(wo, url) {
    wo.querySelectorAll("[data-bild] img:not([src])").forEach((i) => { i.src = "data:,"; url(i.closest("[data-bild]").dataset.bild, "klein").then((u) => { i.src = u; }, () => { i.alt = "nicht geladen"; }); });
  }
  async function bildGross(wo, b, einsatz, url, loeschen) {
    const pfad = `${einsatz}/${b.id}`; let u = b.lokal;
    const p = u ? null : url(pfad, "gross").then((x) => { u = x; const i = wo.querySelector("dialog.gucken img"); if (i) i.src = x; }, () => {});
    const w = await frage(wo, `<img alt="Bild vom ${wann(b.t)}" ${u ? `src="${esc(u)}"` : ""}><div class="reihe">${loeschen ? '<button data-w="weg">Löschen</button>' : ""}${b.lokal ? "" : '<button data-w="laden">Herunterladen</button>'}<button class="blau" data-w="">Schließen</button></div>`, "gross gucken");
    if (w === "laden") {
      await p; if (!u) return; const a = document.createElement("a"), t = new Date(b.t);
      a.href = u; a.download = `Einsatz_${t.getFullYear()}${zwei(t.getMonth() + 1)}${zwei(t.getDate())}_${zwei(t.getHours())}${zwei(t.getMinutes())}${zwei(t.getSeconds())}.jpg`; wo.append(a); a.click(); a.remove();
    }
    if (w === "weg" && await frage(wo, '<h2>Bild löschen?</h2><p>Es wird endgültig entfernt.</p><div class="reihe"><button data-w="">Abbrechen</button><button class="rot" data-w="1">Endgültig löschen</button></div>')) loeschen(b);
  }

  /*LISTE>*/
  // Bilder warten in der Datenbank des Browsers, bis sie übertragen sind.
  class BildAusgang {
    constructor(schluessel, senden, neu) {
      this.k = schluessel; this.senden = senden; this.neu = neu; this.liste = [];
      this.db = new Promise((ok) => { try { const r = indexedDB.open("eafuest", 1); r.onupgradeneeded = () => r.result.createObjectStore("bilder", { keyPath: "kennung" }); r.onsuccess = () => ok(r.result); r.onerror = () => ok(null); } catch (e) { ok(null); } });
      this.tun("readonly", (s) => s.getAll()).then((l) => { const alt = (l || []).filter((x) => x.k === this.k && Date.now() - Date.parse(x.zeit) < 86400000); if (alt.length) { this.liste = [...alt.map((x) => this.mit(x)), ...this.liste]; this.neu(); this.los(); } });
      this.takt = setInterval(() => this.los(), 9000);
    }
    ende() { clearInterval(this.takt); }
    mit(x) { return { ...x, lokal: URL.createObjectURL(x.blob) }; }
    async tun(art, f) { const db = await this.db; if (!db) return null; return new Promise((ok) => { try { const r = f(db.transaction("bilder", art).objectStore("bilder")); r.onsuccess = () => ok(r.result); r.onerror = () => ok(null); } catch (e) { ok(null); } }); }
    async dazu(einsatz, blob) {
      const x = { kennung: id(), k: this.k, einsatz, zeit: new Date().toISOString(), blob };
      this.liste.push(this.mit(x)); this.neu(); await this.tun("readwrite", (s) => s.put(x)); this.los();
    }
    weg(x) { this.liste = this.liste.filter((y) => y !== x); URL.revokeObjectURL(x.lokal); this.tun("readwrite", (s) => s.delete(x.kennung)); }
    async los() {
      if (this.laeuft || !this.liste.length) return;
      this.laeuft = true; let fehler = null;
      try {
        while (this.liste.length) {
          const x = this.liste[0];
          try { await this.senden(x); } catch (e) { if (!e.endgueltig) break; fehler = e.message; }
          this.weg(x); this.neu();
        }
      } finally { this.laeuft = false; }
      if (fehler) this.neu(fehler);
    }
    zu(einsatz) { return this.liste.filter((x) => x.einsatz === einsatz).map((x) => ({ id: x.kennung, t: x.zeit, lokal: x.lokal })); }
  }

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
    const text = v.art === "bild" ? "Bild aufgenommen" : v.art === "bild_weg" ? "Bild gelöscht" : v.art === "antwort" ? (v.antwort === "nein" ? `Nicht möglich${v.text ? `: ${v.text}` : ""}` : "Verstanden") : v.art === "status" ? `Status ${v.status} · ${STATUS[v.status]}${v.fertig ? " · Einsatz beendet" : ""}` : v.text;
    return `<li class="${v.art === "hinweis" ? "hinweis" : ""}"><b>${wann(v.t)}</b><span>${v.art === "hinweis" ? "<i>EAFüSt:</i> " : ""}${esc(text)}${v.offen ? ' <em>wird übertragen</em>' : ""}</span></li>`;
  };

  class Liste {
    // o: { wurzel, schluessel, senden(x), oben }
    constructor(o) {
      // Ohne Benachrichtigung aufs Gerät (externe Seite) erinnert die offene Seite selbst.
      if (o.erinnern) this.ruf = setInterval(() => { if (this.d && this.ausgang.auf(this.d).einsaetze.some((e) => this.wartet(e) && !(e.uebung && this.d.pause))) signal(2); }, 30000);
      this.o = o; this.w = o.wurzel; this.entwurf = {}; this.auf = new Set(); this.gesehen = new Set(lesen(o.schluessel + "-gesehen", []));
      this.ausgang = new Ausgang(o.schluessel + "-ausgang", o.senden, (f) => { if (f) this.hinweis(f, true); this.zeichnen(); });
      if (o.bildSenden) this.bilder = new BildAusgang(o.schluessel, o.bildSenden, (f) => { if (f) this.hinweis(f, true); this.zeichnen(); });
      this.w.classList.add("eaf");
      this.w.innerHTML = `<div class="oben"></div>${o.hilfe || ""}<div class="liste"></div><div class="eaf-toast" role="status" hidden></div>`;
      this.w.addEventListener("click", (ev) => this.klick(ev));
      this.w.addEventListener("input", (ev) => { const f = ev.target.closest("[data-frei]"); if (f) this.entwurf[f.dataset.frei] = f.value; });
      this.w.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const f = ev.target.querySelector("[data-frei]"); if (!f || !f.value.trim()) return;
        const e = f.dataset.frei, t = f.value.trim(); f.value = ""; delete this.entwurf[e];
        this.ausgang.dazu({ einsatz: e, text: t }); this.hinweis("Rückmeldung: " + t);
      });
    }
    ende() { this.ausgang.ende(); if (this.bilder) this.bilder.ende(); clearInterval(this.ruf); }
    async foto(e, kamera) {
      const l = await waehlen(this.w, kamera); let n = 0;
      for (const d of l.slice(0, 10)) try { await this.bilder.dazu(e.id, await verkleinern(d)); n++; } catch (f) { this.hinweis(f.message, true); }
      if (n) this.hinweis(n === 1 ? "Bild wird übertragen" : `${n} Bilder werden übertragen`);
    }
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
      const dazu = alt ? neu.filter((e) => !alt.einsaetze.some((x) => x.id === e.id)) : [];
      if (dazu.length) { signal(this.o.ansagen ? 4 : 2); if (this.o.ansagen) this.o.ansagen(dazu); }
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
      if (this.d.lesen && b.dataset.auf === undefined && b.dataset.bild === undefined) return;
      const box = b.closest("[data-e]"), e = box && this.ausgang.auf(this.d).einsaetze.find((x) => x.id === box.dataset.e);
      if (b.dataset.auf !== undefined && e) {
        if (this.auf.has(e.id)) this.auf.delete(e.id); else this.auf.add(e.id);
        this.gesehen.add(e.id); merken(this.o.schluessel + "-gesehen", [...this.gesehen]); this.zeichnen();
      } else if (b.dataset.antwort !== undefined && e) this.antworten(e, b.dataset.antwort);
      else if (b.dataset.s !== undefined) this.status(Number(b.dataset.s), e);
      else if (b.dataset.r !== undefined && e) { const t = this.d.rueckmeldungen[Number(b.dataset.r)]; this.ausgang.dazu({ einsatz: e.id, text: t }); this.hinweis("Rückmeldung: " + t); }
      else if (b.dataset.foto !== undefined && e) this.foto(e, b.dataset.foto === "kamera");
      else if (b.dataset.bild !== undefined && e) { const x = [...(e.bilder || []), ...this.bilder.zu(e.id)].find((y) => y.id === b.dataset.bild.split("/")[1]); if (x) bildGross(this.w, x, e.id, this.o.bildUrl, x.lokal || this.d.lesen || (x.e !== undefined && x.e !== this.o.einheit) ? null : (y) => this.o.bildWeg(e.id, y.id).then(() => this.hinweis("Bild gelöscht"), (f) => this.hinweis(f.message, true))); }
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
      const lesen = this.d.lesen, auf = this.auf.has(e.id), f = e.status === FERTIG, wartet = this.wartet(e), nein = e.antwort === "nein" && !f, neu = wartet || (!nein && !this.gesehen.has(e.id) && e.status == null);
      const letzte = [...e.verlauf].reverse().find((v) => v.art === "hinweis" || v.art === "rueckmeldung");
      const halt = e.uebung && this.d.pause && !f;
      const antwort = halt ? '<div class="antwort"><b>Übung unterbrochen.</b> Echte Einsätze gehen vor, bitte auf die Leitung warten.</div>' : lesen ? (wartet ? '<div class="antwort leise">Der Einheitsführer hat noch nicht geantwortet.</div>' : nein ? '<div class="antwort leise">Als nicht möglich gemeldet.</div>' : "") : wartet ? `<div class="antwort"><b>Bitte antworten</b><div class="reihe"><button class="gruen" data-antwort="ja">Verstanden</button><button class="s3" data-antwort="drei">Verstanden, Status 3</button><button class="rot" data-antwort="nein">Nicht möglich</button></div></div>` : nein ? `<div class="antwort leise">Als nicht möglich gemeldet. <button data-antwort="ja">Doch übernehmen</button></div>` : "";
      return `<button class="kopf" data-auf aria-expanded="${auf}">${nein ? '<b class="marke s6">✗</b>' : marke(e.status)}<span class="was"><strong>${e.uebung && !this.d.bf ? '<i class="uebmarke">ÜBUNG</i> ' : ""}${neu ? '<i class="neumarke">NEU</i> ' : ""}${esc(e.stichwort)}</strong><span>${esc(e.adresse || "Keine Adresse")}</span>${!auf && letzte ? `<small>${letzte.art === "hinweis" ? "EAFüSt: " : ""}${esc(letzte.text)}</small>` : ""}</span><span class="zeit">${wann(e.zeit)}</span></button>${antwort}`
        + (!auf ? "" : `<div class="rumpf">
          ${e.text ? `<p class="text">${esc(e.text)}</p>` : ""}
          <dl>${[["Art", e.beschreibung], ["Objekt", e.objekt], ["Nummer", e.nummer], ["Weitere Kräfte", (e.weitere || []).join(", ")]].filter((x) => x[1]).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
          ${e.adresse || e.geo ? `<a class="navi" href="${esc(navi(e.adresse, e.geo))}" target="_blank" rel="noopener noreferrer">Navigation starten</a>` : ""}
          ${f ? '<p class="leise">Dieser Einsatz ist beendet.</p>' : lesen ? (e.status == null ? "" : `<p class="leise">Status ${e.status} · ${STATUS[e.status]}</p>`) : wartet || nein ? "" : `<h3>Status</h3>${this.tasten([3, 4, 1, 2, 5, 6, 0], e.status)}
          <h3>Rückmeldung</h3><form class="frei"><input data-frei="${esc(e.id)}" maxlength="1000" placeholder="Eigene Rückmeldung" aria-label="Eigene Rückmeldung" autocomplete="off"><button class="blau">Senden</button></form>
          <div class="rueck">${rueck.map((r, i) => `<button data-r="${i}">${esc(r)}</button>`).join("")}</div>`}
          ${this.bilder && ((!nein && !lesen) || (e.bilder || []).length) ? `<h3>Bilder</h3>${f || nein || lesen ? "" : '<div class="fotos"><button class="blau" data-foto="kamera">Foto aufnehmen</button><button data-foto="galerie">Aus Galerie</button></div>'}${bildListe([...(e.bilder || []), ...this.bilder.zu(e.id)], e.id, this.o.bildVon)}` : ""}
          ${e.verlauf.length ? `<h3>Verlauf</h3><ul class="verlauf">${[...e.verlauf].sort((a, b) => Date.parse(b.t) - Date.parse(a.t)).map(zeile).join("")}</ul>` : ""}
        </div>`);
    }
    zeichnen() {
      if (!this.d) return;
      const d = this.ausgang.auf(this.d);
      d.einsaetze = [...d.einsaetze].sort((a, b) => this.wartet(b) - this.wartet(a)); // Unbeantwortetes nach oben
      const h = d.einheit, sw = h.sprechwunsch, offen = d.einsaetze.filter((e) => e.status !== FERTIG), fertig = d.einsaetze.filter((e) => e.status === FERTIG);
      const oben = `${this.o.oben ? this.o.oben(d) : ""}<div class="meins"><${d.lesen ? "div" : "button"} class="einheit" data-einheitstatus>${marke(h.status)}<span><strong>${esc(h.name)}</strong><span>${STATUS[h.status] || ""}</span></span>${d.lesen ? '<span class="leise">Nur Anzeige</span></div>' : '<span class="aendern">Status ändern</span></button>'}${sw ? `<p class="wunsch${sw.status === 0 ? " dringend" : ""}">${STATUS[sw.status]} gemeldet ${wann(sw.zeit)}</p>` : ""}</div>`;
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
      if (this.bilder) bilderFuellen(l, this.o.bildUrl);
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
  /*TON>*/
  // Vorlesen mit der Stimme des Geräts. Text kommt fertig von der EAFüSt.
  function sprich(text) {
    try {
      const u = new SpeechSynthesisUtterance(text), v = speechSynthesis.getVoices().find((x) => x.lang.toLowerCase().startsWith("de"));
      u.lang = "de-DE"; u.rate = 0.95; if (v) u.voice = v; speechSynthesis.cancel(); speechSynthesis.speak(u);
    } catch (e) { /* ohne Stimme weiter */ }
  }
  /*<TON*/
  return { STATUS, KURZ, FERTIG, esc, uhr, wann, id, navi, lesen, merken, marke, frage, daneben, signal, waehlen, verkleinern, bildListe, bilderFuellen, bildGross, /*TON>*/ sprich, /*<TON*/ /*LISTE>*/ Liste, /*<LISTE*/ };
})();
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
  
  /*EXTERN>*/
  const MELD = "<li><b>Benachrichtigungen:</b> Oben einschalten, dann meldet sich das Handy bei einem neuen Einsatz auch gesperrt und bei geschlossener Seite, jede Minute, bis jemand antwortet. Es sind gewöhnliche Meldungen des Handys: Bei „Lautlos“ oder „Nicht stören“ bleibt es still. Auf dem Sperrbildschirm steht nur das Stichwort.</li><li><b>iPhone:</b> Benachrichtigungen gehen erst, wenn die Seite über <b>Teilen</b>, <b>Zum Home-Bildschirm</b> abgelegt ist und über das neue Symbol geöffnet wird.</li>";
  const extern = T("Anleitung: So funktioniert diese Seite", W("<b>Oben „Benachrichtigungen einschalten“ antippen.</b> Dann meldet sich das Handy auch gesperrt. Ohne das: Seite offen, Bildschirm an und Ton laut lassen, sonst kommt nichts an. Neue Einsätze erscheinen auf der offenen Seite von selbst, meist innerhalb von 10 Sekunden.") + G(...nummern(ABLAUF)) + NOTFALL
    + `<ul>${MELD}${FUNKLOCH}${UEB}<li><b>Mehrere Leute</b> können denselben Link und dasselbe Passwort gleichzeitig benutzen. Alle sehen denselben Stand.</li><li><b>Neu anmelden</b> müsst ihr euch nach 24 Stunden ohne Nutzung, spätestens nach drei Tagen.</li><li><b>Falsch abgelehnt?</b> Beim Einsatz auf <b>Doch übernehmen</b> tippen.</li><li><b>Blauer Text „EAFüSt:“</b> im Verlauf ist ein Hinweis an euch.</li><li><b>Fotos</b> sehen nur ihr, die EAFüSt und die Fahrzeuge aus Naila.</li></ul>`);
  const TON = "<li><b>Ton:</b> Einmal auf die Seite tippen, sonst bleibt sie stumm. Neue Alarme werden vorgelesen, das lässt sich oben ausschalten.</li>";
  const bf = T("Anleitung: So funktioniert diese Seite", W("<b>Das ist eine Übung.</b> Alles hier geht nur an die Leitung des Berufsfeuerwehrtags. Passiert wirklich etwas: 112 wählen und den Betreuern Bescheid sagen.") + G(...nummern(ABLAUF)) + `<ul>${TON}${FUNKLOCH}<li><b>Seite offen und Bildschirm an lassen.</b> Neue Einsätze erscheinen von selbst, meist innerhalb von 10 Sekunden.</li>${MELD}<li><b>Steht oben „Übung unterbrochen“,</b> bitte auf die Betreuer warten.</li></ul>`);
  const lesen = T("Anleitung: Diese Seite zeigt nur an", `<ul>${TON}<li>Antippen klappt einen Einsatz auf, mit Text, Fotos und <b>Navigation starten</b>.</li><li>Status und Rückmeldungen gibt der Einheitsführer über seinen eigenen Link.</li><li><b>Seite offen und Bildschirm an lassen.</b> Neue Einsätze erscheinen von selbst, meist innerhalb von 10 Sekunden.</li>${MELD}</ul>`);
  const anmelden = T("Hilfe zur Anmeldung", "<ul><li>Link und Passwort bekommt ihr von der EAFüSt Naila, das Passwort meist am Telefon.</li><li>Groß- und Kleinschreibung und Bindestriche genau so eingeben.</li><li>Nach fünf falschen Versuchen muss man kurz warten.</li><li>Steht hier „Link nicht gültig“, wurde er gesperrt oder ist abgelaufen. Die EAFüSt kann ihn wieder freigeben.</li></ul>");
  /*<EXTERN*/
  
  return {  /*EXTERN>*/ extern, bf, lesen, anmelden, /*<EXTERN*/  };
})();
// Externe Seite der EAFüSt. Läuft ohne Home-Assistant-Anmeldung.
(() => {
  "use strict";
  const link = location.pathname.split("/").filter(Boolean)[1] || "", $ = (i) => document.getElementById(i);
  let liste = null, summe = null, stand = 0, weg = false, takt = null, tonAn = false, wach = null, art = {};
  // Browser erlauben Ton, Stimme und dauerhaft hellen Bildschirm erst nach einem Tippen.
  const vorlesen = () => EAF.lesen("eaf-vorlesen", true);
  async function hell() { try { if (!document.hidden && navigator.wakeLock) wach = await navigator.wakeLock.request("screen"); } catch (e) { wach = null; } }
  function tonEin() { if (tonAn) return; tonAn = true; EAF.signal(1); EAF.sprich(" "); hell(); if (liste) liste.zeichnen(); }
  document.addEventListener("click", tonEin);

  async function ruf(aktion, daten = {}) {
    let r; const bild = daten instanceof Blob;
    try {
      r = await fetch(`/api/eafuest/${encodeURIComponent(link)}/${aktion}`, { method: "POST", credentials: "same-origin", cache: "no-store", headers: { "Content-Type": bild ? "image/jpeg" : "application/json", "X-EAFueSt": "1" }, body: bild ? daten : JSON.stringify(daten), signal: AbortSignal.timeout(bild ? 90000 : 15000) });
    } catch (e) { throw Object.assign(new Error("Keine Verbindung"), { netz: true }); }
    let j = {};
    try { j = await r.json(); } catch (e) { /* Fehlerseite statt JSON */ }
    if (r.ok) return j;
    throw Object.assign(new Error(j.fehler || `Fehler ${r.status}`), { nummer: r.status, anmelden: r.status === 401 && j.anmelden, ungueltig: j.link === false, endgueltig: r.status === 400 || r.status === 409 });
  }
  function zeige(was) { for (const i of ["anmelden", "einsaetze", "lade"]) $(i).hidden = i !== was; }
  function anmeldung(text) { zeige("anmelden"); $("fehler").hidden = !text; $("fehler").textContent = text || ""; if (matchMedia("(pointer: fine)").matches) $("passwort").focus(); }
  function ungueltig(text) { zeige("lade"); $("lade").textContent = text; clearInterval(takt); takt = null; }

  // --- Benachrichtigungen: Das Handy meldet sich auch gesperrt und bei geschlossener Seite. ---
  const ios = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const alsApp = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
  const P = { kann: "serviceWorker" in navigator && "PushManager" in window && "Notification" in window, reg: null, an: false, start: false, laeuft: false };
  const bytes = (t) => Uint8Array.from(atob(t.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  // Ein Abo gilt nur zum Schlüssel der EAFüSt, mit dem es angelegt wurde.
  const passt = (abo) => { try { const a = new Uint8Array(abo.options.applicationServerKey), b = bytes(art.push); return a.length === b.length && a.every((x, i) => x === b[i]); } catch (e) { return true; } };
  const anmeldenSW = () => navigator.serviceWorker.register("/eafuest-datei/sw.js", { scope: "/eafuest/" + link });
  // Der Service Worker muss laufen, bevor der Browser ein Abo vergibt.
  const aktiv = (reg) => new Promise((ok) => { const w = reg.installing || reg.waiting; if (reg.active || !w) ok(); else w.addEventListener("statechange", () => { if (w.state === "activated") ok(); }); });
  // Nach dem Anmelden: War auf diesem Gerät schon eingeschaltet, der EAFüSt den aktuellen Stand nennen.
  async function pushBereit() {
    if (!P.kann || !art.push || P.start) return; P.start = true;
    try {
      P.reg = await anmeldenSW();
      const abo = await P.reg.pushManager.getSubscription();
      if (abo && Notification.permission === "granted" && passt(abo)) { await ruf("push_an", { abo: abo.toJSON() }); P.an = true; }
      else if (abo) await abo.unsubscribe();
    } catch (e) { /* ohne Benachrichtigungen weiter */ }
    if (liste) liste.zeichnen();
  }
  async function pushEin() {
    if (P.laeuft) return; P.laeuft = true;
    try {
      // Die Frage des Browsers muss direkt aus dem Antippen kommen, sonst zeigt das iPhone sie nicht.
      if (await Notification.requestPermission() !== "granted") throw Object.assign(new Error("Benachrichtigungen wurden nicht erlaubt"), { klar: true });
      P.reg = P.reg || await anmeldenSW(); await aktiv(P.reg);
      let abo = await P.reg.pushManager.getSubscription();
      if (abo && !passt(abo)) { await abo.unsubscribe(); abo = null; }
      abo = abo || await P.reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(art.push) });
      try { await ruf("push_an", { abo: abo.toJSON() }); } catch (e) { if (e.endgueltig) await abo.unsubscribe().catch(() => {}); throw e; }
      P.an = true; liste.hinweis("Benachrichtigungen sind an");
    } catch (e) { liste.hinweis(e.netz ? "Keine Verbindung, bitte noch einmal versuchen" : e.klar || e.nummer ? e.message : "Benachrichtigungen ließen sich in diesem Browser nicht einschalten", true); }
    P.laeuft = false; liste.zeichnen();
  }
  async function pushAus(still) {
    try {
      const abo = P.reg && await P.reg.pushManager.getSubscription();
      if (abo) { await ruf("push_aus", { endpunkt: abo.endpoint }).catch(() => {}); await abo.unsubscribe(); }
    } catch (e) { /* schon weg */ }
    P.an = false; if (!still) { liste.hinweis("Benachrichtigungen sind aus"); liste.zeichnen(); }
  }
  function pushZeile() {
    if (!art.push) return "";
    if (P.an) return '<p class="pushz an"><span>Benachrichtigungen sind an: Das Handy meldet sich auch gesperrt. Ist es stumm, bleibt es stumm.</span><button id="pushaus">Ausschalten</button></p>';
    if (P.kann) return Notification.permission === "denied" ? '<p class="pushz">Benachrichtigungen sind für diese Seite gesperrt. Im Browser bei den Einstellungen dieser Website wieder erlauben, dann die Seite neu laden.</p>' : '<button class="ton push" id="pushein">Benachrichtigungen einschalten: Dann meldet sich das Handy auch gesperrt</button>';
    if (ios && !alsApp) return '<p class="pushz"><b>iPhone:</b> Damit sich das Handy auch gesperrt meldet, auf <b>Teilen</b> tippen, dann <b>Zum Home-Bildschirm</b>. Die Seite über das neue Symbol öffnen, dort anmelden und die Benachrichtigungen einschalten.</p>';
    return `<p class="pushz">Dieser Browser kann keine Benachrichtigungen. Seite offen und Bildschirm an lassen${ios ? ". Nötig ist iOS 16.4 oder neuer." : " oder den Link in Chrome oder Firefox öffnen."}</p>`;
  }

  function uebernehmen(d) {
    stand = Date.now(); weg = false;
    if (!d.unveraendert) {
      summe = d.summe;
      liste = liste || new EAF.Liste({
        wurzel: $("einsaetze"), schluessel: "eaf-" + link.slice(0, 8), oben, erinnern: true, hilfe: d.lesen ? HILFE.lesen : d.bf ? HILFE.bf : HILFE.extern,
        ansagen: (l) => { if (vorlesen()) setTimeout(() => EAF.sprich(l.map((e) => e.ansage).filter(Boolean).slice(0, 3).join(" ")), 1500); },
        bildUrl: async (pfad, groesse) => `/api/eafuest/${encodeURIComponent(link)}/bild/${pfad}/${groesse}`,
        bildSenden: async (x) => { try { uebernehmen(await ruf(`bild/${x.einsatz}?${new URLSearchParams({ zeit: x.zeit, kennung: x.kennung })}`, x.blob)); } catch (e) { if (e.anmelden) anmeldung("Bitte neu anmelden, deine Bilder werden danach übertragen."); throw e; } },
        bildWeg: async (einsatz, bild) => uebernehmen(await ruf("bild_loeschen", { einsatz, bild })),
        senden: async (x) => { try { uebernehmen(await ruf("melden", x)); } catch (e) { if (e.anmelden) anmeldung("Bitte neu anmelden, deine Meldung wird danach übertragen."); if (e.ungueltig) ungueltig(e.message); throw e; } },
      });
      art = d; liste.daten(d); document.title = `${d.einheit.name} · EAFüSt`; pushBereit();
    } else if (liste) liste.zeichnen();
    if ($("einsaetze").hidden) zeige("einsaetze");
  }
  const oben = () => `${art.bf ? `<p class="uebung${art.pause ? " halt" : ""}">${art.pause ? "<b>Übung unterbrochen</b><br>Bitte auf die Betreuer warten." : "<b>Übung</b> · Berufsfeuerwehrtag"}</p>` : ""}${tonAn ? "" : '<button class="ton">Ton einschalten: hier tippen, damit Alarme zu hören sind</button>'}${pushZeile()}<div class="leiste">${weg ? `<span class="weg">Keine Verbindung seit ${EAF.uhr(stand)}</span>` : "<span>EAFüSt Naila</span>"}<span class="rechts"><button id="vorlesen" aria-pressed="${vorlesen()}">Vorlesen: ${vorlesen() ? "an" : "aus"}</button>${art.offen ? "" : '<button id="abmelden">Abmelden</button>'}</span></div>`;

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
    try { await ruf("anmelden", { passwort: $("passwort").value }); $("passwort").value = ""; summe = null; zeige("lade"); starten(); if (liste) { liste.ausgang.los(); liste.bilder.los(); } }
    catch (e) { if (e.ungueltig) ungueltig(e.message); else anmeldung(e.message); }
    b.disabled = false;
  });
  $("zeigen").addEventListener("change", (ev) => { $("passwort").type = ev.target.checked ? "text" : "password"; });
  document.addEventListener("click", async (ev) => {
    if (ev.target.id === "pushein") { pushEin(); return; }
    if (ev.target.id === "pushaus") { pushAus(); return; }
    if (ev.target.id === "vorlesen") { EAF.merken("eaf-vorlesen", !vorlesen()); if (vorlesen()) EAF.sprich("Vorlesen ist an."); liste.zeichnen(); return; }
    if (ev.target.id !== "abmelden") return;
    await pushAus(true); // Wer sich abmeldet, bekommt auf diesem Gerät auch keine Benachrichtigungen mehr.
    try { await ruf("abmelden"); } catch (e) { if (e.netz) return; }
    location.reload();
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) return; if (tonAn && (!wach || wach.released)) hell(); if ($("anmelden").hidden) holen(); });
  $("hilfe").innerHTML = HILFE.anmelden;
  starten();
})();
