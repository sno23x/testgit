// Service worker: ເປີດໜ້າຂາຍ ແລະ ໃບບິນໄດ້ຕອນບໍ່ມີເນັດ. ຂໍ້ມູນບິນ ແລະ ສິນຄ້າຢູ່ໃນ offline.js
const CACHE = 'pos-v1';
const PAGES = ['/pos/', '/pos/receipt/offline'];
const CDN = ['cdn.jsdelivr.net', 'cdn.socket.io', 'unpkg.com', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())
));

const NO_NET = `<!DOCTYPE html><html lang="lo"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ບໍ່ມີເນັດ</title><body style="font-family:'Noto Sans Lao',sans-serif;display:grid;place-items:center;min-height:90vh;margin:0;padding:1rem;text-align:center">
<div><h2>ບໍ່ມີເນັດ</h2><p>ໜ້ານີ້ຕ້ອງໃຊ້ເນັດ. ໜ້າຂາຍຍັງໃຊ້ໄດ້ປົກກະຕິ.</p>
<p><a href="/pos/" style="display:inline-block;padding:.7rem 1.4rem;border-radius:8px;background:#05805a;color:#fff;text-decoration:none">ໄປໜ້າຂາຍ</a></p></div>`;

// ລໍເນັດບໍ່ເກີນ ms ຖ້າມີສຳເນົາໃນເຄື່ອງແລ້ວ
async function netFirst(req, key, ms) {
  const cache = await caches.open(CACHE);
  const net = fetch(req).then(r => {
    if (r.type === 'opaqueredirect') cache.delete(key);        // ຖືກສົ່ງໄປໜ້າ login
    else if (r.ok) cache.put(key, r.clone());
    else if (r.status >= 500) throw new Error('server ' + r.status);
    return r;
  });
  const old = await cache.match(key);
  if (!old) return net;
  return Promise.race([net, new Promise((_, no) => setTimeout(no, ms))]).catch(() => old);
}

self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET') return;
  const own = url.origin === location.origin;

  if (req.mode === 'navigate') {
    if (own && url.pathname === '/logout') e.waitUntil(caches.open(CACHE).then(c => Promise.all(PAGES.map(p => c.delete(p)))));
    const page = own && PAGES.includes(url.pathname);
    e.respondWith((page ? netFirst(req, url.pathname, 4000) : fetch(req))
      .catch(() => new Response(NO_NET, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })));
  } else if (own && /^\/static\/(css|js)\//.test(url.pathname)) {
    e.respondWith(netFirst(req, url.href, 4000));               // ໃຫ້ໄດ້ code ໃໝ່ສະເໝີເວລາມີເນັດ
  } else if (CDN.includes(url.host) || (own && url.pathname.startsWith('/static/'))) {
    e.respondWith(caches.match(url.href).then(hit => hit || fetch(req)));
  }
});
