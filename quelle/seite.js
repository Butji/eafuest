// Externe Seite der EAFüSt. Läuft ohne Home-Assistant-Anmeldung.
(() => {
  "use strict";
  const link = location.pathname.split("/").filter(Boolean)[1] || "", $ = (i) => document.getElementById(i);
  let liste = null, summe = null, stand = 0, weg = false, takt = null;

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

  function uebernehmen(d) {
    stand = Date.now(); weg = false;
    if (!d.unveraendert) {
      summe = d.summe;
      liste = liste || new EAF.Liste({
        wurzel: $("einsaetze"), schluessel: "eaf-" + link.slice(0, 8), oben, erinnern: true, hilfe: HILFE.extern,
        bildUrl: async (pfad, groesse) => `/api/eafuest/${encodeURIComponent(link)}/bild/${pfad}/${groesse}`,
        bildSenden: async (x) => { try { uebernehmen(await ruf(`bild/${x.einsatz}?${new URLSearchParams({ zeit: x.zeit, kennung: x.kennung })}`, x.blob)); } catch (e) { if (e.anmelden) anmeldung("Bitte neu anmelden, deine Bilder werden danach übertragen."); throw e; } },
        bildWeg: async (einsatz, bild) => uebernehmen(await ruf("bild_loeschen", { einsatz, bild })),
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
    try { await ruf("anmelden", { passwort: $("passwort").value }); $("passwort").value = ""; summe = null; zeige("lade"); starten(); if (liste) { liste.ausgang.los(); liste.bilder.los(); } }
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
  $("hilfe").innerHTML = HILFE.anmelden;
  starten();
})();
