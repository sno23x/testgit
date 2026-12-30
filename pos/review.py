"""ປ້ອງກັນການໂກງ: ຈຳກັດການຂາຍຕ່ຳກວ່າລາຄາ, ການອະນຸມັດຂອງ admin ແລະ ລາຍການຄວນກວດປະຈຳວັນ."""
import re
from datetime import timedelta
from flask import current_app
from itsdangerous import URLSafeTimedSerializer, BadSignature
from models import db, Sale, SaleReturn, BillLog, CashCount, Employee, Setting
from money import day_start, METHODS

MAX_CUT = 0.05                      # cashier ຂາຍຕ່ຳກວ່າລາຄາປົກກະຕິໄດ້ບໍ່ເກີນ 5% ຂອງບິນ
SUMMARY_TIME = timedelta(hours=17, minutes=30)   # ເວລາທີ່ n8n ສົ່ງສະຫຼຸບ
LAO = timedelta(hours=7)


# ─── ຂາຍຕ່ຳກວ່າລາຄາ ───
def too_cheap(total, normal):
    return total < normal * (1 - MAX_CUT) - 1


def _signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="price-approval")


def approve(admin, seller, total, normal):
    """ໃບອະນຸມັດຂອງ admin ສຳລັບບິນນີ້ (ຍອດຂາຍ ແລະ ລາຄາປົກກະຕິ) ຂອງຄົນຂາຍຄົນນີ້"""
    return _signer().dumps([admin.id, seller.id, round(total), round(normal)])


def approver_of(token, seller, total, normal, max_age=600):
    """ຄືນ id ຂອງ admin ທີ່ອະນຸມັດ ຫຼື None ຖ້າໃບອະນຸມັດບໍ່ກົງກັບບິນນີ້"""
    try:
        admin_id, seller_id, ok_total, ok_normal = _signer().loads(token or "", max_age=max_age)
    except (BadSignature, ValueError, TypeError):
        return None
    return admin_id if seller_id == seller.id and total >= ok_total - 1 and normal <= ok_normal + 1 else None


def cut_of(sale):
    """(ລາຄາປົກກະຕິຂອງບິນ, ສ່ວນທີ່ຂາຍຕ່ຳກວ່າ) ຈາກລາຄາທີ່ບັນທຶກໄວ້ຕອນຂາຍ"""
    normal = sum((i.unit_price if i.list_price is None else i.list_price) * i.qty for i in sale.items)
    return normal, max(0, normal - sale.total)


# ─── ລາຍການຄວນກວດ ───
def plain(text, size=60):
    """ຂໍ້ຄວາມທີ່ຄົນພິມ: ເອົາເຄື່ອງໝາຍ Markdown ອອກ ບໍ່ດັ່ງນັ້ນ Telegram ປະຕິເສດທັງຂໍ້ຄວາມ"""
    return " ".join(re.sub(r"[_*`\[\]<>]", " ", str(text or "")).split())[:size]


def review(day):
    """ສິ່ງທີ່ເຈົ້າຂອງຄວນກວດ ນັບແຕ່ສະຫຼຸບຂອງມື້ກ່ອນ (17:30), ຂອງທີ່ເກີດຫຼັງສົ່ງສະຫຼຸບຈຶ່ງບໍ່ຕົກຫຼົ່ນ."""
    start, end = day_start(day - timedelta(days=1)) + SUMMARY_TIME, day_start(day + timedelta(days=1))
    name = lambda e: plain(e.name if e else "-", 25)
    found = []

    for l in BillLog.query.filter(BillLog.created_at >= start, BillLog.created_at < end):
        found.append((l.created_at, f"❌ {plain(l.action, 110)} · {l.sale.sale_no} ({l.sale.total:,.0f}₭) · {name(l.employee)}: {plain(l.reason)}"))
    for r in SaleReturn.query.filter(SaleReturn.created_at >= start, SaleReturn.created_at < end):
        money = f"ຄືນເງິນ {r.refund:,.0f}₭ {METHODS[r.method]}" if r.refund else f"ຫັກໜີ້ {r.amount:,.0f}₭"
        found.append((r.created_at, f"↩️ ຮັບຄືນ {plain(r.product.name, 30)} ×{r.qty:g} · {r.sale.sale_no} · {money} · {name(r.employee)}: {plain(r.reason)}"))

    small = {}
    arrived = db.func.coalesce(Sale.synced_at, Sale.created_at)
    for s in Sale.query.filter(Sale.voided == False, arrived >= start, arrived < end):
        normal, cut = cut_of(s)
        if too_cheap(s.total, normal):
            ok = f"ອະນຸມັດ: {name(s.approver)}" if s.approver else "admin ຂາຍເອງ" if s.employee and s.employee.is_admin() else "ບໍ່ໄດ້ອະນຸມັດ"
            found.append((s.synced_at or s.created_at, f"🏷 ຂາຍຕ່ຳກວ່າລາຄາ {cut / normal:.0%} (−{cut:,.0f}₭) · {s.sale_no} · {name(s.employee)} · {ok}"))
        elif cut > 1:
            n, total = small.get(s.employee_id, (0, 0))
            small[s.employee_id] = (n + 1, total + cut)
        if s.synced_at and (s.synced_at + LAO).date() != (s.created_at + LAO).date():
            found.append((s.synced_at, f"🕘 ບິນຍ້ອນຫຼັງ {s.sale_no} ({s.total:,.0f}₭) · ລົງວັນທີ {(s.created_at + LAO).strftime('%d/%m/%Y')} · {name(s.employee)}"))

    quota = float(Setting.get("cashback_daily_quota", "0") or 0)
    for c in CashCount.query.filter(CashCount.created_at >= start, CashCount.created_at < end):
        what = []
        if abs(c.diff) >= 1:
            what.append(f"{'ເກີນ' if c.diff > 0 else 'ຂາດ'} {abs(c.diff):,.0f}₭")
        if c.taken_out:
            what.append(f"ເອົາອອກ {c.taken_out:,.0f}₭ ({plain(c.note)})")
        if quota and abs(c.opening_lak - quota) >= 1:
            what.append(f"ເງິນເປີດຮ້ານ {c.opening_lak:,.0f}₭ (ຕັ້ງໄວ້ {quota:,.0f}₭)")
        if what:
            found.append((c.created_at, f"💰 ປິດຍອດ · {' · '.join(what)} · {name(c.employee)}"))

    lines = [f"{(at + LAO).strftime('%d/%m %H:%M')} {text}" for at, text in sorted(found, key=lambda f: f[0])]
    for eid, (n, total) in small.items():
        lines.append(f"🏷 ຫຼຸດບໍ່ເກີນ {MAX_CUT:.0%}: {n} ບິນ ລວມ {total:,.0f}₭ · {name(db.session.get(Employee, eid) if eid else None)}")
    return lines


def review_text(lines, most=15):
    if not lines:
        return "\n\n✅ ບໍ່ມີລາຍການຄວນກວດ"
    more = f"\n  … ອີກ {len(lines) - most} ລາຍການ" if len(lines) > most else ""
    return f"\n\n⚠️ *ລາຍການຄວນກວດ ({len(lines)}):*\n" + "\n".join(f"  • {l}" for l in lines[:most]) + more
