// Blocks on GitHub Pages: keeps the app's own files so it opens with no connection.
// Network first, so a new version arrives on the next open with a connection. If the
// connection is down or the site is gone (404 and the like), the saved copy is used.
const CACHE = 'blocks-v1';
const FILES = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png'];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('blocks-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const fromCache = () => caches.match(e.request, {ignoreSearch: true}).then(r => r || (e.request.mode === 'navigate' ? caches.match('./') : undefined));
  e.respondWith(
    fetch(e.request).then(r => {
      if (!r.ok) return fromCache().then(c => c || r);
      const copy = r.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy));
      return r;
    }).catch(() => fromCache().then(c => c || Response.error()))
  );
});
