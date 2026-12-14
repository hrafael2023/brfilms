/* Service worker do brfilms (para o site poder ser instalado como app, como no Music BR).
   Estratégia: rede primeiro — sempre pega a versão nova; a cópia guardada só é usada sem internet.
   Pôsteres e dados de outros sites (TMDB, IMDb, Plex, fontes) passam direto. */
var VERSAO = "v1";
var CACHE = "brf-app-" + VERSAO;
var BASICO = ["./", "index.html", "catalogo/", "manifest.webmanifest", "assets/logo-pb.svg",
  "assets/icones/icone-192.png", "assets/icones/icone-512.png"];

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(BASICO); }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (nomes) {
    return Promise.all(nomes.filter(function (n) { return n.indexOf("brf-app-") === 0 && n !== CACHE; })
      .map(function (n) { return caches.delete(n); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener("fetch", function (e) {
  var req = e.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  e.respondWith(fetch(req).then(function (resp) {
    if (resp.ok && resp.type === "basic") {
      var copia = resp.clone();
      caches.open(CACHE).then(function (c) { c.put(req, copia); });
    }
    return resp;
  }).catch(function () {
    return caches.match(req, { ignoreSearch: req.mode === "navigate" }).then(function (r) {
      return r || caches.match("index.html");
    });
  }));
});
