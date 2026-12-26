// Ansicht für die Alarmmonitore. Läuft nur im eigenen Netz, holt alle zwei Sekunden den Stand und nimmt nur die lokale Karte.
(() => {
  "use strict";
  const $ = (i) => document.getElementById(i), token = location.pathname.split("/").filter(Boolean)[1] || "", pc = new URLSearchParams(location.search).has("pc");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const zwei = (n) => String(n).padStart(2, "0"), uhr = (t) => { const d = new Date(t); return `${zwei(d.getHours())}:${zwei(d.getMinutes())}`; };
  const STAND = { neu: "Neu", zugewiesen: "Alarmiert", anfahrt: "Übernommen", vor_ort: "Vor Ort" };
  let d = null, versatz = 0, seite = 0, gewechselt = 0, letzter = Date.now(), summe = "";
  const jetzt = () => Date.now() + versatz;
  const setze = (el, html) => { if (el._h !== html) { el._h = html; el.innerHTML = html; } };

  const chips = (e) => (e.einheiten.length ? e.einheiten.map((u) => `<span class="chip"><i class="st s${u.status ?? "n"}">${u.status ?? (u.wartet ? "?" : "–")}</i>${esc(u.name)}</span>`).join("") : '<span class="chip leer">Noch keine Einheit</span>');
  const karteE = (e) => `<article class="e ${esc(e.stand)}"><span class="nr">${e.nr}</span><div><h2>${esc(e.stichwort)}</h2><p>${esc(e.adresse || "Keine Adresse")}</p></div><div class="zeit"><b>${uhr(e.zeit)}</b>${STAND[e.stand] || ""}</div><div class="chips">${chips(e)}</div></article>`;

  function zeichnen() {
    if (!d) return;
    const l = d.einsaetze, neu = l.filter((e) => e.stand === "neu").length;
    document.body.classList.toggle("bf", d.bf);
    $("titel").textContent = d.bf ? "Übung · Berufsfeuerwehrtag" : "EAFüSt Naila";
    setze($("zahlen"), `<span><b>${neu}</b> neu</span><span><b>${l.length - neu}</b> in Arbeit</span><span><b>${d.erledigt}</b> heute erledigt</span>`);
    // Frisch alarmierte Einsätze groß, mehrere abwechselnd
    const frisch = l.filter((e) => e.alarm && jetzt() - Date.parse(e.alarm) < d.gross * 1000 && e.einheiten.length), g = frisch[Math.floor(Date.now() / 12000) % (frisch.length || 1)];
    const da = !!g; if (document.body.classList.toggle("gross", da) !== gewesen) { gewesen = da; requestAnimationFrame(() => kartenGroesse()); }
    $("gross").hidden = !da;
    if (g) setze($("gross"), `<p class="art">${d.bf ? "Übungsalarm" : "Neuer Einsatz"} · Nr. ${g.nr} · ${uhr(g.alarm)}</p><h2 class="${g.stichwort.length > 34 ? "lang" : ""}">${esc(g.stichwort)}</h2><p class="adresse">${esc(g.adresse || "Keine Adresse")}</p>${g.text ? `<p class="text">${esc(g.text)}</p>` : ""}<div class="chips">${g.einheiten.map((u) => `<span class="chip">${esc(u.name)}</span>`).join("")}</div>`);
    liste(l);
    setze($("einheiten"), d.einheiten.map((u) => `<div class="u"><i class="st s${u.wunsch ?? u.status}">${u.wunsch ?? u.status}</i><span>${esc(u.name)}<small>${u.nr.length ? `Einsatz ${u.nr.join(", ")}` : u.uebung ? "in Übung" : esc(u.info || "frei")}</small></span></div>`).join(""));
    const f = $("fuss"), text = d.pause ? "Übung unterbrochen" : d.andere ? (d.bf ? `Dazu ${d.andere === 1 ? "ein echter Einsatz" : `${d.andere} echte Einsätze`} bei der EAFüSt` : "Nebenbei läuft ein Berufsfeuerwehrtag") : "";
    f.hidden = !text; f.textContent = text; f.classList.toggle("halt", !!d.pause || !d.bf);
    $("echt").hidden = !d.echt; if (d.echt) setze($("echt"), `<b>ECHTER ALARM</b><h2>${esc(d.echt.stichwort)}</h2><p>${esc(d.echt.adresse)}</p><small>${uhr(d.echt.zeit)} Uhr · Diese Ansicht wird geschlossen, darunter liegt AMweb.</small>`);
    karteZeigen(l, g);
  }
  let gewesen = false;

  // So viele Einsätze je Seite, wie Platz haben. Der Rest kommt nach zehn Sekunden.
  function liste(l) {
    const el = $("liste");
    if (!l.length) { setze(el, '<p class="leer-text">Keine offenen Einsätze</p>'); el._k = ""; return; }
    const k = JSON.stringify([l, innerWidth, innerHeight]);
    if (el._k !== k && !document.body.classList.contains("gross")) {
      el._k = k; el._h = null; el.innerHTML = l.map(karteE).join("") + '<p id="seite">Seite 1</p>';
      const platz = el.clientHeight - el.lastChild.offsetHeight - 14, abstand = parseFloat(getComputedStyle(el).rowGap) || 0; seiten = [[]]; let h = 0;
      [...el.querySelectorAll(".e")].forEach((x, i) => { const n = x.offsetHeight + abstand; if (h + n > platz && seiten.at(-1).length) { seiten.push([]); h = 0; } seiten.at(-1).push(i); h += n; });
      seite = Math.min(seite, seiten.length - 1);
    }
    if (Date.now() - gewechselt > 10000) { gewechselt = Date.now(); seite = (seite + 1) % seiten.length; }
    setze(el, (seiten[seite] || []).filter((i) => l[i]).map((i) => karteE(l[i])).join("") + (seiten.length > 1 ? `<p id="seite">Seite ${seite + 1} von ${seiten.length}</p>` : ""));
  }
  let seiten = [[]];

  /* Karte: amtliche Vektorkarte aus /local/karte, wie in „FFN Kartenhintergrund“ */
  const ORT = "/local/karte/"; let karte = null, kaputt = false, pins = new Map(), blick = "";
  const skript = (u) => new Promise((ok, f) => { const s = document.createElement("script"); s.src = u; s.onload = ok; s.onerror = () => f(new Error(u)); document.head.append(s); });
  const auspacken = async (b) => { const k = new Uint8Array(b, 0, Math.min(2, b.byteLength)); return k[0] === 0x1f && k[1] === 0x8b ? new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer() : b; };
  async function protokoll(p, ab) {
    const [, art, rest] = p.url.match(/^ffnkarte:\/\/([^/]+)\/(.+)$/), t = decodeURIComponent(rest).split("/");
    const r = await fetch(art === "by" ? `${ORT}by/${t.join("_")}.pbf` : `${ORT}fonts/${encodeURIComponent(`${t[0].replace(/ /g, "_")}_${t[1]}`)}.pbf`, { signal: ab && ab.signal });
    if (r.ok) return { data: await auspacken(await r.arrayBuffer()) };
    if (art === "by") throw new Error("Kachel fehlt"); return { data: new ArrayBuffer(0) };
  }
  async function karteLaden() {
    try {
      await skript(ORT + "maplibre-gl.js"); window.maplibregl.addProtocol("ffnkarte", protokoll);
      const r = await fetch(ORT + "stil.json"); if (!r.ok) throw new Error("Kartenstil fehlt"); const s = await r.json();
      s.sources = { by: { type: "vector", tiles: ["ffnkarte://by/{z}/{x}/{y}"], minzoom: 5, maxzoom: 15 } }; s.glyphs = "ffnkarte://schrift/{fontstack}/{range}"; s.sprite = location.origin + ORT + "sprites_by"; s.layers = s.layers.filter((e) => !e.source || e.source === "by");
      const k = new window.maplibregl.Map({ container: "grund", style: s, center: [d.mitte[1], d.mitte[0]], zoom: 11, interactive: false, attributionControl: false, fadeDuration: 0 });
      k.on("error", () => {}); // fehlende Kacheln jenseits des Landkreises
      const q = document.createElement("div"); q.id = "quelle"; q.textContent = "© Bayerische Vermessungsverwaltung, GeoBasis-DE / BKG (Daten verändert), CC BY 4.0"; $("karte").append(q);
      karte = k; blick = ""; new ResizeObserver(kartenGroesse).observe($("grund")); zeichnen();
    } catch (e) { console.warn(e); kaputt = true; $("ohnekarte").hidden = false; }
  }
  function kartenGroesse() { if (karte) { karte.resize(); blick = ""; if (d) zeichnen(); } }
  function karteZeigen(l, g) {
    if (!karte) return;
    const mit = l.filter((e) => e.geo), ids = new Set(mit.map((e) => e.id));
    for (const [k, m] of pins) if (!ids.has(k)) { m.remove(); pins.delete(k); }
    for (const e of mit) {
      let m = pins.get(e.id);
      if (!m) { const x = document.createElement("div"); m = new window.maplibregl.Marker({ element: x, anchor: "bottom-left" }); pins.set(e.id, m); m.setLngLat([e.geo.lon, e.geo.lat]).addTo(karte); }
      else m.setLngLat([e.geo.lon, e.geo.lat]);
      const x = m.getElement(); x.classList.add("pin"); for (const s of Object.keys(STAND)) x.classList.toggle(s, s === e.stand); x.textContent = e.nr;
    }
    const neu = g ? JSON.stringify(g.geo || "ohne") : JSON.stringify(mit.map((e) => [e.geo.lat, e.geo.lon])); if (neu === blick) return; blick = neu;
    if (g && g.geo) karte.jumpTo({ center: [g.geo.lon, g.geo.lat], zoom: 14.5 });
    else if (mit.length === 1) karte.jumpTo({ center: [mit[0].geo.lon, mit[0].geo.lat], zoom: 13 });
    else if (mit.length) { const b = new window.maplibregl.LngLatBounds(); mit.forEach((e) => b.extend([e.geo.lon, e.geo.lat])); karte.fitBounds(b, { padding: 70, maxZoom: 13.5, animate: false }); }
    else karte.jumpTo({ center: [d.mitte[1], d.mitte[0]], zoom: 11 });
  }

  async function holen() {
    try {
      const r = await fetch(`/api/eafuest_monitor/${encodeURIComponent(token)}?${new URLSearchParams({ summe, ...(pc ? { pc: "1" } : {}) })}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
      if (r.status === 404) { setze($("liste"), '<p class="leer-text">Dieser Link gilt nicht oder die Seite wurde nicht aus dem Netz im Gerätehaus geöffnet.</p>'); return; }
      if (!r.ok) throw new Error(String(r.status));
      const x = await r.json(); versatz = Date.parse(x.jetzt) - Date.now(); letzter = Date.now(); if (!x.unveraendert) { d = x; summe = x.summe; } if (!karte && !kaputt && !laden) { laden = true; karteLaden(); }
    } catch (e) { /* nächster Versuch gleich */ }
  }
  let laden = false;
  async function schleife() { await holen(); zeichnen(); const w = $("weg"); w.hidden = Date.now() - letzter < 12000; w.textContent = `Keine Verbindung seit ${uhr(letzter)}`; setTimeout(schleife, 2000); }
  const takt = () => { const t = new Date(jetzt()); $("uhr").firstChild.textContent = `${zwei(t.getHours())}:${zwei(t.getMinutes())}`; $("uhr").lastChild.textContent = t.toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" }); };
  setInterval(takt, 1000); takt(); schleife();
})();
