from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from models import db, Sale, Setting
from money import receive, METHODS
from datetime import datetime, timezone, timedelta
import threading
import requests as _req

debts_bp = Blueprint("debts", __name__)

_TZ_LAO = timezone(timedelta(hours=7))


def _rate():
    try:
        return float(Setting.get("thb_to_lak", "830"))
    except Exception:
        return 830.0


def _notify_debt_paid(sale, payment, rate):
    url = Setting.get("n8n_webhook_url", "").strip()
    if not url:
        return
    is_thb = (sale.currency or "LAK") == "THB"

    def fmt(lak):
        return f"฿{lak / rate:,.2f} ບາດ" if is_thb else f"{lak:,.0f} ກີບ"

    def cell(lak):    # ແບບດຽວກັບ total_display ຂອງບິນໃໝ່ ເພື່ອໃຫ້ແຖວໃນ Google Sheets ຄືກັນ
        return f"฿{lak / rate:,.2f}" if is_thb else f"{lak:,.0f}₭"

    customer_name = sale.customer.name if sale.customer else "ລູກຄ້າທົ່ວໄປ"
    now_lao = datetime.now(timezone.utc).astimezone(_TZ_LAO)
    local_dt = sale.created_at.replace(tzinfo=timezone.utc).astimezone(_TZ_LAO)
    items_summary = " | ".join(
        f"{si.product.name if si.product else '?'} ×{si.qty:g}"
        for si in sale.items
    )
    is_fully_paid = sale.is_fully_paid
    remaining = sale.debt_remaining
    status_label = "✅ ຊຳລະຄົບ" if is_fully_paid else f"⚠️ ຍັງຄ້າງ {fmt(remaining)}"
    msg = (
        f"💸 *ຊຳລະໜີ້ #{sale.sale_no}*\n"
        f"📅 {now_lao.strftime('%d/%m/%Y %H:%M')}\n"
        f"👤 {customer_name}\n\n"
        f"💰 ຊຳລະ: *{fmt(payment.amount)}* ({METHODS[payment.method]})\n"
        f"🙋 ຜູ້ຮັບ: {payment.receiver.name}\n"
        f"📦 ຍອດບິນ: {fmt(sale.total)}\n"
        f"{status_label}"
    )
    payload = {
        "event": "debt_paid",
        "sale_no": sale.sale_no,
        "sale_date": local_dt.strftime("%d/%m/%Y"),
        "sale_time": local_dt.strftime("%H:%M"),
        "paid_date": now_lao.strftime("%d/%m/%Y"),
        "paid_time": now_lao.strftime("%H:%M"),
        "customer": customer_name,
        "items_summary": items_summary,
        "sale_total": cell(sale.total),
        "paid_amount": cell(payment.amount),
        "sale_total_raw": sale.total,
        "paid_amount_raw": payment.amount,
        "method": payment.method,
        "received_by": payment.receiver.name,
        "is_fully_paid": is_fully_paid,
        "remaining": float(remaining),
        "note": payment.note or "",
        "telegram_msg": msg,
    }
    threading.Thread(
        target=lambda: _req.post(url, json=payload, timeout=5), daemon=True
    ).start()


@debts_bp.route("/")
@login_required
def list_debts():
    debt_sales = (Sale.query
                  .filter_by(payment_type="debt")
                  .filter(Sale.voided == False)
                  .order_by(Sale.created_at.desc()).all())
    unpaid = [s for s in debt_sales if not s.is_fully_paid]
    paid   = [s for s in debt_sales if s.is_fully_paid]
    return render_template("debts/list.html", unpaid=unpaid, paid=paid, rate=_rate(),
                           methods=METHODS, lao=timedelta(hours=7))


@debts_bp.route("/unpaid.json")
@login_required
def unpaid_json():
    """ບິນຈັດສົ່ງທີ່ຍັງຄ້າງ ສຳລັບໜ້າຕ່າງຮັບເງິນ. ຈຳນວນເງິນເປັນສະກຸນຂອງບິນ."""
    rate = _rate()
    today = datetime.now(_TZ_LAO).date()
    rows = []
    for s in (Sale.query.filter_by(payment_type="debt", voided=False)
              .order_by(Sale.created_at.desc())):
        left = s.debt_remaining
        if left <= 0:
            continue
        thb = s.currency == "THB"
        unit = rate if thb else 1
        day = (s.created_at + timedelta(hours=7)).date()
        rows.append({
            "id": s.id, "no": s.sale_no, "date": day.strftime("%d/%m/%Y"), "days": (today - day).days,
            "name": s.customer.name if s.customer else "ລູກຄ້າທົ່ວໄປ",
            "phone": (s.customer.phone or "") if s.customer else "",
            "code": (s.customer.cust_code or "") if s.customer else "",
            "thb": thb, "total": round(s.total / unit, 2 if thb else 0),
            "left": round(left / unit, 2 if thb else 0),
        })
    return jsonify(rows)


@debts_bp.route("/<int:sale_id>/pay", methods=["POST"])
@login_required
def pay_debt(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    data = request.get_json(silent=True) or {}
    method = data.get("method")
    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0
    if method not in METHODS or not 0 < amount < float("inf"):
        return jsonify({"ok": False, "error": "ກະລຸນາໃສ່ຈຳນວນເງິນ ແລະ ເລືອກ ເງິນສົດ ຫຼື ໂອນເງິນ"}), 400
    if sale.voided or sale.payment_type != "debt":
        return jsonify({"ok": False, "error": "ບິນນີ້ບໍ່ແມ່ນບິນທີ່ຄ້າງຊຳລະ"}), 400

    rate = _rate()
    # ຮັບ input ເປັນ THB → ແປງເປັນ LAK ກ່ອນບັນທຶກ (sale.total ເກັບ LAK ສະເໝີ)
    unit = rate if sale.currency == "THB" else 1
    payment = receive(sale, amount * unit, method, rate, current_user.id, (data.get("note") or "").strip())
    if not payment:
        return jsonify({"ok": False, "error": "ບິນນີ້ຈ່າຍຄົບແລ້ວ ບໍ່ໄດ້ບັນທຶກຊ້ຳ"}), 409
    db.session.commit()
    _notify_debt_paid(sale, payment, rate)
    return jsonify({"ok": True, "paid": payment.amount / unit, "left": sale.debt_remaining / unit})
