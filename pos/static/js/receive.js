// ຮັບເງິນຈາກບິນຈັດສົ່ງ. ຕ້ອງມີເນັດ ເພາະຍອດຄ້າງຕ້ອງເປັນອັນລ່າສຸດຈາກ server
let receivedAny = false;
const openReceive = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const money = (v, thb) => (thb ? '฿' : '') + Number(v).toLocaleString('en', { minimumFractionDigits: thb ? 2 : 0, maximumFractionDigits: thb ? 2 : 0 }) + (thb ? '' : ' ₭');
  const NO_NET = 'ຕິດຕໍ່ server ບໍ່ໄດ້. ການຮັບເງິນຈັດສົ່ງຕ້ອງມີເນັດ.';
  let bills = [], bill = null, busy = false;

  function show(view, error = '') {
    for (const v of ['rcListView', 'rcPayView', 'rcDone']) $(v).hidden = v !== view;
    $('rcError').textContent = error;
  }

  function drawList() {
    const q = $('rcSearch').value.trim().toLowerCase();
    const found = bills.filter(b => [b.no, b.name, b.phone, b.code].some(v => v.toLowerCase().includes(q)));
    $('rcList').innerHTML = found.map(b => `<button type="button" class="rc-row" data-id="${b.id}">
      <span><b>${esc(b.name)}</b><small>${esc(b.no)} · ${b.date}${b.days ? ` · ${b.days} ວັນ` : ''}${b.phone ? ' · ' + esc(b.phone) : ''}</small></span>
      <strong class="num">${money(b.left, b.thb)}</strong></button>`).join('')
      || `<p class="text-muted text-center py-3 mb-0">${bills.length ? 'ບໍ່ພົບບິນນີ້' : 'ບໍ່ມີບິນຄ້າງຊຳລະ'}</p>`;
  }

  function choose(id) {
    bill = bills.find(b => b.id === id);
    if (!bill) { show('rcListView', 'ບິນນີ້ຈ່າຍຄົບແລ້ວ'); return; }
    $('rcBill').innerHTML = `<b>${esc(bill.name)}</b><br><span class="text-muted">${esc(bill.no)} · ${bill.date}</span>
      <div class="d-flex justify-content-between align-items-baseline mt-2"><span>ຍັງຄ້າງ</span><strong class="fs-4 num">${money(bill.left, bill.thb)}</strong></div>
      ${bill.left < bill.total ? `<div class="d-flex justify-content-between text-muted"><span>ຍອດບິນ</span><span class="num">${money(bill.total, bill.thb)}</span></div>` : ''}`;
    $('rcCur').textContent = bill.thb ? 'ບາດ' : 'ກີບ';
    $('rcAmount').step = bill.thb ? '0.01' : '1';
    $('rcAmount').value = bill.left;
    $('rcNote').value = '';
    hint();
    show('rcPayView');
    $('rcAmount').select();
  }

  function hint() {
    const diff = (parseFloat($('rcAmount').value) || 0) - bill.left;
    $('rcHint').className = 'mt-1 fw-semibold ' + (diff > 0 ? 'text-success' : 'text-danger');
    $('rcHint').textContent = Math.abs(diff) < 0.005 ? '' : (diff > 0 ? 'ທອນ ' : 'ຈະຍັງຄ້າງ ') + money(Math.abs(diff), bill.thb);
  }

  async function pay(method) {
    const amount = parseFloat($('rcAmount').value);
    if (busy || !(amount > 0)) { if (!busy) $('rcError').textContent = 'ກະລຸນາໃສ່ຈຳນວນເງິນ'; return; }
    busy = true;
    $('rcError').textContent = '';
    for (const b of $('rcPayView').querySelectorAll('button')) b.disabled = true;
    try {
      const res = await fetch(`/debts/${bill.id}/pay`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ amount, method, note: $('rcNote').value }),
      });
      if (res.redirected) { location.href = '/login'; return; }
      const r = await res.json();
      if (!r.ok) { $('rcError').textContent = r.error; return; }
      receivedAny = true;
      const change = amount - bill.left;
      $('rcDone').innerHTML = `<i class="bi bi-check-circle text-success" style="font-size:3rem;"></i>
        <div class="fs-4 fw-bold num mt-2">${money(r.paid, bill.thb)}</div>
        <div>${method === 'cash' ? 'ຮັບເງິນສົດແລ້ວ' : 'ຮັບເງິນໂອນແລ້ວ'} · ${esc(bill.name)}</div>
        ${method === 'cash' && change > 0.005 ? `<div class="fs-5 fw-bold mt-2">ທອນ ${money(change, bill.thb)}</div>` : ''}
        <div class="mt-1 fw-semibold ${r.left > 0 ? 'text-danger' : 'text-success'}">${r.left > 0 ? 'ຍັງຄ້າງ ' + money(r.left, bill.thb) : 'ບິນນີ້ຈ່າຍຄົບແລ້ວ'}</div>
        <div class="d-flex gap-2 justify-content-center mt-4">
          <a class="btn btn-outline-secondary" href="/pos/receipt/${bill.id}${bill.thb ? '?currency=THB' : ''}" target="_blank"><i class="bi bi-printer me-1"></i>ພິມໃບບິນ</a>
          <button type="button" class="btn btn-success" data-bs-dismiss="modal">ສຳເລັດ</button>
        </div>`;
      show('rcDone');
    } catch (e) {
      $('rcError').textContent = NO_NET + ' ກ່ອນກົດອີກ ໃຫ້ກວດໃນໜ້າໜີ້ສິນວ່າບັນທຶກແລ້ວບໍ່.';
    } finally {
      busy = false;
      for (const b of $('rcPayView').querySelectorAll('button')) b.disabled = false;
    }
  }

  $('rcSearch').addEventListener('input', drawList);
  $('rcList').addEventListener('click', e => { const row = e.target.closest('.rc-row'); if (row) choose(+row.dataset.id); });
  $('rcBack').addEventListener('click', () => open());
  $('rcAmount').addEventListener('input', hint);
  $('rcPayView').addEventListener('submit', e => e.preventDefault());   // Enter ບໍ່ຢືນຢັນ, ຕ້ອງເລືອກເງິນສົດ ຫຼື ໂອນ
  $('rcPayView').addEventListener('click', e => { const b = e.target.closest('[data-method]'); if (b) pay(b.dataset.method); });

  async function open(id) {
    bills = [];
    $('rcSearch').value = '';
    $('rcList').innerHTML = '<p class="text-muted text-center py-3 mb-0">ກຳລັງໂຫຼດ…</p>';
    show('rcListView');
    bootstrap.Modal.getOrCreateInstance($('receiveModal')).show();
    try {
      const res = await fetch('/debts/unpaid.json');
      if (res.redirected) { location.href = '/login'; return; }
      bills = await res.json();
      if (id) choose(id); else show('rcListView');
      drawList();
    } catch (e) {
      $('rcList').innerHTML = '';
      show('rcListView', NO_NET);
    }
  }
  return open;
})();
