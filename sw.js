/* 자이로 구슬 미로 — 서비스 워커
 * GitHub Pages 서브경로(/gyro-marble-maze/)에서도 동작하도록 모든 경로는 상대 경로 './' 기준.
 * HTML 은 네트워크 우선(최신 버전 반영 + 캐시 갱신, 오프라인 시 캐시 폴백),
 * 나머지 정적 자산은 스테일-와일-리밸리데이트.
 */
'use strict';

var CACHE = 'gyro-marble-maze-v1';

var PRECACHE = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      return cache.addAll(PRECACHE);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (key) {
        if (key !== CACHE) return caches.delete(key);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;

  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  var isHTML = req.mode === 'navigate' ||
    (req.headers.get('accept') || '').indexOf('text/html') !== -1 ||
    /\.html?$/i.test(url.pathname) ||
    url.pathname.slice(-1) === '/';

  if (isHTML) {
    /* 네트워크 우선: 온라인이면 최신 HTML 을 받아 캐시를 갱신하고, 실패하면 캐시 폴백 */
    event.respondWith(
      fetch(req).then(function (res) {
        if (res && res.ok) {
          var copy = res.clone();
          caches.open(CACHE).then(function (cache) { cache.put(req, copy); });
        }
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) {
          return hit || caches.match('./index.html') || caches.match('./');
        });
      })
    );
    return;
  }

  /* 그 외 정적 자산: 스테일-와일-리밸리데이트 */
  event.respondWith(
    caches.match(req).then(function (hit) {
      var fresh = fetch(req).then(function (res) {
        if (res && res.ok) {
          var copy = res.clone();
          caches.open(CACHE).then(function (cache) { cache.put(req, copy); });
        }
        return res;
      }).catch(function () {
        return hit || Response.error();
      });
      return hit || fresh;
    })
  );
});
