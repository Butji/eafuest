// EAFüSt-Karten für Home Assistant (FF Naila) – erstellt von Claude
// eafuest-leitstelle.js: eafuest-dispo-card (Einsätze verteilen, mit bereich: bf für den BF-Tag); eafuest-einheiten.js: eafuest-einheiten-card
// (Einheiten, Links, Einrichtung); eafuest-anlegen.js: Einsatz anlegen mit Karte; eafuest-tablet.js: eafuest-einsaetze-card (Fahrzeug-Tablet);
// eafuest-anleitung.js: Anleitungen. Daten kommen aus der Integration „EAFüSt“ (GitHub Butji/eafuest).
// Quelle: Ordner „quelle“ im Repository, zusammengesetzt mit bauen.py.
(() => {
const VERSION = "0.4.3";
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
return { STATUS, KURZ, FERTIG, esc, uhr, wann, id, navi, lesen, merken, marke, frage, daneben, signal, waehlen, verkleinern, bildListe, bilderFuellen, bildGross,  /*LISTE>*/ Liste, /*<LISTE*/ };
})();
/*TABLET>*/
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
return { /*FAHRZEUG>*/ fahrzeug, /*<FAHRZEUG*/   };
})();
/*<TABLET*/
const CSS = `/* --eaf-o/--eaf-u: Rand unter Status- und Navigationsleiste des Geräts. In Home Assistant liefert ihn die App, auf der eigenen Seite der Browser. */
.eaf { --eaf-o: var(--safe-area-inset-top, env(safe-area-inset-top, 0px)); --eaf-u: var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px)); --rot: #c62828; --gruen: #2e7d32; --blau: #1565c0; --gelb: #b26a00; --grau: #5f6368; --lila: #ad1457; color: var(--eaf-text); font-size: 16px; line-height: 1.4; position: relative; }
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
.eaf .zeit { color: var(--eaf-leise); font-size: 14px; white-space: nowrap; } .eaf .uebmarke { font-style: normal; font-weight: 700; background: #ffc400; color: #1b1d21; border-radius: 7px; padding: 1px 7px; font-size: 13px; vertical-align: 2px; } .eaf .neumarke { font-style: normal; background: var(--rot); color: #fff; border-radius: 7px; padding: 1px 7px; font-size: 13px; vertical-align: 2px; }
.eaf .rumpf { padding: 0 16px 16px; } .eaf .text { white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 0 12px; font-size: 17px; }
.eaf dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 4px 14px; margin: 0 0 12px; } .eaf dt { color: var(--eaf-leise); } .eaf dd { margin: 0; overflow-wrap: anywhere; }
.eaf .navi { display: flex; align-items: center; justify-content: center; min-height: 52px; border-radius: 14px; background: var(--blau); color: #fff; text-decoration: none; font-weight: 600; }
.eaf .tasten { display: grid; grid-template-columns: repeat(auto-fit, minmax(74px, 1fr)); gap: 8px; }
.eaf .taste { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 68px; padding: 6px 4px; line-height: 1.15; } .eaf .taste b { font-size: 24px; } .eaf .taste small { font-size: 12px; }
.eaf .taste.an { box-shadow: inset 0 0 0 4px #fff; }
.eaf .frei { display: flex; gap: 8px; margin-bottom: 10px; } .eaf .frei input { flex: 1; min-width: 0; }
.eaf .rueck { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; } .eaf .rueck button { text-align: left; font-size: 15px; line-height: 1.25; padding: 8px 12px; overflow-wrap: anywhere; }
.eaf .verlauf { list-style: none; margin: 0; padding: 0; } .eaf .verlauf li { display: flex; gap: 12px; padding: 7px 0; border-top: 1px solid var(--eaf-linie); } .eaf .verlauf b { flex: none; min-width: 46px; font-variant-numeric: tabular-nums; } .eaf .verlauf span { min-width: 0; overflow-wrap: anywhere; white-space: pre-wrap; } .eaf .verlauf em { color: var(--eaf-leise); font-size: 14px; } .eaf .verlauf .hinweis span { color: var(--eaf-link); font-weight: 600; }
.eaf dialog.eaf-fenster { border: 0; border-radius: 24px; padding: 20px; width: min(560px, calc(100vw - 24px)); max-height: calc(100vh - 32px - var(--eaf-o) - var(--eaf-u)); top: var(--eaf-o); bottom: var(--eaf-u); overflow-y: auto; background: var(--eaf-karte); color: var(--eaf-text); overscroll-behavior: contain; }
.eaf dialog.eaf-fenster.gross { width: min(860px, calc(100vw - 24px)); }
.eaf dialog::backdrop { background: rgba(0, 0, 0, .6); }
.eaf .reihe { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; } .eaf .reihe > button { flex: 1 1 140px; } .eaf .stapel { display: grid; gap: 8px; margin-top: 16px; }
.eaf .eaf-toast { position: fixed; left: 50%; bottom: calc(20px + var(--eaf-u)); transform: translateX(-50%); z-index: 5; background: var(--gruen); color: #fff; border-radius: 16px; padding: 12px 18px; max-width: calc(100vw - 32px); box-shadow: 0 4px 16px rgba(0, 0, 0, .4); } .eaf .eaf-toast.rot { background: var(--rot); }
.eaf [hidden] { display: none !important; }
.eaf .einsatz.wartet { box-shadow: inset 0 0 0 3px var(--gelb); } .eaf .antwort { padding: 0 16px 16px; } .eaf .antwort .reihe { margin-top: 8px; } .eaf .antwort .reihe > button { flex: 1 1 100px; min-height: 60px; font-weight: 600; } .eaf .antwort > button { margin-left: 8px; }
.eaf .sw { background: var(--gelb); color: #fff; }
.eaf .fotos { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; } .eaf .fotos button { flex: 1 1 140px; min-height: 56px; font-weight: 600; }
.eaf .bilder { display: grid; align-items: start; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; } .eaf .bild { padding: 0; overflow: hidden; text-align: left; font-size: 13px; } .eaf .bild img { display: block; width: 100%; aspect-ratio: 4/3; object-fit: cover; background: #000; } .eaf .bild span { display: block; padding: 6px 10px; overflow-wrap: anywhere; } .eaf .bild em { display: block; color: var(--eaf-leise); }
.eaf dialog.gucken { width: min(1100px, calc(100vw - 16px)); padding: 12px; } .eaf dialog.gucken img { display: block; width: 100%; max-height: calc(100vh - 150px - var(--eaf-o) - var(--eaf-u)); min-height: 200px; object-fit: contain; background: #000; border-radius: 12px; }
.eaf .hilfe { background: var(--eaf-karte); border-radius: 20px; margin-bottom: 12px; line-height: 1.45; } .eaf .hilfe summary { cursor: pointer; padding: 13px 16px; font-weight: 600; list-style: none; border-radius: 20px; display: flex; gap: 10px; } .eaf .hilfe summary::-webkit-details-marker { display: none; } .eaf .hilfe summary::before { content: "?"; flex: none; width: 24px; height: 24px; line-height: 24px; text-align: center; border-radius: 12px; background: var(--blau); color: #fff; font-size: 15px; } .eaf .hilfe summary::after { content: "▾"; margin-left: auto; } .eaf .hilfe[open] summary::after { transform: rotate(180deg); }
.eaf .hi { padding: 2px 16px 14px; } .eaf .hg { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); gap: 12px 18px; } .eaf .hi p { margin: 2px 0 0; } .eaf .hi ul { margin: 12px 0 0; padding-left: 20px; } .eaf .hi li { margin-bottom: 6px; } .eaf .hi .hw { margin: 12px 0; padding: 10px 14px; border-radius: 12px; background: color-mix(in srgb, var(--gelb) 22%, transparent); border-left: 5px solid var(--gelb); }
.eaf dialog .hilfe { background: var(--eaf-feld); }
`;
const { STATUS, FERTIG, esc, uhr, wann, marke, frage, daneben, lesen, merken, signal } = EAF;
const nein = (z) => !!z.antwort && z.antwort.art === "nein", wartet = (z) => z.antwort === null && z.status == null; // ohne Feld: Integration vor 0.2
const ARTEN = { fahrzeug: "Fahrzeuge Naila", ort: "Außenorte", extern: "Externe Kräfte", bf: "Einheiten BF-Tag" };
const STAND = { geplant: "Geplant", neu: "Neu", zugewiesen: "Zugewiesen", anfahrt: "Übernommen", vor_ort: "Vor Ort", erledigt: "Erledigt" };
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
else if (m.art === "hinweis") { this.hoerer.forEach((k) => k.dispoHinweis && k.dispoHinweis(m.text, m.rot)); return; }
else if (m.art === "einsatz") {
const alt = d.einsaetze.get(m.einsatz.id), neu = !alt, abs = m.einsatz.zuweisungen.filter(nein).find((z) => alt && alt.zuweisungen.some((y) => y.e === z.e && !nein(y)));
if (abs) this.hoerer.forEach((k) => k.absage && k.absage(m.einsatz, abs));
d.einsaetze.set(m.einsatz.id, m.einsatz); if ((neu || alt.stand === "geplant") && m.einsatz.stand === "neu") this.hoerer.forEach((k) => k.eingang && k.eingang(m.einsatz)); }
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
// Bilder kommen mit der HA-Anmeldung, deshalb nicht direkt als <img src>.
bildCache: new Map(),
bildUrl(pfad, groesse) {
const k = `${pfad}/${groesse}`; if (this.bildCache.has(k)) return this.bildCache.get(k);
const p = this.hass.fetchWithAuth(`/api/eafuest_bild/${k}`).then(async (r) => { if (!r.ok) throw new Error("Bild nicht geladen"); return URL.createObjectURL(await r.blob()); });
p.catch(() => this.bildCache.delete(k)); this.bildCache.set(k, p);
if (this.bildCache.size > 300) { const [a, b] = this.bildCache.entries().next().value; this.bildCache.delete(a); b.then((u) => URL.revokeObjectURL(u), () => {}); }
return p;
},
async bildSenden(einsatz, blob, mehr) {
if (this.hass.connected === false) throw new Error("Keine Verbindung zu Home Assistant");
const r = await this.hass.fetchWithAuth(`/api/eafuest_bild/${einsatz}?${new URLSearchParams(mehr)}`, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob, signal: AbortSignal.timeout(90000) });
if (r.ok) return; let j = {}; try { j = await r.json(); } catch (e) { /* keine Antwort */ }
throw Object.assign(new Error(j.fehler || j.message || `Fehler ${r.status}`), { endgueltig: [400, 403, 409, 413].includes(r.status) });
},
async ruf(befehl, daten = {}) {
const h = this.hass;
if (!h || h.connected === false) throw new Error("Keine Verbindung zu Home Assistant");
return Promise.race([h.callWS({ type: befehl, ...daten }), new Promise((_, f) => setTimeout(() => f(new Error("Zeitüberschreitung")), 20000))]);
},
};
class Basis extends HTMLElement {
get bf() { return this._c.bereich === "bf"; }
einheiten(d) { return d.einheiten.filter((x) => (x.art === "bf") === this.bf); }
setConfig(c) { this._c = { hoehe: "calc(100vh - var(--header-height, 56px) - var(--safe-area-inset-top, 0px) - var(--safe-area-inset-bottom, 0px))", ...c }; }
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
// bf: nur Übungen (true) oder nur echte Einsätze (false) zählen, ohne Angabe beide
const lage = (d, k, bf) => { let offen = 0; for (const e of d.einsaetze.values()) if ((bf === undefined || !!e.bf === bf) && e.stand !== "erledigt" && e.zuweisungen.some((z) => z.e === k && z.status !== FERTIG && !nein(z))) offen++; return offen; };
const kopieren = async (text) => {
try { await navigator.clipboard.writeText(text); return true; } catch (e) {
const t = document.createElement("textarea"); t.value = text; t.style.cssText = "position:fixed;opacity:0"; document.body.append(t); t.select();
const ok = document.execCommand("copy"); t.remove(); return ok;
}
};
/*TABLET>*/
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
// Erst der volle Name („Marxgrün 43/1“), weil Außenorte dieselbe Nummer tragen können; dann wie bisher.
const voll = d.einheiten.find((e) => (e.art === "fahrzeug" || e.art === "ort") && n.includes(e.name.toLowerCase())); if (voll) return voll;
if (m) return d.einheiten.find((e) => e.art === "fahrzeug" && e.name.includes(m[0]));
const orte = d.einheiten.filter((e) => e.art === "ort" && n.includes(e.name.toLowerCase().replace(/\s+\d+\/\d+$/, ""))); return orte.length === 1 ? orte[0] : undefined;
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
this._l = new EAF.Liste({ wurzel: w, schluessel: "eaf-" + k, einheit: k, hilfe: HILFE.fahrzeug,
bildUrl: (p, g) => quelle.bildUrl(p, g), bildVon: (b) => (b.lokal ? u.name : b.e ? einheit(quelle.d, b).name : "EAFüSt"),
bildSenden: (x) => quelle.bildSenden(x.einsatz, x.blob, { einheit: k, zeit: x.zeit, kennung: x.kennung }),
bildWeg: (e, b) => quelle.ruf("eafuest/bild_loeschen", { einsatz: e, bild: b, einheit: k }),
senden: async (x) => {
try { await quelle.ruf("eafuest/melden", { ...x, einheit: k }); } catch (e) { if (e && (e.code === "fehler" || e.code === "invalid_format")) e.endgueltig = true; throw e instanceof Error ? e : Object.assign(new Error(e.message || "Fehler"), e); }
} });
}
const namen = (e) => e.zuweisungen.filter((z) => z.e !== u.id && z.status !== FERTIG && !nein(z)).map((z) => einheit(d, z).name).sort();
this._l.daten({
einheit: { name: u.name, status: u.status, status_zeit: u.status_zeit, sprechwunsch: u.sprechwunsch }, rueckmeldungen: d.rueckmeldungen, pause: !!(d.bf && d.bf.pause),
einsaetze: [...d.einsaetze.values()].map((e) => ({ e, z: e.zuweisungen.find((z) => z.e === u.id) })).filter((x) => x.z && !(x.z.status === FERTIG && Date.now() - Date.parse(x.z.ende) > 43200000))
.sort((a, b) => (a.z.status === FERTIG) - (b.z.status === FERTIG) || nein(a.z) - nein(b.z) || a.z.seit.localeCompare(b.z.seit) || a.e.zeit.localeCompare(b.e.zeit))
.map(({ e, z }) => ({ id: e.id, nummer: e.nummer, uebung: !!e.bf, stichwort: e.bf ? e.stichwort.replace(/^ÜBUNG: /, "") : e.stichwort, beschreibung: e.beschreibung, adresse: e.adresse, objekt: e.objekt, zeit: e.zeit, status: z.status, bilder: e.bilder || [], antwort: z.antwort === null ? null : (z.antwort || { art: "ja" }).art, weitere: namen(e),
text: [e.alarmtext, e.zusatz, e.lagemeldungen].filter((t) => t && t !== e.stichwort).join("\n"),
verlauf: e.verlauf.filter((v) => v.art === "hinweis" || ["rueckmeldung", "status", "antwort"].includes(v.art) && v.e === u.id || v.art === "rueckmeldung").map((v) => (v.e && v.e !== u.id ? { ...v, text: `${einheit(d, v).name}: ${v.text}` } : v)) })),
});
}
}
/*<TABLET*/
const zeigen = (type, name, description) => (window.customCards = window.customCards || []).push({ type, name, description });
/*TABLET>*/
if (!customElements.get("eafuest-einsaetze-card")) {
customElements.define("eafuest-einsaetze-card", Einsaetze);
zeigen("eafuest-einsaetze-card", "EAFüSt Einsätze (Tablet)", "Zugewiesene Einsätze mit Status und Rückmeldung");
}
/*<TABLET*/
console.info(`%c eafuest-karten ${VERSION} `, "background:#1565c0;color:#fff");
})();
