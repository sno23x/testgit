// ແຕ້ມໃບບິນ (A5 ແລະ 80mm) ຈາກຂໍ້ມູນ JSON. ໃຊ້ຮ່ວມກັນທັງບິນຈາກ server ແລະ ບິນ offline
function receiptHtml(b, shop) {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const thb = b.currency === 'THB', sym = thb ? '฿' : '₭', d = thb ? 2 : 0;
  const m = v => (thb ? v / b.rate : v).toLocaleString('en', { minimumFractionDigits: d, maximumFractionDigits: d });
  const q = v => String(+(+v).toPrecision(6));
  const c = b.customer, name = esc(c ? c.name : 'ລູກຄ້າທົ່ວໄປ');
  const returned = (b.returns || []).reduce((s, r) => s + r.amount, 0);
  const cashPart = b.total + returned - (b.transfer_part || 0);
  const pay = { cash: 'ເງິນສົດ', transfer: 'ໂອນເງິນ', mixed: `ເງິນສົດ ${m(cashPart)}${sym} + ໂອນ ${m(b.transfer_part || 0)}${sym}` }[b.payment_type]
    || 'ຈັດສົ່ງ' + (!b.paid_by || b.left >= b.total ? '' : b.left > 0 ? ` (ຍັງຄ້າງ ${m(b.left)}${sym})` : ` (ຈ່າຍແລ້ວ${b.paid_by.length ? ' ' + b.paid_by.join(' + ') : ''})`);
  // ບິນຈັດສົ່ງ: ລາຍນ້ຳບອກວ່າຈ່າຍຄົບແລ້ວ ຫຼື ຍັງ (ບິນເກົ່າທີ່ຮັບເງິນຜ່ານ Telegram ເປັນ cash/transfer ແຕ່ມີ paid_by)
  const delivery = b.payment_type === 'debt' || (b.paid_by || []).length > 0;
  const mark = b.voided ? ['void', 'ຍົກເລີກ'] : returned && b.total <= 0 ? ['void', 'ຮັບຄືນໝົດ'] : delivery ? (b.left <= 0 || b.payment_type !== 'debt' ? ['paid', 'ຈ່າຍແລ້ວ'] : ['delivery', 'ຈັດສົ່ງ'])
    : b.copy ? ['', 'ສຳເນົາ'] : null;
  const td = 'style="text-align:center;"';
  const info = `ປະເພດ: <strong>${pay}</strong>${b.note ? ` &nbsp;|&nbsp; ໝາຍເຫດ: ${esc(b.note)}` : ''}`
    + (returned ? `<br>ຮັບຄືນແລ້ວ: ${b.returns.map(r => `${esc(r.name)} ${q(r.qty)} ${esc(r.unit)}`).join(', ')} (−${m(returned)}${sym})` : '');
  let blank = '';
  for (let i = b.items.length + 1; i <= shop.rows; i++) blank += `<tr class="empty"><td ${td}>${i}</td>${'<td></td>'.repeat(6)}</tr>`;

  return `
  ${mark ? `<div class="watermark ${mark[0]}">${mark[1]}</div>` : ''}
  <div class="header">
    <div class="shop-info">
      <div class="shop-name">${esc(shop.name)}</div>
      ${shop.address ? `<div class="shop-addr">${esc(shop.address)}</div>` : ''}
      ${shop.phone ? `<div class="shop-addr">ໂທ: ${esc(shop.phone)}</div>` : ''}
    </div>
    <div class="header-right a5-only">
      ${shop.qr ? `<img class="qr" src="${esc(shop.qr)}" alt="QR"/>` : '<div class="qr-placeholder">QR<br/>ຮ້ານ</div>'}
      <div class="date-line">ວັນທີ ${esc(b.time.slice(0, 10))}</div>
      ${c && c.code ? `<div class="date-line">ID: ${esc(c.code)}</div>` : ''}
    </div>
  </div>
  <div class="th-only th-meta th-flex"><span>${esc(b.time)}</span><span style="font-weight:700;">${esc(b.sale_no)}</span></div>
  <div class="bill-title">ໃບບິນສິນຄ້າ</div>
  ${b.copy ? '<div class="copy-badge">— ສຳເນົາ —</div>' : ''}

  <div class="cust-row a5-only">
    <span class="cust-label">ຊື່:</span> <span>${name}</span>
    <span class="cust-label">ເບີໂທ:</span> <span>${esc(c ? c.phone : '-')}</span>
  </div>
  <div class="cust-row a5-only"><span class="cust-label">ທີ່ຢູ່:</span> <span>${esc((c && c.address) || '-')}</span></div>
  <div class="th-only"><div class="th-cust">
    <span class="th-clbl">ຊື່:</span> <span>${name}</span> <span class="th-cdiv">|</span>
    <span class="th-clbl">ໂທ:</span> <span>${esc(c ? c.phone : '—')}</span>
  </div></div>

  <table class="items a5-only">
    <thead><tr>
      <th style="width:7mm;">ລ/ດ</th><th style="width:14mm;">ລະຫັດ</th><th class="left" style="padding-left:4mm;">ຊື່ສິນຄ້າ</th>
      <th style="width:10mm;">ຈ/ນ</th><th style="width:12mm;">ໜ່ວຍ</th><th style="width:19mm;">ລາຄາ</th><th style="width:21mm;">ເປັນເງິນ</th>
    </tr></thead>
    <tbody>
      ${b.items.map((i, n) => `<tr>
        <td ${td}>${n + 1}</td><td ${td}><small>${esc(i.code)}</small></td>
        <td class="left" style="padding-left:4mm;">${esc(i.name)}</td>
        <td ${td}>${q(i.qty)}</td><td ${td}>${esc(i.unit)}</td><td ${td}>${m(i.price)}</td><td ${td}>${m(i.subtotal)}</td>
      </tr>`).join('')}${blank}
    </tbody>
  </table>

  <div class="th-only">
    <div class="t-items">
      ${b.items.map((i, n) => `<div class="ti">
        <span class="ti-n">${n + 1}.</span>
        <div class="ti-b"><div class="ti-name">${esc(i.name)}</div><div class="ti-d">${q(i.qty)}${esc(i.unit)} × ${m(i.price)}</div></div>
        <span class="ti-s">${m(i.subtotal)}</span>
      </div>`).join('')}
    </div>
    ${b.discount > 0 ? `<div class="th-subrow"><span>ກ່ອນຫຼຸດ</span><span>${m(b.total + b.discount)}${sym}</span></div>
    <div class="th-subrow"><span>ສ່ວນຫຼຸດ</span><span>– ${m(b.discount)}${sym}</span></div>` : ''}
    <div class="th-total"><span class="lbl">ລວມເງິນ</span><span>${m(b.total)}${sym}</span></div>
    ${b.change > 0 && !returned ? `<div class="change-box">
      <div class="cr"><span>ຮັບເງິນສົດ</span><span>${m(cashPart + b.change)}${sym}</span></div>
      <div class="cr hl"><span>ທອນ</span><span>${m(b.change)}${sym}</span></div>
    </div>` : ''}
    <div class="th-payinfo">${info}</div>
    ${b.payment_type === 'transfer' ? `<div class="transfer-th">
      <div class="t-lbl">ຊ່ອງທາງໂອນເງິນ</div>
      ${shop.qr ? `<img class="qr-lg" src="${esc(shop.qr)}" alt="QR ໂອນ"/>` : '<div class="qr-placeholder-lg">QR<br/>ໂອນ</div>'}
    </div>` : ''}
    ${shop.footer ? `<div class="th-footer">${esc(shop.footer)}</div>` : ''}
  </div>

  ${b.discount > 0 ? `<div class="a5-only" style="text-align:right; font-size:9.5pt; color:#333; padding-top:2mm;">
    ກ່ອນຫຼຸດ ${m(b.total + b.discount)}${sym} &nbsp; ສ່ວນຫຼຸດ <strong>−${m(b.discount)}${sym}</strong></div>` : ''}
  <div class="total-row a5-only"><span class="label">ເປັນເງິນ</span><span class="amount">${m(b.total)}${sym}</span></div>
  <div class="a5-only" style="font-size:9pt; color:#555; margin-bottom:3mm;">${info}</div>
  ${shop.footer ? `<div class="a5-only" style="text-align:center; font-size:9pt; color:#555; margin-top:3mm;">${esc(shop.footer)}</div>` : ''}
  <div class="sig-row a5-only">
    <div class="sig-box"><div class="sig-line"></div><div class="sig-label">ລາຍເຊັນລູກຄ້າ</div></div>
    <div class="sig-box"><div class="sig-line"></div><div class="sig-label">ຜູ້ຮັບເງິນ</div></div>
  </div>`;
}

function setFormat(fmt) {
  document.body.classList.toggle('fmt-thermal', fmt === 'thermal');
  document.getElementById('btn-a5').classList.toggle('active', fmt === 'a5');
  document.getElementById('btn-th').classList.toggle('active', fmt === 'thermal');
  document.getElementById('dyn-page').textContent = `@page { size: ${fmt === 'thermal' ? '80mm auto' : 'A5 portrait'}; margin: 0; }`;
}
// iPad / iPhone: Safari ໃສ່ລິ້ງ ແລະ ວັນທີໃສ່ຂອບເຈ້ຍ ແລະ ປິດບໍ່ໄດ້ → ສົ່ງຮູບເຕັມໜ້າ A5 ໃຫ້ແອັບເຄື່ອງພິມ
// (ໃຊ້ຮູບ ບໍ່ແມ່ນ PDF ເພາະ Epson iPrint ພິມ PDF ເປັນ A4 ຢ່າງດຽວ)
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

async function doPrint(fmt) {
  setFormat(fmt);
  if (IOS) {
    try {
      const file = new File([await billImage(fmt, 'as-page')], document.title.replace('ໃບບິນ ', 'Bill_') + '_print.jpg', { type: 'image/jpeg' });
      if (navigator.canShare && navigator.canShare({ files: [file] })) { await navigator.share({ files: [file] }); return; }
    } catch (e) { if (e.name === 'AbortError') return; }
  }
  setTimeout(() => window.print(), 80);
}

// ─── ບັນທຶກໃບບິນເປັນຮູບ JPG: ໃຫ້ browser ແຕ້ມ HTML ຜ່ານ SVG ຕົວໜັງສືລາວຈຶ່ງຖືກຕ້ອງ ແລະ ຄົມ ───
const asDataUrl = async url => {
  const blob = await (await fetch(url)).blob();
  return new Promise(ok => { const r = new FileReader(); r.onload = () => ok(r.result); r.readAsDataURL(blob); });
};
let fontCss;
async function embeddedFonts() {
  const url = document.querySelector('link[rel=stylesheet]').href;
  let css = await (await fetch(url)).text();
  for (const f of new Set([...css.matchAll(/url\(["']?([^"')]+)["']?\)/g)].map(m => m[1]))) css = css.replaceAll(f, await asDataUrl(new URL(f, url)));
  return css;
}

// as: 'as-image' = ຕັດແຖວເປົ່າອອກ (ສົ່ງ WhatsApp), 'as-page' = ເຕັມໜ້າຄືຕອນພິມ
async function billImage(fmt, as = 'as-image') {
  const page = document.getElementById('page'), thermal = fmt === 'thermal';
  // ວັດຂະໜາດໃນຮູບແບບທີ່ເລືອກ ໂດຍບໍ່ມີແຖວເປົ່າ ແລ້ວປ່ຽນຄືນທັນທີ
  const was = document.body.className;
  document.body.className = as + (thermal ? ' fmt-thermal' : '');
  const w = page.offsetWidth, h = page.offsetHeight;
  const clone = page.cloneNode(true);
  document.body.className = was;

  for (const i of clone.querySelectorAll('img')) i.src = await asDataUrl(i.src).catch(() => i.remove() || '');
  // ກວ້າງປະມານ 2,300 px. ຈຳກັດຂະໜາດລວມເພາະໂທລະສັບບາງລຸ້ນແຕ້ມຮູບໃຫຍ່ເກີນບໍ່ໄດ້
  const scale = Math.min(2300 / w, Math.sqrt(16e6 / (w * h))), W = Math.round(w * scale), H = Math.round(h * scale);
  fontCss = fontCss || await embeddedFonts().catch(() => '');
  const body = document.createElementNS('http://www.w3.org/1999/xhtml', 'body');
  body.className = as + (thermal ? ' fmt-thermal' : '');
  // ຂະຫຍາຍດ້ວຍ zoom ບໍ່ແມ່ນ viewBox: Safari ບໍ່ຂະຫຍາຍ HTML ໃນ SVG ຕາມ viewBox ໃບບິນຈຶ່ງອອກມານ້ອຍຢູ່ມຸມຮູບ
  body.style.cssText = `width:${w}px;zoom:${scale}`;
  const style = document.createElement('style');
  style.textContent = fontCss + [...document.querySelectorAll('style:not(#dyn-page)')].map(s => s.textContent).join('\n');
  body.append(style, clone);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}"><foreignObject width="100%" height="100%">${new XMLSerializer().serializeToString(body)}</foreignObject></svg>`;

  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  await img.decode();
  const c = document.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d');
  for (let n = 0; n < 2; n++) {                      // Safari ໂຫຼດຕົວໜັງສືບໍ່ທັນໃນເທື່ອທຳອິດ
    g.fillStyle = '#fff';
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(img, 0, 0, c.width, c.height);
    await new Promise(ok => setTimeout(ok, 120));
  }
  return new Promise(ok => c.toBlob(ok, 'image/jpeg', .92));
}

async function saveImage(fmt, btn) {
  btn.disabled = true;
  try {
    const name = document.title.replace('ໃບບິນ ', 'Bill_') + (fmt === 'thermal' ? '_big' : '') + '.jpg';
    const file = new File([await billImage(fmt)], name, { type: 'image/jpeg' });
    // ໂທລະສັບ: ເປີດໜ້າແບ່ງປັນ ເພື່ອສົ່ງເຂົ້າ WhatsApp ໄດ້ເລີຍ. ຄອມ: ດາວໂຫຼດ
    if (matchMedia('(pointer: coarse)').matches && navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file] }); return; } catch (e) { if (e.name === 'AbortError') return; }
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(file);
    a.download = name;
    a.click();
  } catch (e) {
    alert('ສ້າງຮູບບໍ່ສຳເລັດ ກະລຸນາລອງໃໝ່');
  } finally {
    btn.disabled = false;
  }
}

(async () => {
  const b = BILL || await Offline.receipt(location.hash.slice(1));
  const page = document.getElementById('page');
  if (!b) { page.textContent = 'ບໍ່ພົບບິນນີ້ໃນເຄື່ອງ. ບິນອາດສົ່ງຂຶ້ນ server ແລ້ວ, ໃຫ້ເບິ່ງໃນໜ້າລາຍງານ.'; return; }
  document.title = 'ໃບບິນ ' + b.sale_no;
  page.innerHTML = receiptHtml(b, SHOP);
  await Promise.all([document.fonts.ready, ...[...page.querySelectorAll('img')].map(i => i.decode().catch(() => {}))]);
  // A5: ຖ້າສູງເກີນ 1 ໜ້າ ໃຫ້ຕັດແຖວເປົ່າທ້າຍຕາຕະລາງອອກ
  const tall = () => page.offsetHeight > 209.9 * 96 / 25.4;
  page.style.flexShrink = 0;                                  // ຈໍມືຖືແຄບກວ່າ A5: ວັດຕາມຄວາມກວ້າງແທ້ຂອງເຈ້ຍ
  while (tall() && page.querySelector('tr.empty')) [...page.querySelectorAll('tr.empty')].pop().remove();
  if (tall()) page.classList.add('tight');
  page.style.flexShrink = '';
  if (SHOP.auto_print && !IOS) setTimeout(() => doPrint('a5'), 400);
})();
