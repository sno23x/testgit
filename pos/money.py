"""ເງິນທີ່ຮັບ: ຮັບຈາກບິນຈັດສົ່ງ ແລະ ລວມຍອດທີ່ຮັບແທ້.
ໜ້າຂາຍ, ໜ້າໜີ້ສິນ ແລະ Telegram ໃຊ້ receive() ອັນດຽວກັນ ຈຶ່ງບັນທຶກຄືກັນ ແລະ ບໍ່ນັບຊ້ຳ."""
from datetime import datetime, timedelta
from sqlalchemy import func
from models import db, Sale, Customer, DebtPayment

METHODS = {"cash": "ເງິນສົດ", "transfer": "ໂອນເງິນ"}


def receive(sale, amount, method, rate, employee_id=None, note=""):
    """ຮັບເງິນ (ກີບ) ຈາກບິນຈັດສົ່ງ. ບິນຍັງເປັນ 'debt' ຢູ່, ຄືນ None ຖ້າຈ່າຍຄົບໄປແລ້ວ. ຜູ້ເອີ້ນ commit ເອງ."""
    left = sale.debt_remaining
    if left <= 0:
        return None
    is_thb = (sale.currency or "LAK") == "THB"
    # ໜ້າຈໍປັດເສດ (0.01 ບາດ ຫຼື 1 ກີບ) ຢ່າໃຫ້ບິນຄ້າງເສດນ້ອຍໆ
    if left - amount < (0.01 * rate if is_thb else 1):
        amount = left
    payment = DebtPayment(sale=sale, customer_id=sale.customer_id, amount=amount, method=method,
                          received_by=employee_id, currency=sale.currency or "LAK", note=note)
    db.session.add(payment)
    sale.paid_amount = (sale.paid_amount or 0) + amount
    customer = db.session.get(Customer, sale.customer_id)
    if customer:
        customer.total_debt = max(0, (customer.total_debt or 0) - amount)
        if is_thb:
            customer.total_debt_thb = max(0, (customer.total_debt_thb or 0) - amount / rate)
    return payment


def money_in(first, last):
    """ເງິນທີ່ຮັບແທ້ ແຕ່ວັນທີ first ຫາ last (ເວລາລາວ): ບິນທີ່ຈ່າຍທັນທີ + ເງິນທີ່ເກັບຈາກບິນຈັດສົ່ງຕາມວັນທີ່ຮັບ."""
    start = datetime.combine(first, datetime.min.time()) - timedelta(hours=7)
    end = datetime.combine(last, datetime.min.time()) + timedelta(hours=17)
    # ບິນເກົ່າທີ່ Telegram ເຄີຍປ່ຽນເປັນ cash/transfer ມີ debt_payments ຢູ່ແລ້ວ ຈຶ່ງບໍ່ນັບຊ້ຳບ່ອນນີ້
    paid_now = db.session.query(Sale.payment_type, func.sum(Sale.total)).filter(
        Sale.voided == False, Sale.payment_type != "debt", ~Sale.debt_payments.any(),
        Sale.created_at >= start, Sale.created_at < end).group_by(Sale.payment_type).all()
    collected = db.session.query(DebtPayment.method, func.sum(DebtPayment.amount)).join(Sale).filter(
        Sale.voided == False, DebtPayment.paid_at >= start, DebtPayment.paid_at < end,
    ).group_by(DebtPayment.method).all()
    out = {"cash": 0, "transfer": 0, "other": 0}    # other = ການຊຳລະໜີ້ເກົ່າທີ່ບໍ່ໄດ້ລະບຸວິທີ
    for method, amount in paid_now + collected:
        out[method if method in METHODS else "other"] += amount
    out["total"] = sum(out.values())
    out["delivery"] = sum(amount for _, amount in collected)
    return out
