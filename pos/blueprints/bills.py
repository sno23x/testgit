"""ຈັດການບິນ: ລາຍການບິນ, ຍົກເລີກ, ຮັບສິນຄ້າຄືນ, ຍົກເລີກການຮັບເງິນ ແລະ ປິດຍອດປະຈຳວັນ."""
from datetime import date, datetime, timedelta, timezone
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, Sale, SaleReturn, BillLog, CashCount, Customer, DebtPayment, Expense, Setting
from money import money_in, change_given, day_start, METHODS
from stock import unsell

bills_bp = Blueprint("bills", __name__)

LAO = timedelta(hours=7)


def _today():
    return (datetime.now(timezone.utc) + LAO).date()


def _rate():
    try:
        return float(Setting.get("thb_to_lak", "830"))
    except Exception:
        return 830.0


def can_undo(when):
    """Cashier ແກ້ໄດ້ສະເພາະຂອງມື້ນີ້, ເພາະການແກ້ຍ້ອນຫຼັງປ່ຽນຍອດຂອງມື້ທີ່ປິດໄປແລ້ວ"""
    return current_user.is_accountant() or (when + LAO).date() == _today()


def _owes_more(sale, amount):
    """ໜີ້ລູກຄ້າເພີ່ມ (ຫຼື ຫຼຸດ ຖ້າ amount ຕິດລົບ)"""
    customer = sale.customer_id and db.session.get(Customer, sale.customer_id)
    if customer and amount:
        customer.total_debt = max(0, (customer.total_debt or 0) + amount)
        if sale.currency == "THB":
            customer.total_debt_thb = max(0, (customer.total_debt_thb or 0) + amount / _rate())


def void(sale, reason):
    """ຍົກເລີກບິນ: ສິນຄ້າກັບຄືນ stock, ບໍ່ນັບເປັນລາຍຮັບ. ຜູ້ເອີ້ນ commit ເອງ."""
    for item in sale.items:
        if item.product:
            unsell(item)
    if sale.payment_type == "debt":
        _owes_more(sale, -sale.debt_remaining)
    sale.voided = True
    sale.voided_at = datetime.now(timezone.utc)
    sale.voided_by = current_user.id
    db.session.add(BillLog(sale=sale, employee_id=current_user.id, action="ຍົກເລີກບິນ", reason=reason))


def take_back(sale, wanted, method, reason):
    """ຮັບສິນຄ້າຄືນ {item_id: qty}. ບິນຄ້າງຊຳລະຫັກໜີ້ກ່ອນ, ສ່ວນທີ່ຈ່າຍເກີນຈຶ່ງຄືນເງິນ. ຄືນ (ມູນຄ່າ, ເງິນທີ່ຄືນ)."""
    keep = sale.total / sale.subtotal if sale.subtotal else 1    # ສ່ວນຫຼຸດທັງບິນ ແບ່ງຕາມມູນຄ່າ
    left_before = sale.debt_remaining
    paid = sale.total - left_before if sale.payment_type == "debt" else sale.total
    rows = []
    for item in list(sale.items):
        qty = min(wanted.get(item.id, 0), item.qty)
        if qty <= 0:
            continue
        gross = item.subtotal * qty / item.qty
        rows.append(SaleReturn(product_id=item.product_id, qty=qty, amount=gross * keep, refund=0,
                               reason=reason, employee_id=current_user.id))
        if item.product:
            unsell(item, qty)
        sale.subtotal -= gross
        if item.qty - qty < 1e-6:
            sale.items.remove(item)
        else:
            item.qty -= qty
            item.subtotal -= gross
    value = sum(r.amount for r in rows)
    sale.total = max(0, sale.total - value)
    sale.discount = max(0, sale.subtotal - sale.total)
    refund = max(0, paid - sale.total)
    rest = refund
    for r in rows:
        r.refund = min(r.amount, rest)
        r.method = method if r.refund else None
        rest -= r.refund
        sale.returns.append(r)
    if sale.payment_type == "debt":
        _owes_more(sale, sale.debt_remaining - left_before)
    return value, refund


@bills_bp.route("/")
@login_required
def list_bills():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "")
    try:
        day = date.fromisoformat(request.args.get("day", ""))
    except ValueError:
        day = _today()
    query = Sale.query.outerjoin(Customer)
    if q:    # ຄົ້ນຫາ: ທຸກວັນ
        query = query.filter(db.or_(*[c.ilike(f"%{q}%") for c in (
            Sale.sale_no, Customer.name, Customer.phone, Customer.cust_code)]))
    else:
        query = query.filter(Sale.created_at >= day_start(day), Sale.created_at < day_start(day + timedelta(days=1)))
    if show == "voided":
        query = query.filter(Sale.voided == True)
    bills = query.order_by(Sale.created_at.desc()).limit(300).all()
    if show == "unpaid":
        bills = [s for s in bills if s.payment_type == "debt" and not s.voided and not s.is_fully_paid]
    return render_template("bills/list.html", bills=bills, q=q, show=show, day=day, today=_today(), lao=LAO)


@bills_bp.route("/<int:sale_id>")
@login_required
def view_bill(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    paid = sale.total - sale.debt_remaining if sale.payment_type == "debt" else sale.total
    return render_template("bills/view.html", s=sale, paid=paid, lao=LAO, methods=METHODS, rate=_rate(), can_undo=can_undo)


def _back(sale_id, message, kind="danger"):
    flash(message, kind)
    return redirect(url_for("bills.view_bill", sale_id=sale_id))


@bills_bp.route("/<int:sale_id>/void", methods=["POST"])
@login_required
def void_bill(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    reason = request.form.get("reason", "").strip()
    if sale.voided:
        return _back(sale_id, "ບິນນີ້ຖືກຍົກເລີກໄປແລ້ວ", "warning")
    if not can_undo(sale.created_at):
        return _back(sale_id, "ບິນຂອງມື້ກ່ອນ ຕ້ອງໃຫ້ admin ຫຼື accountant ຍົກເລີກ. ຖ້າລູກຄ້າເອົາເຄື່ອງມາຄືນ ໃຫ້ໃຊ້ \"ຮັບສິນຄ້າຄືນ\"")
    if not reason:
        return _back(sale_id, "ກະລຸນາໃສ່ເຫດຜົນທີ່ຍົກເລີກບິນ")
    void(sale, reason)
    db.session.commit()
    return _back(sale_id, f"ຍົກເລີກບິນ {sale.sale_no} ສໍາເລັດ — ສິນຄ້າກັບຄືນ stock ແລ້ວ", "success")


@bills_bp.route("/<int:sale_id>/return", methods=["POST"])
@login_required
def return_items(sale_id):
    sale = Sale.query.get_or_404(sale_id)
    reason = request.form.get("reason", "").strip()
    method = request.form.get("method")
    wanted = {}
    for item in sale.items:
        try:
            wanted[item.id] = float(request.form.get(f"qty_{item.id}") or 0)
        except ValueError:
            wanted[item.id] = 0
    if sale.voided:
        return _back(sale_id, "ບິນນີ້ຖືກຍົກເລີກໄປແລ້ວ", "warning")
    if request.form.get("version") != str(len(sale.returns)):    # ກົດຊ້ຳ ຫຼື ເຄື່ອງອື່ນຮັບຄືນໄປແລ້ວ
        return _back(sale_id, "ບິນນີ້ມີການຮັບຄືນໄປກ່ອນແລ້ວ. ກະລຸນາກວດຈຳນວນຄືນ", "warning")
    if not any(0 < n < float("inf") for n in wanted.values()):
        return _back(sale_id, "ກະລຸນາໃສ່ຈຳນວນທີ່ລູກຄ້າສົ່ງຄືນ")
    if not reason or method not in METHODS:
        return _back(sale_id, "ກະລຸນາໃສ່ເຫດຜົນທີ່ຮັບຄືນ")
    value, refund = take_back(sale, wanted, method, reason)
    db.session.commit()
    message = f"ຮັບສິນຄ້າຄືນແລ້ວ ມູນຄ່າ {value:,.0f} ກີບ"
    if refund > 0.5:
        message += f" — ຄືນເງິນລູກຄ້າ {refund:,.0f} ກີບ ({METHODS[method]})"
    if value - refund > 0.5:
        message += f" — ຫັກໜີ້ {value - refund:,.0f} ກີບ"
    return _back(sale_id, message, "success")


@bills_bp.route("/payment/<int:pid>/undo", methods=["POST"])
@login_required
def undo_payment(pid):
    payment = DebtPayment.query.get_or_404(pid)
    sale, reason = payment.sale, request.form.get("reason", "").strip()
    if sale.voided or sale.payment_type != "debt":
        return _back(sale.id, "ຍົກເລີກການຮັບເງິນຂອງບິນນີ້ບໍ່ໄດ້")
    if any(r.refund for r in sale.returns):
        return _back(sale.id, "ບິນນີ້ຄືນເງິນລູກຄ້າໄປແລ້ວ ຈຶ່ງຍົກເລີກການຮັບເງິນບໍ່ໄດ້")
    if not can_undo(payment.paid_at):
        return _back(sale.id, "ເງິນທີ່ຮັບມື້ກ່ອນ ຕ້ອງໃຫ້ admin ຫຼື accountant ຍົກເລີກ")
    if not reason:
        return _back(sale.id, "ກະລຸນາໃສ່ເຫດຜົນທີ່ຍົກເລີກການຮັບເງິນ")
    who = payment.receiver.name if payment.receiver else payment.note
    db.session.add(BillLog(sale=sale, employee_id=current_user.id, reason=reason,
        action=f"ຍົກເລີກການຮັບເງິນ {payment.amount:,.0f} ກີບ ({METHODS.get(payment.method, 'ບໍ່ລະບຸວິທີ')}) "
               f"ທີ່ {who or '-'} ຮັບ {(payment.paid_at + LAO).strftime('%d/%m/%Y %H:%M')}"))
    sale.paid_amount = max(0, (sale.paid_amount or 0) - payment.amount)
    _owes_more(sale, payment.amount)
    amount = payment.amount
    db.session.delete(payment)
    db.session.commit()
    return _back(sale.id, f"ຍົກເລີກການຮັບເງິນ {amount:,.0f} ກີບ ແລ້ວ. ບິນກັບໄປຄ້າງຊຳລະ", "success")


def _after_close(today):
    """(ການປິດຍອດມື້ກ່ອນ, ເງິນສົດທີ່ເຂົ້າ-ອອກຫຼັງຈາກນັ້ນ): ຂາຍຫຼັງປິດຍອດ, ບິນ offline ທີ່ສົ່ງມາຊ້າ ຫຼື ຍົກເລີກພາຍຫຼັງ.
    ເງິນນີ້ຍັງຢູ່ໃນລີ້ນຊັກ ແຕ່ບໍ່ຢູ່ໃນຍອດທີ່ປິດໄປແລ້ວ ຈຶ່ງນັບໃສ່ການປິດຍອດເທື່ອນີ້"""
    prev = CashCount.query.filter(CashCount.day < today).order_by(CashCount.day.desc(), CashCount.id.desc()).first()
    return prev, money_in(prev.day, prev.day)["cash"] - prev.day_cash if prev else 0


@bills_bp.route("/close-day/<int:cid>/delete", methods=["POST"])
@login_required
def delete_count(cid):
    if not current_user.is_admin():
        flash("ລົບການປິດຍອດໄດ້ສະເພາະ admin", "danger")
        return redirect(url_for("bills.close_day"))
    c = CashCount.query.get_or_404(cid)
    db.session.delete(c)
    db.session.commit()
    flash(f"ລົບການປິດຍອດວັນທີ {c.day.strftime('%d/%m/%Y')} ແລ້ວ. ບິນ ແລະ ຍອດຂາຍບໍ່ປ່ຽນ", "success")
    return redirect(url_for("bills.close_day"))


@bills_bp.route("/close-day", methods=["GET", "POST"])
@login_required
def close_day():
    today, rate = _today(), _rate()
    got = money_in(today, today)
    prev, carry = _after_close(today)
    # Cashier ນັບກ່ອນຈຶ່ງເຫັນຍອດ ແລະ ປິດໄດ້ມື້ລະເທື່ອ, ບໍ່ດັ່ງນັ້ນແກ້ໃຫ້ຕົງພາຍຫຼັງໄດ້
    blind = not current_user.is_accountant()
    closed = blind and CashCount.query.filter_by(day=today).first() is not None
    if request.method == "POST" and closed:
        flash("ມື້ນີ້ປິດຍອດແລ້ວ. ຖ້ານັບຜິດ ໃຫ້ admin ຫຼື accountant ປິດຍອດໃໝ່", "danger")
        return redirect(url_for("bills.close_day"))
    if request.method == "POST":
        def num(name):
            try:
                n = float(request.form.get(name) or 0)
            except ValueError:
                n = 0
            return n if 0 <= n < float("inf") else 0
        c = CashCount(day=today, rate=rate, employee_id=current_user.id, note=request.form.get("note", "").strip(),
                      **{k: num(k) for k in ("opening_lak", "opening_thb", "taken_out", "counted_lak", "counted_thb")})
        if c.taken_out and not c.note:
            flash("ເອົາເງິນອອກຈາກລີ້ນຊັກ ຕ້ອງໃສ່ເຫດຜົນ", "danger")
            return redirect(url_for("bills.close_day"))
        c.expected = c.opening_lak + c.opening_thb * rate + carry + got["cash"] - c.taken_out
        c.day_cash = got["cash"]
        db.session.add(c)
        db.session.commit()
        flash("ປິດຍອດແລ້ວ: " + ("ເງິນຕົງກັບລະບົບ" if abs(c.diff) < 1 else
              f"ເງິນ{'ເກີນ' if c.diff > 0 else 'ຂາດ'} {abs(c.diff):,.0f} ກີບ"), "success" if abs(c.diff) < 1 else "warning")
        return redirect(url_for("bills.close_day"))
    spent = None
    if current_user.is_accountant():
        spent = db.session.query(db.func.sum(Expense.amount)).filter(Expense.date == today).scalar() or 0
    counts = CashCount.query.order_by(CashCount.id.desc()).limit(30).all()
    last = counts[0] if counts else None
    # ເງິນເປີດຮ້ານ: ທີ່ໃສ່ໄວ້ແລ້ວມື້ນີ້ > ວົງເງິນທອນໃນການຕັ້ງຄ່າ > ຂອງເທື່ອກ່ອນ
    quota = float(Setting.get("cashback_daily_quota", "0") or 0)
    opening = quota if quota and not (last and last.day == today) else last.opening_lak if last else 0
    return render_template("bills/close_day.html", got=got, rate=rate, today=today, counts=counts, last=last,
                           opening=opening, change=change_given(today), spent=spent, blind=blind, closed=closed,
                           prev=prev, carry=carry, lao=LAO)
