// ຂາຍຕອນບໍ່ມີເນັດ: ເກັບສິນຄ້າ/ລູກຄ້າ/ບິນໄວ້ໃນເຄື່ອງ (IndexedDB) ແລ້ວສົ່ງບິນຂຶ້ນເອງເມື່ອມີເນັດ
const Offline = (() => {
  const CACHE = 'pos-v1';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  let off = false, needLogin = false, sending = false, pending = [], data = null;

  // ─── IndexedDB ───
  const db = new Promise((ok, no) => {
    const r = indexedDB.open('pos-offline', 1);
    r.onupgradeneeded = () => { r.result.createObjectStore('kv'); r.result.createObjectStore('bills', { keyPath: 'uid' }); };
    r.onsuccess = () => ok(r.result);
    r.onerror = () => no(r.error);
  });
  // ສຳເລັດເມື່ອ transaction ບັນທຶກລົງເຄື່ອງແລ້ວເທົ່ານັ້ນ
  const run = async (store, mode, fn) => {
    const d = await db;
    return new Promise((ok, no) => {
      const t = d.transaction(store, mode), r = fn(t.objectStore(store));
      t.oncomplete = () => ok(r && r.result);
      t.onerror = t.onabort = () => no(t.error);
    });
  };
  const loadBills = async () => {
    pending = (await run('bills', 'readonly', s => s.getAll())).sort((a, b) => a.payload.sold_at - b.payload.sold_at);
    draw();
  };

  // ─── ຕິດຕໍ່ server. ຄືນ null ຖ້າຕິດຕໍ່ບໍ່ໄດ້ ───
  async function call(url, opt = {}, ms = 6000) {
    try {
      const r = await fetch(url, { ...opt, signal: AbortSignal.timeout(ms) });
      if (r.status >= 500) throw new Error('server ' + r.status);
      off = false;
      needLogin = r.redirected && new URL(r.url).pathname.startsWith('/login');
      return needLogin ? null : r;
    } catch (e) {
      off = true;
      return null;
    } finally { draw(); }
  }

  // ─── ຂໍ້ມູນສິນຄ້າ ແລະ ລູກຄ້າ ───
  async function local(url) {
    data = data || await run('kv', 'readonly', s => s.get('data'));
    if (!data) return [];
    const u = new URL(url, location.origin), q = (u.searchParams.get('q') || '').trim().toLowerCase();
    const has = (...f) => f.some(v => String(v || '').toLowerCase().includes(q));
    if (u.pathname.endsWith('/customer-lookup')) return data.customers.filter(c => has(c.name, c.phone)).slice(0, 10);
    if (u.pathname.endsWith('/suggestions')) {
      const ids = data[u.searchParams.get('mode') === 'recent' ? 'recent' : 'popular'];
      return ids.map(id => data.products.find(p => p.id === id)).filter(Boolean);
    }
    const cat = +u.searchParams.get('cat');
    return data.products.filter(p => (!cat || p.cat === cat) && has(p.name, p.code)).slice(0, cat ? 200 : 20);
  }
  // ໃຊ້ແທນ fetch(url).then(r => r.json()) ໃນໜ້າຂາຍ
  async function get(url) {
    const r = off ? null : await call(url, {}, 4000);
    return r && r.ok ? r.json() : local(url);
  }

  async function keepPage() {
    const r = await call('/pos/offline-data', {}, 30000);
    if (!r || !r.ok) return;
    const fresh = await r.json();
    if (pending.length) return;                      // stock ໃນ server ຍັງບໍ່ລວມບິນທີ່ລໍສົ່ງ
    data = fresh;
    await run('kv', 'readwrite', s => s.put(data, 'data'));
    const cache = await caches.open(CACHE);
    const keep = async (url, again) => {
      try {
        if (again || !await cache.match(url)) {
          const res = await fetch(url);
          if (!res.ok || res.redirected) return;
          await cache.put(url, res);
        }
        // ໄຟລ໌ຕົວໜັງສື ແລະ ໄອຄອນ ທີ່ CSS ອ້າງເຖິງ
        if (/css/.test(url)) {
          const css = await (await cache.match(url)).text();
          for (const [, f] of css.matchAll(/url\(["']?([^"')]+woff2[^"')]*)["']?\)/g)) await keep(new URL(f, url).href);
        }
      } catch (e) { /* ລອງໃໝ່ເທື່ອໜ້າ */ }
    };
    await keep('/pos/', true);
    await keep('/pos/receipt/offline', true);
    const page = await (await cache.match('/pos/receipt/offline'))?.text() || '';
    const links = [...new DOMParser().parseFromString(page, 'text/html').querySelectorAll('link[rel=stylesheet],script[src]')].map(e => e.getAttribute('href') || e.getAttribute('src'));
    const used = performance.getEntriesByType('resource').map(e => e.name).filter(u => /\/static\/|cdn\.jsdelivr|cdn\.socket|unpkg|fonts\.g/.test(u));
    const qrs = [...document.querySelectorAll('.qr-img')].map(i => i.src);
    for (const u of new Set([...links, ...used, ...qrs].map(u => new URL(u, location.origin).href))) await keep(u);
    for (const p of data.products) if (p.image) await keep(`${location.origin}/static/uploads/products/${p.image}`);
    await run('kv', 'readwrite', s => s.put(Date.now(), 'ready'));
  }

  // ─── ຂາຍ ───
  function nextNo(t) {
    const p = n => String(n).padStart(2, '0'), day = p(t.getDate()) + p(t.getMonth() + 1) + t.getFullYear();
    const last = JSON.parse(localStorage.getItem('offlineNo') || '{}');
    const n = last.day === day ? last.n + 1 : 1;
    localStorage.setItem('offlineNo', JSON.stringify({ day, n }));
    return `F${day}${String(n).padStart(4, '0')}`;
  }
  const headers = { 'Content-Type': 'application/json' };

  // payload ຄືທີ່ສົ່ງໃຫ້ /pos/sale, view = ຂໍ້ມູນສຳລັບພິມ {items, customer, total, change}
  async function sale(payload, view) {
    const now = new Date();
    payload = { ...payload, uid: crypto.randomUUID(), sold_at: now.getTime() };
    if (!off) {
      const r = await call('/pos/sale', { method: 'POST', headers, body: JSON.stringify(payload) }, 12000);
      if (r) return r.json();
    }
    payload.offline_no = nextNo(now);
    data = data || await run('kv', 'readonly', s => s.get('data'));
    await run('bills', 'readwrite', s => s.put({ uid: payload.uid, payload, view, error: '' }));
    if (data) {
      for (const i of payload.items) {
        const p = data.products.find(x => x.id === i.product_id);
        if (!p) continue;
        // ຄືກັບ stock.py: ສິນຄ້າທີ່ຜູກສະຕັອກ ຕັດຈາກສິນຄ້າຫຼັກ
        const base = data.products.find(x => x.id === p.base_id) || p, per = base.unit === 'ໂຕນ' ? 20 : 1;
        base.stock_qty = Math.max(0, base.stock_qty - i.qty * per * (base === p ? 1 : p.pack_qty));
        for (const v of data.products) if (v.base_id === base.id) v.stock_qty = base.stock_qty / v.pack_qty;
      }
      await run('kv', 'readwrite', s => s.put(data, 'data'));
    }
    await loadBills();
    return { offline: true, uid: payload.uid, sale_no: payload.offline_no, change_amount: view.change };
  }

  async function receipt(uid) {
    const b = uid && await run('bills', 'readonly', s => s.get(uid));
    if (!b) return null;
    const d = data || await run('kv', 'readonly', s => s.get('data')) || { products: [], customers: [] };
    const t = new Date(b.payload.sold_at), p = n => String(n).padStart(2, '0');
    return {
      sale_no: b.payload.offline_no,
      time: `${p(t.getDate())}/${p(t.getMonth() + 1)}/${t.getFullYear()} ${p(t.getHours())}:${p(t.getMinutes())}`,
      customer: d.customers.find(c => c.id === +b.payload.customer_id) || null,
      items: b.view.items.map(i => ({ ...i, code: (d.products.find(x => x.id === i.id) || {}).code || '' })),
      total: b.view.total, change: b.view.change, discount: b.payload.discount || 0, transfer_part: b.payload.transfer_part || 0,
      payment_type: b.payload.payment_type, note: b.payload.note,
      currency: b.payload.currency, rate: b.payload.rate,
    };
  }

  // ─── ສົ່ງບິນຄ້າງ: ເທື່ອລະໃບ ຕາມລຳດັບເວລາຂາຍ, ແຖບດຽວເທົ່ານັ້ນ ───
  const sync = () => navigator.locks.request('pos-sync', { ifAvailable: true }, async lock => {
    if (!lock) return;
    await loadBills();
    if (!pending.length) { if (off || needLogin) await call('/pos/ping'); return; }
    sending = true;
    for (const b of [...pending]) {
      const r = await call('/pos/sale', { method: 'POST', headers, body: JSON.stringify(b.payload) }, 20000);
      if (!r) break;
      const res = await r.json().catch(() => ({ error: 'server ຕອບຜິດປົກກະຕິ' }));
      if (r.ok && res.sale_id) await run('bills', 'readwrite', s => s.delete(b.uid));
      else await run('bills', 'readwrite', s => s.put({ ...b, error: res.error || 'ສົ່ງບໍ່ຜ່ານ' }));
    }
    sending = false;
    await loadBills();
    if (!pending.length && document.getElementById('posColCart')) keepPage();
  });

  // ─── ແຖບສະຖານະ ───
  function draw() {
    const bar = document.getElementById('offBar');
    if (!bar) return;
    const n = pending.length, bad = pending.filter(b => b.error).length;
    const text = off ? 'ບໍ່ມີເນັດ' + (n ? ` · ${n} ບິນລໍສົ່ງ` : '')
      : needLogin ? (n ? `login ເພື່ອສົ່ງ ${n} ບິນ` : 'ກະລຸນາ login ໃໝ່')
      : sending && n ? `ກຳລັງສົ່ງ ${n} ບິນ…`
      : bad ? `${bad} ບິນສົ່ງບໍ່ຜ່ານ` : n ? `${n} ບິນລໍສົ່ງ` : '';
    bar.hidden = !text;
    bar.className = 'off-bar ' + (bad && !off || needLogin ? 'is-bad' : '');
    bar.querySelector('span').textContent = text;
    const list = document.getElementById('offList');
    if (list) list.innerHTML = pending.map(b => `<li>
      <span><b>${esc(b.payload.offline_no)}</b><br><small class="text-muted">${new Date(b.payload.sold_at).toLocaleString('en-GB').slice(0, 17)} · ${{ cash: 'ເງິນສົດ', transfer: 'ໂອນເງິນ', mixed: 'ສົດ + ໂອນ' }[b.payload.payment_type] || 'ຈັດສົ່ງ'}</small>
      ${b.error ? `<br><small class="text-danger">${esc(b.error)}</small>` : ''}</span>
      <span class="text-end"><b>${b.view.total.toLocaleString('en')}</b><br><a href="/pos/receipt/offline#${b.uid}" target="_blank">ພິມ</a></span></li>`).join('')
      || '<li class="text-muted">ບໍ່ມີບິນຄ້າງ</li>';
  }

  if (document.getElementById('offBar')) {
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
    addEventListener('online', sync);
    addEventListener('offline', () => { off = true; draw(); });
    setInterval(() => { if (off || needLogin || pending.length) sync(); }, 15000);
    addEventListener('load', async () => {
      await sync();
      if (!pending.length && document.getElementById('posColCart')) keepPage();
    });
  }
  return { get, sale, receipt, sync, get pending() { return pending.length; } };
})();
