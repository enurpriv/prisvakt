// Enkel tjenestearbeider: gjør at siden kan installeres som app, og henter alltid siste versjon fra nettet.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("fetch", e => e.respondWith(fetch(e.request)));
