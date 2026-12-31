// Service Worker der externen EAFüSt-Seite: zeigt Benachrichtigungen, auch wenn die Seite geschlossen ist.
// Er holt und speichert nichts. Was er anzeigt, kommt verschlüsselt von der EAFüSt.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("push", (ev) => {
  let d = {};
  try { d = ev.data ? ev.data.json() : {}; } catch (e) { /* ohne Inhalt trotzdem melden */ }
  ev.waitUntil((async () => {
    // Die ältere Meldung zum selben Einsatz weicht der neuen, damit jede Wiederholung wieder Ton gibt.
    try { for (const n of await self.registration.getNotifications()) if (d.e && n.data && n.data.e === d.e) n.close(); } catch (e) { /* nicht in jedem Browser */ }
    await self.registration.showNotification(d.t || "EAFüSt", {
      body: d.b || "Bitte die Seite öffnen.", tag: d.k || "eafuest", renotify: true, requireInteraction: true,
      icon: "/eafuest-datei/symbol.png", vibrate: [400, 150, 400, 150, 400], data: { e: d.e || null },
    });
  })());
});

// Antippen öffnet die Seite der Einheit oder holt sie nach vorn.
self.addEventListener("notificationclick", (ev) => {
  ev.notification.close();
  ev.waitUntil((async () => {
    const ziel = self.registration.scope;
    for (const c of await self.clients.matchAll({ type: "window", includeUncontrolled: true })) if (c.url.startsWith(ziel) && "focus" in c) return c.focus();
    return self.clients.openWindow(ziel);
  })());
});
