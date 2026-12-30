// ແຕ້ມໃບບິນ (A5 ແລະ 80mm) ຈາກຂໍ້ມູນ JSON. ໃຊ້ຮ່ວມກັນທັງບິນຈາກ server ແລະ ບິນ offline
function receiptHtml(b, shop) {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const thb = b.currency === 'THB', sym = thb ? '฿' : '₭', d = thb ? 2 : 0;
  const m = v => (thb ? v / b.rate : v).toLocaleString('en', { minimumFractionDigits: d, maximumFractionDigits: d });
  const q = v => String(+(+v).toPrecision(6));
  const c = b.customer, name = esc(c ? c.name : 'ລູກຄ້າທົ່ວໄປ');
  const pay = { cash: 'ເງິນສົດ', transfer: 'ໂອນເງິນ' }[b.payment_type]
    || 'ຈັດສົ່ງ' + (!b.paid_by || b.left >= b.total ? '' : b.left > 0 ? ` (ຍັງຄ້າງ ${m(b.left)}${sym})` : ` (ຈ່າຍແລ້ວ${b.paid_by.length ? ' ' + b.paid_by.join(' + ') : ''})`);
  const td = 'style="text-align:center;"';
  let blank = '';
  for (let i = b.items.length + 1; i <= shop.rows; i++) blank += `<tr class="empty"><td ${td}>${i}</td>${'<td></td>'.repeat(6)}</tr>`;

  return `
  ${b.voided ? '<div class="watermark void">ຍົກເລີກ</div>' : b.copy ? '<div class="watermark">ສຳເນົາ</div>' : ''}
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
    <div class="th-total"><span class="lbl">ລວມເງິນ</span><span>${m(b.total)}${sym}</span></div>
    ${b.discount > 0 ? `<div class="th-subrow"><span>ສ່ວນຫຼຸດ</span><span>– ${m(b.discount)}${sym}</span></div>` : ''}
    ${b.payment_type === 'cash' && b.change > 0 ? `<div class="change-box">
      <div class="cr"><span>ຮັບເງິນ</span><span>${m(b.total + b.change)}${sym}</span></div>
      <div class="cr hl"><span>ທອນ</span><span>${m(b.change)}${sym}</span></div>
    </div>` : ''}
    <div class="th-payinfo">ປະເພດ: <strong>${pay}</strong>${b.note ? ` | ໝາຍເຫດ: ${esc(b.note)}` : ''}</div>
    ${b.payment_type === 'transfer' ? `<div class="transfer-th">
      <div class="t-lbl">ຊ່ອງທາງໂອນເງິນ</div>
      ${shop.qr ? `<img class="qr-lg" src="${esc(shop.qr)}" alt="QR ໂອນ"/>` : '<div class="qr-placeholder-lg">QR<br/>ໂອນ</div>'}
    </div>` : ''}
    ${shop.footer ? `<div class="th-footer">${esc(shop.footer)}</div>` : ''}
  </div>

  <div class="total-row a5-only"><span class="label">ເປັນເງິນ</span><span class="amount">${m(b.total)}${sym}</span></div>
  ${b.discount > 0 ? `<div class="a5-only" style="display:flex; justify-content:space-between; font-size:9.5pt; color:#555; margin-bottom:2mm;">
    <span>ສ່ວນຫຼຸດ</span><span>-${m(b.discount)}${sym}</span></div>` : ''}
  <div class="a5-only" style="font-size:9pt; color:#555; margin-bottom:3mm;">
    ປະເພດ: <strong>${pay}</strong>${b.note ? ` &nbsp;|&nbsp; ໝາຍເຫດ: ${esc(b.note)}` : ''}</div>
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
// iPad / iPhone: Safari ໃສ່ລິ້ງ ແລະ ວັນທີໃສ່ຂອບເຈ້ຍ ແລະ ປິດບໍ່ໄດ້ → ສ້າງ PDF ແລ້ວພິມຈາກໜ້າແບ່ງປັນ
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

async function doPrint(fmt) {
  setFormat(fmt);
  if (IOS) {
    try {
      const file = new File([await billPdf(fmt)], document.title.replace('ໃບບິນ ', 'Bill_') + '.pdf', { type: 'application/pdf' });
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
async function billCanvas(fmt, as) {
  const page = document.getElementById('page'), thermal = fmt === 'thermal';
  // ວັດຂະໜາດໃນຮູບແບບທີ່ເລືອກ ໂດຍບໍ່ມີແຖວເປົ່າ ແລ້ວປ່ຽນຄືນທັນທີ
  const was = document.body.className;
  document.body.className = as + (thermal ? ' fmt-thermal' : '');
  const w = page.offsetWidth, h = page.offsetHeight;
  const clone = page.cloneNode(true);
  document.body.className = was;

  for (const i of clone.querySelectorAll('img')) i.src = await asDataUrl(i.src).catch(() => i.remove() || '');
  fontCss = fontCss || await embeddedFonts().catch(() => '');
  const body = document.createElementNS('http://www.w3.org/1999/xhtml', 'body');
  body.className = as + (thermal ? ' fmt-thermal' : '');
  const style = document.createElement('style');
  style.textContent = fontCss + [...document.querySelectorAll('style:not(#dyn-page)')].map(s => s.textContent).join('\n');
  body.append(style, clone);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><foreignObject width="100%" height="100%">${new XMLSerializer().serializeToString(body)}</foreignObject></svg>`;

  // ກວ້າງປະມານ 2,300 px. ຈຳກັດຂະໜາດລວມເພາະໂທລະສັບບາງລຸ້ນແຕ້ມຮູບໃຫຍ່ເກີນບໍ່ໄດ້
  const scale = Math.min(2300 / w, Math.sqrt(16e6 / (w * h)));
  const img = new Image();
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg.replace(`width="${w}" height="${h}"`, `width="${w * scale}" height="${h * scale}" viewBox="0 0 ${w} ${h}"`));
  await img.decode();
  const c = document.createElement('canvas');
  c.width = Math.round(w * scale);
  c.height = Math.round(h * scale);
  const g = c.getContext('2d');
  for (let n = 0; n < 2; n++) {                      // Safari ໂຫຼດຕົວໜັງສືບໍ່ທັນໃນເທື່ອທຳອິດ
    g.fillStyle = '#fff';
    g.fillRect(0, 0, c.width, c.height);
    g.drawImage(img, 0, 0, c.width, c.height);
    await new Promise(ok => setTimeout(ok, 120));
  }
  return { jpg: await new Promise(ok => c.toBlob(ok, 'image/jpeg', .92)), w, h, pxW: c.width, pxH: c.height };
}
const billImage = async fmt => (await billCanvas(fmt, 'as-image')).jpg;

// PDF 1 ໜ້າ ທີ່ມີຮູບໃບບິນ: ຂະໜາດເຈ້ຍ A5 ຫຼື 80mm ພໍດີ
async function billPdf(fmt) {
  const b = await billCanvas(fmt, 'as-page'), pt = 72 / 96, mm = 72 / 25.4;
  const W = (fmt === 'thermal' ? 80 : 148) * mm, H = Math.max(b.h * pt, fmt === 'thermal' ? 0 : 210 * mm);
  const w = b.w * pt, h = b.h * pt, n = v => v.toFixed(2);
  const draw = `q ${n(w)} 0 0 ${n(h)} ${n((W - w) / 2)} ${n(H - h)} cm /I Do Q`;
  const parts = ['%PDF-1.4\n'], at = [];
  const size = () => parts.reduce((s, p) => s + (p.size ?? p.length), 0);
  const obj = (...body) => { at.push(size()); parts.push(`${at.length} 0 obj\n`, ...body, '\nendobj\n'); };
  obj('<</Type/Catalog/Pages 2 0 R>>');
  obj('<</Type/Pages/Kids[3 0 R]/Count 1>>');
  obj(`<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${n(W)} ${n(H)}]/Resources<</XObject<</I 5 0 R>>>>/Contents 4 0 R>>`);
  obj(`<</Length ${draw.length}>>stream\n${draw}\nendstream`);
  obj(`<</Type/XObject/Subtype/Image/Width ${b.pxW}/Height ${b.pxH}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${b.jpg.size}>>stream\n`, b.jpg, '\nendstream');
  const xref = size();
  parts.push(`xref\n0 6\n0000000000 65535 f \n${at.map(o => String(o).padStart(10, '0') + ' 00000 n \n').join('')}trailer<</Size 6/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`);
  return new Blob(parts, { type: 'application/pdf' });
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
  while (tall() && page.querySelector('tr.empty')) [...page.querySelectorAll('tr.empty')].pop().remove();
  if (SHOP.auto_print && !IOS) setTimeout(() => doPrint('a5'), 400);
})();
