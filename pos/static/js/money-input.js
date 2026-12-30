// ໃສ່ຈຸດ (,) ຂັ້ນຫຼັກພັນໃຫ້ເອງຕອນພິມ ໃນທຸກຊ່ອງທີ່ມີ data-money.
// ໜ້າຈໍເຫັນ 420,000 ແຕ່ .value ແລະ ຂໍ້ມູນທີ່ສົ່ງໄປ server ຍັງເປັນ 420000 ຄືເກົ່າ.
(() => {
  const native = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  const shown = el => native.get.call(el);
  const show = (el, text) => native.set.call(el, text);
  const raw = s => { const v = String(s).replace(/,/g, ''); return /\d/.test(v) ? v : ''; };
  // iPhone ບາງພາກພື້ນ ແປ້ນໂຕເລກມີແຕ່ປຸ່ມ , ເປັນຈຸດທົດສະນິຍົມ
  const commaIsPoint = /iPhone/.test(navigator.userAgent) && (1.1).toLocaleString().includes(',');

  function format(el, text) {
    const s = String(text ?? ''), minus = el.min === '' && s.trim().startsWith('-') ? '-' : '';
    const [int, ...rest] = s.replace(/[^\d.]/g, '').split('.');
    return minus + int.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+$)/g, ',') + (rest.length ? '.' + rest.join('') : '');
  }
  function check(el) {   // ຊ່ອງ text ບໍ່ກວດ min ໃຫ້ເອງ
    const v = raw(shown(el));
    el.setCustomValidity(v !== '' && el.min !== '' && +v < +el.min ? 'ຈຳນວນຕ້ອງບໍ່ໜ້ອຍກວ່າ ' + el.min : '');
  }
  const keypad = el => { el.inputMode = el.step && el.step !== 'any' && Number.isInteger(+el.step) ? 'numeric' : 'decimal'; };

  function upgrade(el) {
    if (el.type !== 'number') return;                      // ເຮັດແລ້ວ
    const start = shown(el);
    el.type = 'text';
    el.autocomplete = 'off';
    keypad(el);
    const set = v => { show(el, format(el, String(v ?? '').replace(/\.0+$/, ''))); check(el); };
    Object.defineProperty(el, 'value', { configurable: true, get: () => raw(shown(el)), set });
    set(start);
  }
  const scan = root => { if (root.matches?.('[data-money]')) upgrade(root); root.querySelectorAll?.('[data-money]').forEach(upgrade); };
  const isMoney = el => el instanceof HTMLInputElement && 'money' in el.dataset;

  document.addEventListener('input', e => {
    const el = e.target;
    if (!isMoney(el)) return;
    let text = shown(el), caret = el.selectionStart ?? text.length;
    if (commaIsPoint && e.data === ',' && text[caret - 1] === ',') text = text.slice(0, caret - 1) + '.' + text.slice(caret);
    // ຮັກສາຕຳແໜ່ງ cursor: ນັບໂຕເລກທີ່ຢູ່ກ່ອນມັນ ບໍ່ນັບ ,
    const after = text.slice(caret).replace(/[^\d.]/g, '').length, out = format(el, text);
    let pos = out.length;
    for (let n = after; n > 0 && pos > 0; pos--) if (out[pos - 1] !== ',') n--;
    if (out !== shown(el)) { show(el, out); if (document.activeElement === el) el.setSelectionRange(pos, pos); }
    check(el);
  }, true);
  // ລຶບຕອນ cursor ຢູ່ຕິດກັບ , ໃຫ້ລຶບໂຕເລກຂ້າງມັນ (ລຶບເອງ, ເພາະ Safari ບໍ່ສົນ cursor ທີ່ຍ້າຍໃນ beforeinput)
  document.addEventListener('beforeinput', e => {
    const el = e.target;
    if (!isMoney(el) || el.selectionStart !== el.selectionEnd) return;
    const p = el.selectionStart, text = shown(el);
    const cut = e.inputType === 'deleteContentBackward' && text[p - 1] === ',' ? p - 2
      : e.inputType === 'deleteContentForward' && text[p] === ',' ? p + 1 : -1;
    if (cut < 0) return;
    e.preventDefault();
    show(el, text.slice(0, cut) + text.slice(cut + 1));
    el.setSelectionRange(Math.min(cut, p), Math.min(cut, p));
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: e.inputType }));
  }, true);
  document.addEventListener('focusin', e => { if (isMoney(e.target)) keypad(e.target); });
  // ສົ່ງ form: ເອົາ , ອອກກ່ອນ
  document.addEventListener('formdata', e => {
    for (const name of new Set([...e.target.elements].filter(el => isMoney(el) && el.name).map(el => el.name))) {
      const values = e.formData.getAll(name);
      e.formData.delete(name);
      for (const v of values) e.formData.append(name, raw(v));
    }
  });

  scan(document);
  new MutationObserver(list => { for (const m of list) m.addedNodes.forEach(scan); }).observe(document.documentElement, { childList: true, subtree: true });
})();
