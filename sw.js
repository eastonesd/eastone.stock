/*
 * 東石診股前台已搬到 eastone.com/stock/。
 * 這支 Service Worker 只做一件事：清掉舊的快取並註銷自己，讓已安裝的舊 APP 正常跳到新網址。
 * 本 repo 只保留基金淨值資料（data/funds/）與每日排程。
 */
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) await caches.delete(k);
    await self.registration.unregister();
    for (const c of await self.clients.matchAll({ type: "window" })) c.navigate(c.url);
  })());
});
