// AAO-Hinweise der EAFüSt (FF Naila) – erstellt von Claude. Code: quelle/aao.js in Butji/eafuest.
// Die AAO-Daten der Leitstelle gehören nicht ins öffentliche Repository, sie stehen nur in der Ressource in Home Assistant.
(() => {
  const D = /*__AAO__*/;
  if (!D) return;
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const norm = (t) => String(t || "").toLowerCase().replace(/ß/g, "ss").replace(/\s*\/\s*/g, "/").replace(/\s+/g, " ").trim();
  const L = D.eintraege.map((e, i) => {
    const x = { ...e, i }; for (const k of ["k", "a", "b", "f", "m", "v", "r"]) x[k] = e[k] === undefined ? [] : D.listen[e[k]];
    x.n = norm(e.w); x.rang = e.s === "THL Unwetter" ? 0 : e.s === "THL 1" ? 1 : 2; return x;
  });
  L.forEach((x) => { const y = x.q === undefined ? x : L[x.q]; x.alles = norm([x.w, x.s, x.t, y.t, ...y.k, ...y.a].filter(Boolean).join(" ")); });
  const kurz = (w) => w.replace(/ \/ /g, "/");
  // Mit Art muss beides passen, ohne Art zählt der Name, zuerst Unwetter und THL 1.
  const finde = (wort, art) => { const n = norm(wort), a = norm(art), l = L.filter((x) => x.n === n && (!a || norm(x.s) === a)); return l.sort((x, y) => x.rang - y.rang || x.i - y.i)[0] || null; };
  function suche(text) {
    const n = norm(text), t = n.split(/[\s/,()]+/).filter(Boolean);
    if (!t.length) return L.filter((x) => x.rang < 2).sort((x, y) => x.rang - y.rang || x.i - y.i);
    const guete = (x) => (x.n.startsWith(n) ? 0 : t.every((w) => x.n.includes(w)) ? 1 : t.every((w) => `${x.n} ${norm(x.s)}`.includes(w)) ? 2 : t.every((w) => x.alles.includes(w)) ? 3 : 9);
    return L.map((x) => [guete(x), x]).filter((x) => x[0] < 9).sort((a, b) => a[0] - b[0] || a[1].rang - b[1].rang || a[1].i - b[1].i).map((x) => x[1]).slice(0, 40);
  }
  const STIL = `<style>
    .aao { border-radius: 16px; background: var(--eaf-feld); padding: 12px 16px; margin: 10px 0; color: var(--eaf-text); font-size: 15px; line-height: 1.4; }
    .aao p { margin: 0 0 8px; } .aao .leise { font-size: 13px; } .aao .teil { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 10px; } .aao .teil b { padding: 5px 11px; border-radius: 12px; background: color-mix(in srgb, var(--blau) 26%, transparent); font-weight: 600; } .aao .teil b.mehr { background: color-mix(in srgb, var(--gelb) 34%, transparent); }
    .aao dl { display: grid; grid-template-columns: max-content 1fr; gap: 3px 12px; margin: 0 0 8px; } .aao dt { color: var(--eaf-leise); } .aao dd { margin: 0; overflow-wrap: anywhere; }
    .aaol { max-height: 268px; overflow: auto; border-radius: 16px; background: var(--eaf-feld); margin: 6px 0 0; } .aaol button { display: flex; width: 100%; gap: 10px; justify-content: space-between; align-items: center; text-align: left; border-radius: 0; background: none; min-height: 46px; padding: 8px 16px; border-bottom: 1px solid color-mix(in srgb, var(--eaf-text) 10%, transparent); } .aaol button small { color: var(--eaf-leise); white-space: nowrap; font-size: 13px; }
    .aaol p { margin: 0; padding: 12px 16px; } .aaow { margin: 0 0 10px; }
    @media (max-width: 520px) { .aao dl { grid-template-columns: 1fr; } .aao dd { margin-bottom: 5px; } }
  </style>`;
  const mittel = (x) => `<div class="teil">${x.k.map((t) => `<b>${esc(t)}</b>`).join("")}${x.a.map((t) => `<b class="mehr">+ ${esc(t)}</b>`).join("")}</div>
    <dl>${[["Nur auf der Autobahn", x.b], ["Module", x.m], ["Führung", x.f], ["Verständigen", x.v], ["Rettungsdienst", x.r]].filter((z) => z[1].length).map(([a, b]) => `<dt>${a}</dt><dd>${esc(b.join(", "))}</dd>`).join("")}</dl>`;
  function block(x) {
    if (!x) return "";
    const y = x.q === undefined ? null : L[x.q];
    return `${STIL}<div class="aao"><p><b>Laut AAO: ${esc(x.s)}, ${esc(kurz(x.w))}</b>${x.t ? `<br>${esc(x.t)}` : ""}</p>
      ${y ? `<p>Hier gibt die AAO keine Kräfte vor (nur für die Mangelverwaltung bei Unwetter).<br>Zum Vergleich im Tagesbetrieb: <b>${esc(y.s)}, ${esc(kurz(y.w))}</b></p>${mittel(y)}` : mittel(x)}
      ${x.r.length ? "<p><b>Rettungsdienst und weitere Kräfte alarmiert nur die Leitstelle,</b> nicht die EAFüSt.</p>" : ""}
      <p class="leise">${esc(D.titel)}, Version ${esc(D.version)}, Stand ${esc(D.stand)}, Seite ${x.p}${y ? ` und ${y.p}` : ""}</p></div>`;
  }
  // Auswahl unter dem Feld „Stichwort“; freier Text bleibt möglich.
  function feld(dlg) {
    const ein = dlg.querySelector('[data-feld="stichwort"]'), art = dlg.querySelector('[data-feld="beschreibung"]'), ort = dlg.querySelector("[data-aao]"); if (!ein || !art || !ort) return;
    let x = finde(ein.value, art.value), gesetzt = "";
    const malen = () => {
      if (x) { ort.innerHTML = `${block(x)}<button data-neu class="aaow">Anderes Stichwort</button>`; return; }
      const l = suche(ein.value);
      ort.innerHTML = `${STIL}<div class="aaol">${l.map((e) => `<button data-i="${e.i}"><span>${esc(kurz(e.w))}</span><small>${esc(e.s)}</small></button>`).join("") || '<p class="leise">Kein AAO-Stichwort gefunden. Eigener Text ist möglich.</p>'}</div>`;
    };
    ein.setAttribute("autocomplete", "off"); ein.placeholder = "Suchen oder eigener Text, z. B. Keller, Baum, Öl";
    ein.addEventListener("input", () => { if (gesetzt && art.value === gesetzt) art.value = ""; gesetzt = ""; x = null; malen(); });
    art.addEventListener("change", () => { x = finde(ein.value, art.value); malen(); });
    ort.addEventListener("click", (ev) => {
      ev.stopPropagation(); const b = ev.target.closest("button"); if (!b) return;
      if (b.dataset.neu !== undefined) { x = null; ein.value = ""; if (gesetzt && art.value === gesetzt) art.value = ""; gesetzt = ""; malen(); ein.focus(); return; }
      x = L[Number(b.dataset.i)]; ein.value = kurz(x.w); art.value = gesetzt = x.s; malen(); ein.blur();
    });
    malen();
  }
  window.EAF_AAO = { finde, suche, feld, block: (e) => block(finde(e.stichwort, e.beschreibung)) };
})();
