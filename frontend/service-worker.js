"use strict";
// PWA do Pergunta aí (gaps #346): cache somente da casca publica
// (telas, estilos, scripts e icones oficiais). Respostas da API,
// telas autenticadas e dados de cliente NUNCA entram no cache:
// qualquer caminho /api/ vai direto para a rede.
const CACHE = "pergunta-ai-shell-v1";
const SHELL = [
  "/app/pergunta.html",
  "/app/companion.html",
  "/app/pergunta.css",
  "/app/pergunta.js",
  "/app/companion.js",
  "/app/manifest.webmanifest",
  "/assets/branding/app/pwa-192.png",
  "/assets/branding/app/pwa-512.png",
  "/assets/branding/app/apple-touch-180.png",
  "/assets/branding/app/favicon-32.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.pathname.startsWith("/api/")) {
    return; // rede direta, sem cache de dado autenticado/cliente
  }
  event.respondWith(
    caches.match(event.request).then(
      (cached) => cached || fetch(event.request)));
});
