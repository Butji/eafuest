// EAFüSt: Einsatz anlegen, planen und bearbeiten, mit Adresssuche und Pin auf der Karte (FF Naila) – erstellt von Claude
// Quelle: quelle/anlegen.js in Butji/eafuest. Braucht eafuest-leitstelle.js; der Kartenhintergrund kommt aus „FFN Kartenhintergrund“, falls vorhanden.
// Ohne umschließende Funktion: Als Modul hat die Datei ihren eigenen Namensraum, und „Rollen & Rechte“ erkennt so die benutzten Befehle.
const KSTIL = `<style>.ko { position: relative; height: 260px; border-radius: 16px; overflow: hidden; background: var(--eaf-feld); margin: 6px 0; z-index: 0; } .ko .kb { position: absolute; inset: 0; } .ko p { margin: 0; padding: 16px; color: var(--eaf-leise); }
  .ko .pin { width: 34px !important; height: 46px !important; margin: -46px 0 0 -17px !important; } .ko .pin svg { display: block; width: 34px; height: 46px; filter: drop-shadow(0 2px 3px rgba(0,0,0,.5)); } .ko .leaflet-control-attribution { font-size: 11px; }</style>`;
const STIL = `<style>
  .at { border-radius: 14px; background: var(--eaf-feld); overflow: hidden; } .at button { display: block; width: 100%; text-align: left; background: none; border-radius: 0; min-height: 46px; padding: 8px 14px; border-bottom: 1px solid var(--eaf-linie); } .at button small { display: block; color: var(--eaf-leise); }
  .ks { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; color: var(--eaf-leise); font-size: 14px; min-height: 40px; } .ks span { flex: 1 1 200px; } .ks button { min-height: 40px; padding: 4px 12px; color: var(--eaf-text); }
  .gr { margin: 10px 0 6px; } [data-einheiten] > :first-child { margin-top: 0; }
  .drei { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; } .drei .an { background: var(--blau); color: #fff; } .drei input { grid-column: span 2; }
</style>`;
const PIN = '<svg viewBox="0 0 34 46" aria-hidden="true"><path d="M17 1C8.200 1 1.500 7.800 1.500 16.300 1.500 27.500 17 45 17 45s15.500-17.500 15.500-28.700C32.500 7.800 25.800 1 17 1z" fill="#c62828" stroke="#fff" stroke-width="2"/><circle cx="17" cy="16.500" r="6" fill="#fff"/></svg>';
const skript = (url) => new Promise((ok, f) => { const s = document.createElement("script"); s.src = url; s.onload = ok; s.onerror = () => f(new Error("Kartenbibliothek nicht geladen")); document.head.append(s); });

// Karte mit einem Pin. o.gesetzt(lat, lon) wird bei Tippen und Verschieben gerufen; ohne ist sie nur Anzeige.
const kartenfeld = (wirt, o) => {
  const el = document.createElement("div"); el.className = "ko"; el.innerHTML = KSTIL + '<div class="kb"></div>';
  let karte, pin, L, ziel = null, tot = false, sehen;
  const zeichne = () => {
    if (!karte) return;
    if (!ziel) { if (pin) { pin.remove(); pin = null; } return; }
    const p = [ziel.lat, ziel.lon];
    if (!pin) {
      pin = L.marker(p, { icon: L.divIcon({ className: "pin", html: PIN }), draggable: !!o.gesetzt, keyboard: false }).addTo(karte);
      if (o.gesetzt) pin.on("dragend", () => { const q = pin.getLatLng(); o.gesetzt(q.lat, q.lng); });
    } else pin.setLatLng(p);
  };
  (async () => {
    try {
      const ffn = window.FFNKarte, wurzel = el.querySelector(".kb");
      if (ffn) L = await ffn.leaflet(); else { if (!window.L) await skript("/local/karte/leaflet.js"); L = window.L; }
      const css = document.createElement("link"); css.rel = "stylesheet"; css.href = ffn ? ffn.css : "/local/karte/leaflet.css"; el.prepend(css);
      await new Promise((ok) => { css.onload = css.onerror = ok; setTimeout(ok, 1500); });
      if (tot) return;
      const c = wirt._hass.config, start = ziel ? [ziel.lat, ziel.lon] : [c.latitude, c.longitude];
      karte = L.map(wurzel, { zoomControl: true, attributionControl: true }).setView(start, ziel ? 16 : 13); karte.attributionControl.setPrefix(false);
      if (o.gesetzt) karte.on("click", (ev) => o.gesetzt(ev.latlng.lat, ev.latlng.lng));
      sehen = new ResizeObserver(() => karte.invalidateSize()); sehen.observe(el);
      zeichne();
      let marke = null; const holen = async () => { try { const r = await wirt._hass.callWS({ type: "map_tiles/access_token" }); return r && r.token; } catch (e) { return null; } };
      marke = await holen(); if (tot) return; let osm;
      if (marke) {
        osm = L.tileLayer("/api/map_tiles/raster/{z}/{x}/{y}.png?token={token}", { token: () => encodeURIComponent(marke || ""), maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>-Mitwirkende' }).addTo(karte);
        let zuletzt = Date.now(); osm.on("tileerror", async () => { if (Date.now() - zuletzt < 60000) return; zuletzt = Date.now(); const t = await holen(); if (t) { marke = t; osm.redraw(); } });
      }
      if (ffn) ffn.anhaengen(karte, osm);
    } catch (e) { if (!tot) el.innerHTML = `${KSTIL}<p>Karte nicht verfügbar. Die Adresse zählt trotzdem.</p>`; }
  })();
  return {
    el,
    setze(geo, zeigen) {
      const neu = geo && (!ziel || geo.lat !== ziel.lat || geo.lon !== ziel.lon); ziel = geo || null; zeichne();
      if (karte && neu && (zeigen || !o.gesetzt)) karte.setView([geo.lat, geo.lon], geo.art === "strasse" ? 16 : 17);
    },
    ende() { tot = true; if (sehen) sehen.disconnect(); if (karte) karte.remove(); },
  };
};

// Formular: e = vorhandener Einsatz, vorlage = Angaben für einen neuen
const anlegen = (wirt, e, vorlage) => {
  const { EAF, quelle } = window.EAF_TEIL, { esc, marke, lesen, merken } = EAF, d = quelle.d, v = e || vorlage || {}, bf = wirt.bf, ein = d.einstellungen || {};
  const neuteil = !!d.einstellungen; // Integration ab 0.4
  const planbar = neuteil && (!e || e.plan), plan = (e && e.plan) || null;
  const an = new Set(plan ? plan.einheiten : vorlage ? (vorlage.zuweisungen || []).map((z) => z.e).filter((k) => d.einheiten.some((u) => u.id === k)) : []);
  let wann = plan ? (plan.zeit ? "zeit" : "knopf") : vorlage ? "knopf" : lesen(`eaf-wann-${bf}`, bf ? "knopf" : "jetzt"), ansage = plan ? plan.durchsage : !!ein[bf ? "auto_bf" : "auto_echt"];
  let geo = v.geo || null, suche = 0, takt = null, letzte = v.adresse || "";
  const lokal = (t) => { const x = new Date(t), z = (n) => String(n).padStart(2, "0"); return `${x.getFullYear()}-${z(x.getMonth() + 1)}-${z(x.getDate())}T${z(x.getHours())}:${z(x.getMinutes())}`; };
  const start = plan && plan.zeit ? plan.zeit : Math.ceil((Date.now() + 60000) / 900000) * 900000;
  const feld = (k, t, mehr = "") => `<label>${t}<input data-feld="${k}" maxlength="250" value="${esc(v[k] || "")}"${mehr}></label>`;
  const titel = e ? (plan ? "Geplanten Einsatz bearbeiten" : "Einsatz bearbeiten") : bf ? "Übungseinsatz anlegen" : "Einsatz anlegen";
  const dlg = wirt.form(`${STIL}<h2>${titel}</h2><div class="felder">${feld("stichwort", "Stichwort")}<div data-aao></div>
      <div>${feld("adresse", "Adresse (Straße Nr, PLZ Ort)", ' autocomplete="off"')}<div class="at" data-vorschlaege></div>${neuteil ? '<div data-karte></div><div class="ks"><span data-stand></span></div>' : ""}</div>
      ${feld("objekt", "Objekt")}${feld("beschreibung", "Art")}<label>Text<textarea data-feld="alarmtext" rows="4" maxlength="4000">${esc(v.alarmtext || "")}</textarea></label>
      ${e && !plan ? `<label>Text für externe Kräfte. Beschriftete Meldernamen und Telefonnummern sind schon entfernt.<textarea data-feld="extern" rows="4" maxlength="4000">${esc(e.text_extern ?? e.text_automatisch)}</textarea></label>` : ""}
      ${neuteil ? `<label>Eigener Text für Durchsage und Vorlesen. Leer: Stichwort, Adresse und Text.<textarea data-feld="ansage" rows="2" maxlength="600">${esc(v.ansage || "")}</textarea></label>` : ""}</div>
      ${planbar ? '<h3>Einheiten</h3><div data-einheiten></div><h3>Wann alarmieren?</h3><div class="drei" data-wann></div>' : ""}
      <div class="reihe"><button data-zu>Abbrechen</button><button class="blau" data-ok="1">Speichern</button></div>`,
  async (x, w, dlg2) => {
    if (x.u) { if (an.has(x.u)) an.delete(x.u); else an.add(x.u); malen(); return false; }
    if (x.wann) { wann = x.wann; malen(); return false; }
    if (x.ds) { ansage = !ansage; malen(); return false; }
    if (x.treffer) { waehle(treffer[Number(x.treffer)]); return false; }
    if (x.pin === "weg") { geo = null; karte.setze(null); stand(); return false; }
    if (x.pin === "adresse") { w("adresse").value = letzte = vorschlag.adresse; vorschlag = null; stand(); return false; }
    if (!x.ok) return false;
    const werte = Object.fromEntries([...dlg2.querySelectorAll("[data-feld]")].filter((y) => y.dataset.feld !== "zeit").map((y) => [y.dataset.feld, y.value.trim()]));
    if (!werte.stichwort) { wirt.toast("Bitte ein Stichwort eingeben", true); return false; }
    const ext = werte.extern; delete werte.extern;
    if (ext !== undefined && ext !== (e.text_extern ?? e.text_automatisch).trim()) werte.text_extern = ext;
    if (neuteil && JSON.stringify(geo) !== JSON.stringify((e && e.geo) || null)) werte.geo = geo; // sonst sucht die Integration selbst
    const daten = { aktion: e ? "aendern" : "neu", werte, ...(e ? { einsatz: e.id } : {}) };
    let ok = e ? "Gespeichert" : "Einsatz angelegt";
    if (planbar) {
      daten.einheiten = [...an]; daten.durchsage = ansage; if (!e) daten.bf = bf;
      if (wann !== "jetzt") {
        const t = wann === "zeit" ? new Date(w("zeit").value) : null;
        if (t && !(t > new Date())) { wirt.toast("Bitte eine Uhrzeit in der Zukunft wählen", true); return false; }
        daten.plan = { zeit: t ? t.toISOString() : null }; ok = t ? `Alarm geplant für ${EAF.wann(t.toISOString())}` : "Geplant, Alarm auf Knopfdruck";
      } else if (an.size) ok = "Alarmiert";
      if (!e) merken(`eaf-wann-${bf}`, wann === "zeit" ? "knopf" : wann);
    }
    return !!await wirt.tu("eafuest/einsatz", daten, ok);
  }, true);
  const $ = (s) => dlg.querySelector(s), w = (n) => $(`[data-feld="${n}"]`); let treffer = [], vorschlag = null;

  function malen() {
    if (!planbar) return;
    const g = wirt.gruppen(quelle.d), mehrere = g.length > 1;
    $("[data-einheiten]").innerHTML = g.map(([, t, l, h]) => `${mehrere ? `<p class="leise gr">${t}</p>` : ""}<div class="wahl">${l.map((u) => { const k = u.info || wirt.belegt(quelle.d, u).slice(3); return `<button data-u="${esc(u.id)}" class="${an.has(u.id) ? "an" : ""}" aria-pressed="${an.has(u.id)}">${marke(u.status, true)}<span>${esc(u.name)}${k ? `<small>${esc(k)}</small>` : ""}</span></button>`; }).join("")}</div>${h}`).join("") || `<p class="leise">Noch keine Einheit angelegt. Das geht auch später.</p>`;
    const zeit = w("zeit") ? w("zeit").value : lokal(start);
    $("[data-wann]").innerHTML = [...(plan ? [] : [["jetzt", an.size ? "Sofort" : "Sofort, später zuweisen"]]), ["knopf", "Später auf Knopfdruck"], ["zeit", "Zu fester Zeit"]].map(([k, t]) => `<button data-wann="${k}" class="${wann === k ? "an" : ""}" aria-pressed="${wann === k}">${t}</button>`).join("")
      + (wann === "zeit" ? `<input type="datetime-local" data-feld="zeit" aria-label="Alarmzeit" value="${zeit}" min="${lokal(Date.now())}">` : "")
      + (ein.fehlt ? "" : `<button data-ds="1" class="${ansage ? "an" : ""}" aria-pressed="${ansage}">Durchsage: ${ansage ? "ja" : "nein"}</button>`);
    $("[data-ok]").textContent = plan ? "Speichern" : wann !== "jetzt" ? "Planen" : an.size ? `Jetzt alarmieren (${an.size})` : "Anlegen"; $("[data-ok]").className = !plan && wann === "jetzt" && an.size ? "rot" : "blau";
  }
  malen();
  if (window.EAF_AAO) window.EAF_AAO.feld(dlg);
  if (!neuteil) return;

  /* Adresse und Karte */
  const karte = kartenfeld(wirt, { gesetzt: async (lat, lon) => {
    geo = { lat: Math.round(lat * 1e6) / 1e6, lon: Math.round(lon * 1e6) / 1e6, art: "pin" }; vorschlag = null; suche++; clearTimeout(takt); liste([]); karte.setze(geo); stand();
    const g = geo; let r = null; try { r = await quelle.ruf("eafuest/adresse", { lat: geo.lat, lon: geo.lon }); } catch (x) { return; }
    if (g !== geo || !r.treffer[0]) return; const t = r.treffer[0];
    if (!w("adresse").value.trim()) { w("adresse").value = letzte = t.adresse; } else if (t.adresse !== w("adresse").value.trim()) vorschlag = t; stand();
  } });
  $("[data-karte]").append(karte.el); dlg.addEventListener("close", () => { clearTimeout(takt); suche++; karte.ende(); }); karte.setze(geo, true);
  const ART = { haus: "Adresse gefunden", strasse: "Nur die Straße gefunden, Pin bitte prüfen", ort: "Nur der Ort gefunden, Pin bitte setzen", pin: "Pin von Hand gesetzt" };
  function stand(text) {
    $("[data-stand]").parentElement.innerHTML = `<span data-stand role="status">${esc(text || (geo ? ART[geo.art] : "Auf die Karte tippen setzt den Pin, ziehen verschiebt ihn."))}</span>${vorschlag ? `<button data-pin="adresse">Übernehmen: ${esc(vorschlag.adresse)}</button>` : ""}${geo ? '<button data-pin="weg">Pin entfernen</button>' : ""}`;
  }
  function liste(l) { treffer = l; $("[data-vorschlaege]").innerHTML = l.map((t, i) => `<button data-treffer="${i}">${esc(t.name ? `${t.name}, ${t.adresse}` : t.adresse)}<small>${t.art === "haus" ? "Hausnummer" : t.art === "strasse" ? "Straße" : t.name ? "Objekt" : "Ort"}</small></button>`).join(""); }
  function waehle(t) {
    w("adresse").value = letzte = t.adresse; if (t.name && !w("objekt").value.trim()) w("objekt").value = t.name;
    geo = { lat: t.lat, lon: t.lon, art: t.name || t.art === "haus" ? "haus" : t.art === "strasse" ? "strasse" : "pin" }; vorschlag = null; suche++; clearTimeout(takt); liste([]); karte.setze(geo, true); stand();
  }
  async function finden() {
    const text = w("adresse").value.trim(), n = ++suche; letzte = text; if (text.length < 4) { liste([]); return; }
    let r; try { r = await quelle.ruf("eafuest/adresse", { text }); } catch (x) { if (n === suche) { liste([]); stand(x.message); } return; }
    if (n !== suche) return;
    const l = r.treffer, t = l[0]; if (!l.length) { liste([]); if (!geo || geo.art !== "pin") { geo = null; karte.setze(null); } stand(geo ? null : r.quelle === "keine" ? "Es gibt keine Adressdatei zum Suchen. Pin bitte auf die Karte setzen." : "Adresse nicht gefunden. Pin bitte auf die Karte setzen."); return; }
    // Der beste Treffer steht gleich auf der Karte; einen von Hand gesetzten Pin überschreibt nur ein Antippen.
    if (!geo || geo.art !== "pin") { geo = t.art === "ort" && !t.name ? null : { lat: t.lat, lon: t.lon, art: t.art === "strasse" ? "strasse" : "haus" }; karte.setze(geo || t, true); if (!geo) karte.setze(null); stand(!geo ? ART.ort : !t.sicher && l.filter((x) => x.art === "haus").length > 1 ? "Mehrere Adressen passen. Bitte unten auswählen." : null); }
    liste(l.length === 1 && t.adresse === text ? [] : l.slice(0, 5));
  }
  w("adresse").addEventListener("input", () => { clearTimeout(takt); if (w("adresse").value.trim() === letzte) return; takt = setTimeout(finden, 500); });
  stand(); if (v.adresse && !geo) finden();
};
window.EAF_KARTE = kartenfeld;
window.EAF_ANLEGEN = anlegen;
