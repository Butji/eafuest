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
