/* Smart Scan Service Worker - App Shell & Static Caching */
const CACHE_NAME = 'smart-scan-v3';
const STATIC_ASSETS = [
    '/static/css/style.css?v=4.1',
    '/static/js/lucide.min.js',
    '/static/img/logo.png',
    '/static/img/logo-badge.png',
    '/static/img/favicon-32.png',
    '/static/img/favicon-64.png',
    '/static/manifest.webmanifest'
];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => cache.addAll(STATIC_ASSETS))
            .catch(() => {})
    );
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(
                keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
            )
        )
    );
    self.clients.claim();
});

self.addEventListener('fetch', (event) => {
    if (event.request.method !== 'GET') return;

    const url = new URL(event.request.url);
    if (url.origin !== self.location.origin) return;

    // Cache-first only for static assets; network-only for HTML/API/auth routes
    if (url.pathname.startsWith('/static/')) {
        event.respondWith(
            caches.match(event.request).then((cached) => {
                if (cached) return cached;
                return fetch(event.request).then((resp) => {
                    if (resp && resp.status === 200) {
                        const clone = resp.clone();
                        caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
                    }
                    return resp;
                });
            })
        );
    }
});
