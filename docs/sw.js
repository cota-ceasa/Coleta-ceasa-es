const CACHE_NAME = 'cotacao-campo-v115';

// Arquivos do próprio app (mesma origem): falha em qualquer um cancela a instalação
const LOCAL = [
  './',
  './index.html',
  './util.js',
  './grafico.js',
  './firebase-config.js',
  './auth.js',
  './anual.js',
  './comparar.js',
  './unir.js',
  './app.js',
  './voz.js',
  './tour.js',
  './banners.js',
  './anuncios.js',
  './manifest.json',
  './dados.json',
  './icon-192.png',
  './icon-512.png'
];

// CDNs: guardados um a um (respostas "opaque" quebram o addAll)
const CDN = [
  'https://cdn.tailwindcss.com',
  'https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css'
];

const CDN_HOSTS = ['cdn.tailwindcss.com', 'cdnjs.cloudflare.com', 'www.gstatic.com'];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await cache.addAll(LOCAL);
    await Promise.allSettled(CDN.map(async (url) => {
      const resp = await fetch(new Request(url, { mode: 'no-cors' }));
      await cache.put(url, resp);
    }));
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const nomes = await caches.keys();
    await Promise.all(nomes.filter(n => n !== CACHE_NAME).map(n => caches.delete(n)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Arquivos do próprio app (página, código e cotações): rede primeiro, para cada atualização
  // aparecer já na primeira abertura; sem internet (ou rede lenta, > 5 s) usa o último salvo
  if (url.origin === self.location.origin) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      try {
        const resp = await Promise.race([
          fetch(req, { cache: 'no-cache' }),
          new Promise((_, falha) => setTimeout(() => falha(new Error('lento')), 5000))
        ]);
        if (resp.ok) cache.put(req, resp.clone());
        return resp;
      } catch {
        return (await cache.match(req, { ignoreSearch: true }))
          || (req.mode === 'navigate' ? cache.match('./index.html') : Response.error());
      }
    })());
    return;
  }

  // Outros sites: só os CDNs de estilo, ícones e do SDK do Firebase passam pelo cache.
  // O resto (login e banco do Firebase, por exemplo) vai direto para a rede, sem cache.
  if (!CDN_HOSTS.includes(url.hostname)) return;

  // CDNs: cache primeiro e atualização em segundo plano
  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    const guardado = await cache.match(req, { ignoreSearch: true });
    const rede = fetch(req).then((resp) => {
      if (resp && (resp.ok || resp.type === 'opaque')) cache.put(req, resp.clone());
      return resp;
    }).catch(() => null);
    return guardado || (await rede) || (req.mode === 'navigate' ? cache.match('./index.html') : Response.error());
  })());
});
