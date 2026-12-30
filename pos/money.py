"""ເງິນທີ່ຮັບ: ຮັບຈາກບິນຈັດສົ່ງ ແລະ ລວມຍອດທີ່ຮັບແທ້.
ໜ້າຂາຍ, ໜ້າໜີ້ສິນ ແລະ Telegram ໃຊ້ receive() ອັນດຽວກັນ ຈຶ່ງບັນທຶກຄືກັນ ແລະ ບໍ່ນັບຊ້ຳ."""
from datetime import datetime, timedelta
from sqlalchemy import func
from models import db, Sale, Customer, DebtPayment, SaleReturn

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


def day_start(day):
    """ຕົ້ນມື້ຂອງເວລາລາວ ເປັນ UTC ຄືກັບທີ່ເກັບໃນຖານຂໍ້ມູນ"""
    return datetime.combine(day, datetime.min.time()) - timedelta(hours=7)


def change_given(day):
    """ເງິນທອນທີ່ໃຫ້ລູກຄ້າໃນມື້ນັ້ນ (ເວລາລາວ). ຍອດບິນບໍ່ລວມເງິນທອນຢູ່ແລ້ວ, ໃຊ້ສະແດງ ແລະ ແຈ້ງເຕືອນວົງເງິນ"""
    return db.session.query(func.sum(Sale.change_amount)).filter(
        Sale.voided == False, Sale.payment_type.in_(["cash", "mixed"]),
        Sale.created_at >= day_start(day), Sale.created_at < day_start(day + timedelta(days=1))).scalar() or 0


def money_in(first, last):
    """ເງິນທີ່ຮັບແທ້ ແຕ່ວັນທີ first ຫາ last (ເວລາລາວ), ແຍກເງິນສົດ ແລະ ໂອນ:
    ບິນທີ່ຈ່າຍທັນທີ + ເງິນທີ່ເກັບຈາກບິນຈັດສົ່ງຕາມວັນທີ່ຮັບ - ເງິນທີ່ຄືນລູກຄ້າຕາມວັນທີ່ຄືນ."""
    start, end = day_start(first), day_start(last + timedelta(days=1))
    # ຮັບຄືນແລ້ວ total ຫຼຸດລົງ, ແຕ່ມື້ຂາຍໄດ້ຮັບເງິນເຕັມ
    returned = db.session.query(func.coalesce(func.sum(SaleReturn.amount), 0)).filter(
        SaleReturn.sale_id == Sale.id).correlate(Sale).scalar_subquery()
    # ບິນເກົ່າທີ່ Telegram ເຄີຍປ່ຽນເປັນ cash/transfer ມີ debt_payments ຢູ່ແລ້ວ ຈຶ່ງບໍ່ນັບຊ້ຳບ່ອນນີ້
    paid_now = db.session.query(Sale.payment_type, func.sum(Sale.total + returned), func.sum(Sale.transfer_part)).filter(
        Sale.voided == False, Sale.payment_type != "debt", ~Sale.debt_payments.any(),
        Sale.created_at >= start, Sale.created_at < end).group_by(Sale.payment_type).all()
    collected = db.session.query(DebtPayment.method, func.sum(DebtPayment.amount)).join(Sale).filter(
        Sale.voided == False, DebtPayment.paid_at >= start, DebtPayment.paid_at < end,
    ).group_by(DebtPayment.method).all()
    refunded = db.session.query(SaleReturn.method, func.sum(SaleReturn.refund)).join(Sale).filter(
        Sale.voided == False, SaleReturn.refund > 0, SaleReturn.created_at >= start, SaleReturn.created_at < end,
    ).group_by(SaleReturn.method).all()

    def split(rows):    # other = ການຊຳລະໜີ້ເກົ່າທີ່ບໍ່ໄດ້ລະບຸວິທີ
        out = {"cash": 0, "transfer": 0, "other": 0}
        for method, amount in rows:
            out[method if method in METHODS else "other"] += amount
        return out

    sales = split([(m, a) for m, a, _ in paid_now if m != "mixed"])
    for method, amount, transferred in paid_now:
        if method == "mixed":
            sales["transfer"] += transferred or 0
            sales["cash"] += amount - (transferred or 0)
    out = {"sales": sales, "collected": split(collected), "refunded": split(refunded)}
    for m in ("cash", "transfer", "other"):
        out[m] = out["sales"][m] + out["collected"][m] - out["refunded"][m]
    out["total"] = out["cash"] + out["transfer"] + out["other"]
    out["delivery"] = sum(out["collected"].values())
    out["refund"] = sum(out["refunded"].values())
    return out
