from datetime import datetime, timezone, date, timedelta

_TZ_LAO = timezone(timedelta(hours=7))
import logging
import re
import threading
import requests as _req
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from models import db, Product, Category, Customer, Sale, SaleItem, Employee, Setting, round_price
from blueprints.payroll import advance_left
from stock import sell
from review import MAX_CUT, too_cheap, approve, approver_of, review, review_text, plain
from money import receive, money_in, change_given, METHODS

pos_bp = Blueprint("pos", __name__)


# ──────────────── n8n Webhook helper ────────────────
def _post_webhook(url, payload):
    """ສົ່ງບໍ່ໄດ້ ບໍ່ໃຫ້ກະທົບການຂາຍ, ແຕ່ບັນທຶກໃນ log (ບໍ່ຂຽນ URL ເພາະມີລະຫັດ)"""
    try:
        status = _req.post(url, json=payload, timeout=5).status_code
        if status >= 400:
            logging.warning("n8n refused %s: HTTP %s", payload.get("event"), status)
    except Exception as e:
        logging.warning("n8n unreachable for %s: %s", payload.get("event"), type(e).__name__)


def _get_rate():
    try:
        return float(Setting.get("thb_to_lak", "830"))
    except Exception:
        return 830.0


def _build_sale_message(sale):
    """ສ້າງຂໍ້ຄວາມ Telegram/WhatsApp ສຳລັບບິນ"""
    rate = _get_rate()
    is_thb = (sale.currency or "LAK") == "THB"

    payment_lao = {"cash": "ເງິນສົດ", "debt": "ຄ້າງຊຳລະ", "transfer": "ໂອນເງິນ"}
    pay_label = payment_lao.get(sale.payment_type, sale.payment_type)
    is_debt = sale.payment_type == "debt"
    if is_debt:
        status_label = "🚚 ກຳລັງຈັດສົ່ງ | ⚠️ ຄ້າງຊຳລະ"
    elif sale.payment_type == "cash":
        status_label = "✅ ຊຳລະແລ້ວ (ເງິນສົດ)"
    elif sale.payment_type == "transfer":
        status_label = "✅ ຊຳລະແລ້ວ (ໂອນເງິນ)"
    elif sale.payment_type == "mixed":
        pay_label = "ເງິນສົດ + ໂອນເງິນ"
        status_label = f"✅ ຊຳລະແລ້ວ (ສົດ {sale.total - sale.transfer_part:,.0f}₭ + ໂອນ {sale.transfer_part:,.0f}₭)"
    else:
        status_label = f"✅ ຊຳລະແລ້ວ ({pay_label})"

    customer_name = sale.customer.name if sale.customer else "ລູກຄ້າທົ່ວໄປ"
    items_lines = "\n".join(
        f"  • {si.product.name if si.product else '?'} ×{si.qty:g}  "
        + (f"฿{si.subtotal/rate:,.2f}" if is_thb else f"{si.subtotal:,.0f}₭")
        for si in sale.items
    )
    total_display = f"฿{sale.total/rate:,.2f} ບາດ" if is_thb else f"{sale.total:,.0f} ກີບ"
    local_dt = sale.created_at.replace(tzinfo=timezone.utc).astimezone(_TZ_LAO)
    msg = (
        f"🧾 *ບິນໃໝ່ #{sale.sale_no}*\n"
        f"📅 {local_dt.strftime('%d/%m/%Y %H:%M')}\n"
        f"👤 {customer_name}\n\n"
        f"{items_lines}\n\n"
        f"💰 ລວມ: *{total_display}*\n"
        f"{status_label}"
    )
    return msg, pay_label, status_label, is_debt, customer_name


def notify_n8n(sale):
    """ສ້າງ payload ແລ້ວ ສົ່ງໄປ n8n webhook (background thread)"""
    url = Setting.get("n8n_webhook_url", "").strip()
    if not url:
        return
    rate = _get_rate()
    is_thb = (sale.currency or "LAK") == "THB"
    msg, pay_label, status_label, is_debt, customer_name = _build_sale_message(sale)
    cur_sym = "฿" if is_thb else "₭"
    items_summary = " | ".join(
        f"{si.product.name if si.product else '?'} ×{si.qty:g}"
        for si in sale.items
    )
    items_text = "\n".join(
        f"{si.product.name if si.product else '?'} ×{si.qty:g} = "
        + (f"฿{si.subtotal/rate:,.2f}" if is_thb else f"{si.subtotal:,.0f}₭")
        for si in sale.items
    )
    total_display = f"฿{sale.total/rate:,.2f}" if is_thb else f"{sale.total:,.0f}₭"
    actions = []
    if is_debt:
        actions = [
            {"text": "💵 ຮັບເງິນສົດ", "callback_data": f"paid_cash:{sale.sale_no}"},
            {"text": "🏦 ໂອນແລ້ວ",   "callback_data": f"paid_transfer:{sale.sale_no}"},
        ]
    payload = {
        "event": "sale_created",
        "sale_no": sale.sale_no,
        "currency": sale.currency or "LAK",
        "date": sale.created_at.replace(tzinfo=timezone.utc).astimezone(_TZ_LAO).strftime("%d/%m/%Y"),
        "time": sale.created_at.replace(tzinfo=timezone.utc).astimezone(_TZ_LAO).strftime("%H:%M"),
        "customer": customer_name,
        "items": [
            {"name": si.product.name if si.product else "?",
             "unit": si.product.unit if si.product else "",
             "qty": si.qty,
             "unit_price": si.unit_price / rate if is_thb else si.unit_price,
             "subtotal": si.subtotal / rate if is_thb else si.subtotal}
            for si in sale.items
        ],
        "currency_symbol": cur_sym,
        "items_summary": items_summary,
        "items_text": items_text,
        "total_display": total_display,
        "subtotal": sale.subtotal / rate if is_thb else sale.subtotal,
        "discount": sale.discount / rate if is_thb else sale.discount,
        "total": sale.total / rate if is_thb else sale.total,
        "payment_type": sale.payment_type,
        "payment_label": pay_label,
        "status": "debt" if is_debt else "paid",
        "status_label": status_label,
        "whatsapp_msg": msg,
        "actions": actions,
    }
    threading.Thread(target=_post_webhook, args=(url, payload), daemon=True).start()


def next_sale_no():
    """ເລກບິນ: S + ວັນເດືອນປີ + ລຳດັບຂອງມື້ນັ້ນ, ເຊັ່ນ S261220260001"""
    today = date.today().strftime("%d%m%Y")
    last = Sale.query.filter(Sale.sale_no.like(f"S{today}%")).order_by(Sale.id.desc()).first()
    seq = (int(last.sale_no[-4:]) + 1) if last else 1
    return f"S{today}{seq:04d}"


# ──────────────── Dashboard ────────────────
@pos_bp.route("/dashboard")
@login_required
def dashboard():
    # created_at ເກັບເປັນ UTC, ແຕ່ວັນ ແລະ ເດືອນຕ້ອງນັບຕາມເວລາລາວ
    lao = timedelta(hours=7)
    today = datetime.now(_TZ_LAO).date()
    first_day, month_start = today - timedelta(days=13), today.replace(day=1)
    since = datetime.combine(min(first_day, month_start), datetime.min.time()) - lao
    sales = [((s.created_at + lao).date(), s) for s in
             Sale.query.filter(Sale.voided == False, Sale.created_at >= since)]

    sales_today = [s for d, s in sales if d == today]
    month_sales = [s for d, s in sales if d >= month_start]
    days = [first_day + timedelta(days=i) for i in range(14)]
    daily = [(d.strftime("%d/%m"), sum(s.total for x, s in sales if x == d)) for d in days]

    # ລູກຄ້າທີ່ຕ້ອງເກັບໜີ້: ລວມທຸກບິນທີ່ຍັງຄ້າງຂອງແຕ່ລະຄົນ
    owing = {}
    for s in Sale.query.filter_by(payment_type="debt", voided=False):
        left = s.debt_remaining
        if left > 0:
            o = owing.setdefault(s.customer_id, {"customer": s.customer, "total": 0, "bills": 0, "days": 0})
            o["total"] += left
            o["bills"] += 1
            o["days"] = max(o["days"], (today - (s.created_at + lao).date()).days)
    debtors = sorted(owing.values(), key=lambda o: -o["total"])

    top = {}
    for s in month_sales:
        for i in s.items:
            if i.product:
                top[i.product.name] = top.get(i.product.name, 0) + i.subtotal

    # ຂໍ້ມູນເງິນເດືອນ: ສະເພາະ admin ແລະ accountant
    advances = []
    if current_user.is_accountant():
        advances = [advance_left(e, today) for e in Employee.query.filter(
            Employee.active == True, Employee.base_salary > 0
        ).order_by(Employee.name) if e.pay_type != "daily"]

    recent = Sale.query.filter_by(voided=False).order_by(Sale.created_at.desc()).limit(6).all()

    return render_template("dashboard.html",
        received=money_in(today, today),
        received_yesterday=money_in(today - timedelta(days=1), today - timedelta(days=1))["total"],
        bills_today=len(sales_today),
        debt_today=sum(s.total for s in sales_today if s.payment_type == "debt"),
        daily=daily,
        month_split=[sum(s.by_method.get(t, 0) for s in month_sales) for t in ("cash", "transfer", "debt")],
        debtors=debtors, debt_total=sum(o["total"] for o in debtors),
        recent_sales=[(s, s.created_at + lao) for s in recent],
        low_stock=Product.query.filter(Product.stock_qty <= 5, Product.active == True, Product.base_id.is_(None)).order_by(Product.stock_qty).all(),
        top_products=sorted(top.items(), key=lambda p: -p[1])[:5],
        advances=advances)


# ──────────────── POS page ────────────────
@pos_bp.route("/")
@login_required
def pos_page():
    customers = Customer.query.order_by(Customer.name).all()
    rate = Setting.get("thb_to_lak", "830")
    shop_qr           = Setting.get("shop_qr", "")
    bank_name         = Setting.get("bank_name", "")
    bank_account_name = Setting.get("bank_account_name", "")
    bank_account_no   = Setting.get("bank_account_no", "")
    thb_qr                = Setting.get("thb_qr", "")
    thb_bank_name         = Setting.get("thb_bank_name", "")
    thb_bank_account_name = Setting.get("thb_bank_account_name", "")
    thb_bank_account_no   = Setting.get("thb_bank_account_no", "")
    return render_template("pos/index.html",
        customers=customers, rate=rate,
        categories=Category.query.order_by(Category.name).all(),
        shop_qr=shop_qr, bank_name=bank_name,
        bank_account_name=bank_account_name, bank_account_no=bank_account_no,
        thb_qr=thb_qr, thb_bank_name=thb_bank_name,
        thb_bank_account_name=thb_bank_account_name, thb_bank_account_no=thb_bank_account_no,
        max_cut=MAX_CUT, admins=Employee.query.filter_by(role="admin", active=True).order_by(Employee.name).all(),
    )


# ──────────────── Product search ────────────────
@pos_bp.route("/search")
@login_required
def search_product():
    q = request.args.get("q", "").strip()
    cat = request.args.get("cat", type=int)
    query = Product.query.filter(
        Product.active == True,
        db.or_(Product.name.ilike(f"%{q}%"), Product.code.ilike(f"%{q}%"))
    )
    if cat:
        query = query.filter(Product.category_id == cat).order_by(Product.name)
    results = query.limit(200 if cat else 20).all()
    return jsonify([p.to_dict() for p in results])


# ──────────────── Customer lookup ────────────────
@pos_bp.route("/customer-lookup")
@login_required
def customer_lookup():
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify([])
    customers = Customer.query.filter(
        db.or_(Customer.phone.ilike(f"%{q}%"), Customer.name.ilike(f"%{q}%"))
    ).limit(10).all()
    return jsonify([{
        "id": c.id, "name": c.name,
        "phone": c.phone, "debt": c.total_debt,
        "map_url": c.map_url or ""
    } for c in customers])


# ──────────────── Product suggestions ────────────────
@pos_bp.route("/suggestions")
@login_required
def suggestions():
    mode = request.args.get("mode", "bestseller")
    if mode == "recent":
        sub = db.session.query(SaleItem.product_id, func.max(Sale.created_at).label("last_sold"))\
            .join(Sale).group_by(SaleItem.product_id)\
            .order_by(func.max(Sale.created_at).desc()).limit(12).subquery()
        rows = db.session.query(Product).join(sub, Product.id == sub.c.product_id)\
            .filter(Product.active == True).all()
    else:
        sub = db.session.query(SaleItem.product_id, func.sum(SaleItem.qty).label("total_qty"))\
            .group_by(SaleItem.product_id)\
            .order_by(func.sum(SaleItem.qty).desc()).limit(12).subquery()
        rows = db.session.query(Product).join(sub, Product.id == sub.c.product_id)\
            .filter(Product.active == True).all()
    return jsonify([p.to_dict() for p in rows])


# ──────────────── Offline ────────────────
@pos_bp.route("/ping")
@login_required
def ping():
    return jsonify({"ok": True})


@pos_bp.route("/offline-data")
@login_required
def offline_data():
    """ຂໍ້ມູນທີ່ໜ້າຂາຍເກັບໄວ້ໃນເຄື່ອງ ເພື່ອຂາຍຕອນບໍ່ມີເນັດ"""
    def top(order):
        rows = db.session.query(SaleItem.product_id).join(Sale).filter(Sale.voided == False)\
            .group_by(SaleItem.product_id).order_by(order.desc()).limit(12)
        return [r[0] for r in rows]
    return jsonify({
        "products": [{**p.to_dict(), "cat": p.category_id}
                     for p in Product.query.filter_by(active=True).order_by(Product.name)],
        "popular": top(func.sum(SaleItem.qty)),
        "recent": top(func.max(Sale.created_at)),
        "customers": [{"id": c.id, "code": c.cust_code or "", "name": c.name, "phone": c.phone or "", "address": c.address or "",
                       "debt": c.total_debt or 0, "map_url": c.map_url or ""}
                      for c in Customer.query.order_by(Customer.name)],
    })


def _offline_sale_no(no):
    """ໃຊ້ເລກທີ່ພິມໃນໃບບິນແລ້ວ. ຖ້າຊ້ຳກັບເຄື່ອງອື່ນ ໃຫ້ຕໍ່ທ້າຍ -2, -3"""
    if not re.fullmatch(r"F\d{12}", no or ""):
        return next_sale_no()
    result, n = no, 1
    while Sale.query.filter_by(sale_no=result).first():
        n += 1
        result = f"{no}-{n}"
    return result


def _sold_at(ms):
    """ເວລາຂາຍແທ້ຈາກເຄື່ອງຂາຍ. ຖ້າໂມງເຄື່ອງຜິດຫຼາຍ ໃຊ້ເວລາປັດຈຸບັນ"""
    now = datetime.now(timezone.utc)
    try:
        t = datetime.fromtimestamp(float(ms) / 1000, timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return now
    return t if now - timedelta(days=60) < t < now + timedelta(minutes=10) else now


def _sale_json(sale):
    return jsonify({"sale_id": sale.id, "sale_no": sale.sale_no, "change_amount": sale.change_amount or 0})


# ──────────────── Create sale ────────────────
@pos_bp.route("/sale", methods=["POST"])
@login_required
def create_sale():
    data = request.get_json()
    items = data.get("items", [])
    if not items:
        return jsonify({"error": "ບໍ່ມີລາຍການ"}), 400

    uid        = data.get("uid") or None
    offline_no = data.get("offline_no")  # ມີສະເພາະບິນທີ່ອອກຕອນບໍ່ມີເນັດ
    if uid:
        done = Sale.query.filter_by(client_uid=uid).first()
        if done:  # ເຄີຍຮັບແລ້ວ ແຕ່ຄຳຕອບສົ່ງບໍ່ຮອດເຄື່ອງຂາຍ
            if offline_no and done.sale_no != offline_no and not done.sale_no.startswith("F"):
                done.sale_no = _offline_sale_no(offline_no)
                db.session.commit()
            return _sale_json(done)

    payment_type      = data.get("payment_type", "cash")
    currency          = data.get("currency", "LAK")
    customer_id       = data.get("customer_id") or None
    discount          = float(data.get("discount") or 0)
    note              = data.get("note", "")
    paid_amount_input = data.get("paid_amount")

    if payment_type == "debt" and not customer_id:
        return jsonify({"error": "ຕ້ອງເລືອກລູກຄ້າສຳລັບການຈັດສົ່ງ (ຄ້າງຊຳລະ)"}), 400

    rate_input = data.get("rate")
    if rate_input:
        try:
            rate = float(rate_input)
            if not current_user.is_accountant() and not offline_no:
                rate = _get_rate()      # ອັດຕາຂອງຮ້ານ ປ່ຽນໄດ້ສະເພາະ admin ແລະ accountant
            elif rate > 0 and not offline_no:
                Setting.set("thb_to_lak", str(rate))
        except (ValueError, TypeError):
            rate = _get_rate()
    else:
        rate = _get_rate()

    subtotal = 0
    sale_items = []
    for it in items:
        product = Product.query.get(it["product_id"])
        if not product:
            continue
        qty        = float(it["qty"])
        unit_price = float(it.get("unit_price", product.sell_price))
        if not (qty > 0 and unit_price >= 0):
            return jsonify({"error": f"ຈຳນວນ ຫຼື ລາຄາຂອງ {product.name} ບໍ່ຖືກຕ້ອງ"}), 400
        sub        = qty * unit_price
        subtotal  += sub
        sale_items.append((product, qty, unit_price, sub))

    discount  = min(max(0, discount), subtotal)
    total_kip = subtotal - discount

    # ຕ່ຳກວ່າລາຄາປົກກະຕິເກີນກຳນົດ: ຕ້ອງມີ admin ອະນຸມັດ. ບິນ offline ລູກຄ້າເອົາເຄື່ອງໄປແລ້ວ ຈຶ່ງຮັບໄວ້ ແຕ່ຂຶ້ນໃນລາຍການຄວນກວດ
    normal, approved_by = sum(p.sell_price * q for p, q, _, _ in sale_items), None
    if too_cheap(total_kip, normal) and not current_user.is_admin():
        approved_by = approver_of(data.get("approval"), current_user, total_kip, normal, None if offline_no else 600)
        if not approved_by and not offline_no:
            return jsonify({"error": f"ຂາຍຕ່ຳກວ່າລາຄາປົກກະຕິເກີນ {MAX_CUT:.0%} ຕ້ອງໃຫ້ admin ອະນຸມັດ", "need_approval": True}), 403

    # ຈ່າຍປົນ: ໂອນສ່ວນໜຶ່ງ, ທີ່ເຫຼືອຈ່າຍສົດ
    transfer_part = None
    if payment_type == "mixed":
        transfer_part = float(data.get("transfer_part") or 0)
        if not 0 < transfer_part < total_kip:
            return jsonify({"error": "ຍອດໂອນຕ້ອງໜ້ອຍກວ່າຍອດບິນ"}), 400

    if payment_type in ("cash", "mixed") and paid_amount_input is not None:
        paid_kip   = float(paid_amount_input) + (transfer_part or 0)
        change_amt = max(0.0, paid_kip - total_kip)
    else:
        paid_kip   = total_kip if payment_type != "debt" else 0
        change_amt = 0.0

    sale = Sale(
        sale_no=_offline_sale_no(offline_no) if offline_no else next_sale_no(),
        client_uid=uid,
        created_at=_sold_at(data.get("sold_at")) if offline_no else datetime.now(timezone.utc),
        synced_at=datetime.now(timezone.utc) if offline_no else None,
        approved_by=approved_by,
        customer_id=customer_id,
        employee_id=current_user.id,
        subtotal=subtotal,
        discount=discount,
        total=total_kip,
        payment_type=payment_type,
        transfer_part=transfer_part,
        currency=currency,
        paid_amount=paid_kip,
        change_amount=change_amt,
        note=note,
    )
    db.session.add(sale)
    try:
        db.session.flush()
    except IntegrityError:  # ສົ່ງບິນດຽວກັນພ້ອມກັນ 2 ເທື່ອ
        db.session.rollback()
        done = uid and Sale.query.filter_by(client_uid=uid).first()
        if done:
            return _sale_json(done)
        return jsonify({"error": "ເລກບິນຊ້ຳ ກະລຸນາລອງໃໝ່"}), 409

    for product, qty, price, sub in sale_items:
        si = SaleItem(sale_id=sale.id, product_id=product.id,
                      qty=qty, unit_price=price, list_price=product.sell_price, subtotal=sub)
        db.session.add(si)
        sell(si, product)

    if payment_type == "debt" and customer_id:
        cust = Customer.query.get(customer_id)
        if cust:
            cust.total_debt = (cust.total_debt or 0) + total_kip
            if currency == "THB":
                cust.total_debt_thb = (cust.total_debt_thb or 0) + total_kip / rate

    db.session.commit()
    notify_n8n(sale)
    return _sale_json(sale)


# ──────────────── Admin ອະນຸມັດການຂາຍຕ່ຳກວ່າລາຄາ ────────────────
@pos_bp.route("/approve", methods=["POST"])
@login_required
def approve_price():
    data = request.get_json(silent=True) or {}
    admin = db.session.get(Employee, int(data.get("admin") or 0))
    if not (admin and admin.active and admin.is_admin() and admin.check_password(data.get("password") or "")):
        return jsonify({"error": "ລະຫັດຜ່ານບໍ່ຖືກຕ້ອງ"}), 403
    total, normal = -max(0, float(data.get("discount") or 0)), 0
    for it in data.get("items", []):
        product = db.session.get(Product, it["product_id"])
        if product:
            total += float(it["qty"]) * float(it["unit_price"])
            normal += float(it["qty"]) * product.sell_price
    return jsonify({"token": approve(admin, current_user, max(0, total), normal), "name": admin.name})


# ──────────────── Receipt ────────────────
def _lao(dt, fmt="%d/%m/%Y %H:%M"):
    return (dt + timedelta(hours=7)).strftime(fmt)  # ໃນຖານຂໍ້ມູນເປັນ UTC


def _receipt_page(sale, currency="LAK", is_copy=False):
    try:
        rows = int(Setting.get("receipt_rows", "14"))
    except ValueError:
        rows = 14
    shop = {
        "name": Setting.get("shop_name", "ຮ້ານວັດສະດຸກໍ່ສ້າງ"),
        "address": Setting.get("shop_address", ""),
        "phone": Setting.get("shop_phone", ""),
        "qr": Setting.get("shop_qr", ""),
        "footer": Setting.get("receipt_footer", ""),
        "auto_print": Setting.get("receipt_auto_print", "1") == "1",
        "rows": rows,
    }
    bill = sale and {
        "id": sale.id, "sale_no": sale.sale_no, "time": _lao(sale.created_at),
        "customer": sale.customer and {
            "code": sale.customer.cust_code, "name": sale.customer.name,
            "phone": sale.customer.phone, "address": sale.customer.address},
        "items": [{"code": i.product.code, "name": i.product.name, "unit": i.product.unit,
                   "qty": i.qty, "price": i.unit_price, "subtotal": i.subtotal} for i in sale.items],
        "total": sale.total, "discount": sale.discount or 0, "change": sale.change_amount or 0,
        "transfer_part": sale.transfer_part or 0,
        "returns": [{"name": r.product.name, "unit": r.product.unit, "qty": r.qty, "amount": r.amount} for r in sale.returns],
        "payment_type": sale.payment_type, "note": sale.note or "",
        "left": sale.debt_remaining,
        "paid_by": sorted({METHODS[p.method] for p in sale.debt_payments if p.method in METHODS}),
        "voided": bool(sale.voided), "voided_at": _lao(sale.voided_at) if sale.voided_at else "",
        "currency": currency, "rate": _get_rate(), "copy": is_copy,
    }
    return render_template("pos/receipt.html", shop=shop, bill=bill)


@pos_bp.route("/receipt/<int:sale_id>")
@login_required
def receipt(sale_id):
    currency = request.args.get("currency", "LAK").upper()
    return _receipt_page(Sale.query.get_or_404(sale_id),
                         currency if currency in ("LAK", "THB") else "LAK",
                         request.args.get("copy", "0") == "1")


@pos_bp.route("/receipt/offline")
@login_required
def receipt_offline():
    """ໃບບິນເປົ່າທີ່ເຄື່ອງຂາຍເກັບໄວ້: ຂໍ້ມູນບິນມາຈາກຄວາມຈຳຂອງເຄື່ອງ (#uid)"""
    return _receipt_page(None)


# ──────────────── Customer display ────────────────
@pos_bp.route("/customer-display")
def customer_display():
    shop_name   = Setting.get("shop_name", "ຮ້ານວັດສະດຸກໍ່ສ້າງ")
    ads_enabled = Setting.get("ads_enabled", "0") == "1"
    ads_text    = Setting.get("ads_text", "")
    ads_speed   = Setting.get("ads_speed", "30")
    lines = [l.strip() for l in ads_text.splitlines() if l.strip()]
    ids_str = Setting.get("ads_product_ids", "")
    if ids_str:
        ids = [int(i) for i in ids_str.split(",") if i.strip().isdigit()]
        if ids:
            prods = Product.query.filter(Product.id.in_(ids), Product.active == True).all()
            for p in prods:
                lines.append(f"{p.name} - {int(p.sell_price):,} ₭/{p.unit}")
    return render_template("pos/customer_display.html",
                           shop_name=shop_name,
                           ads_enabled=ads_enabled,
                           ads_text="\n".join(lines),
                           ads_speed=ads_speed)


# ──────────────── Cashback ────────────────
@pos_bp.route("/cashback-set", methods=["POST"])
@login_required
def cashback_set():
    if not current_user.is_accountant():
        return jsonify({"error": "ສິດທິບໍ່ພຽງພໍ"}), 403
    data = request.get_json() or {}
    quota = data.get("quota")
    if quota is not None:
        Setting.set("cashback_daily_quota", str(max(0, float(quota))))
        db.session.commit()
    return jsonify({"ok": True})


@pos_bp.route("/cashback-status")
@login_required
def cashback_status():
    used      = change_given(datetime.now(_TZ_LAO).date())
    quota     = float(Setting.get("cashback_daily_quota", "0"))
    remaining = max(0.0, quota - used) if quota > 0 else None
    return jsonify({"used": used, "quota": quota, "remaining": remaining})


# ──────────────── Webhook test ────────────────
@pos_bp.route("/api/test-webhook", methods=["POST"])
@login_required
def api_test_webhook():
    url = (request.get_json() or {}).get("url", "").strip()
    if not url:
        return jsonify({"ok": False, "error": "ບໍ່ມີ URL"})
    payload = {
        "event": "test",
        "message": "ທົດສອບຈາກ POS ສຳເລັດ! 🎉",
        "shop": Setting.get("shop_name", "ຮ້ານ"),
        "whatsapp_msg": "✅ ທົດສອບ n8n ສຳເລັດ!\nPOS ເຊື່ອມຕໍ່ n8n ໄດ້ແລ້ວ 🎉",
    }
    try:
        r = _req.post(url, json=payload, timeout=8)
        if r.status_code >= 400:
            why = "workflow ປິດຢູ່ ຫຼື ລິ້ງຜິດ" if r.status_code == 404 else "n8n ຕອບກັບວ່າຜິດພາດ"
            return jsonify({"ok": False, "error": f"{why} (HTTP {r.status_code})"})
        return jsonify({"ok": True, "status": r.status_code})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


# ──────────────── Daily Summary API ────────────────
@pos_bp.route("/api/daily-summary")
def api_daily_summary():
    api_key = Setting.get("n8n_api_key", "")
    if api_key and request.args.get("key") != api_key:
        return jsonify({"error": "unauthorized"}), 401

    today = datetime.now(_TZ_LAO).date()
    try:
        d = date.fromisoformat(request.args.get("date") or today.isoformat())
    except ValueError:
        d = today

    rate = _get_rate()

    # created_at ເກັບເປັນ UTC, ແຕ່ນັບວັນຕາມເວລາລາວ
    sales = Sale.query.filter(
        func.date(Sale.created_at, "+7 hours") == d,
        Sale.voided == False
    ).all()

    total_revenue  = sum(s.total for s in sales)
    received       = money_in(d, d)    # ລວມເງິນທີ່ເກັບຈາກບິນຈັດສົ່ງໃນມື້ນີ້
    cash_total     = received["cash"]
    transfer_total = received["transfer"]
    unpaid         = [s.debt_remaining for s in sales if s.payment_type == "debt" and not s.is_fully_paid]
    debt_total     = sum(unpaid)
    debt_count     = len(unpaid)

    # ລາຍຊື່ລູກຄ້າຄ້າງຊຳລະ
    debt_sales_all = (Sale.query
                     .filter_by(payment_type="debt", voided=False)
                     .filter(Sale.customer_id.isnot(None)).all())
    cust_outstanding = {}
    for s in debt_sales_all:
        rem = s.debt_remaining
        if rem <= 0:
            continue
        cname = plain(s.customer.name) if s.customer else "?"
        is_thb = (s.currency or "LAK") == "THB"
        if cname not in cust_outstanding:
            cust_outstanding[cname] = {"lak": 0, "thb": 0}
        if is_thb:
            cust_outstanding[cname]["thb"] += rem / rate
        else:
            cust_outstanding[cname]["lak"] += rem

    if cust_outstanding:
        debt_lines = []
        for name, amounts in sorted(cust_outstanding.items(),
                                    key=lambda x: x[1]["lak"] + x[1]["thb"] * rate,
                                    reverse=True):
            parts = []
            if amounts["lak"] > 0:
                parts.append(f"{amounts['lak']:,.0f} ₭")
            if amounts["thb"] > 0:
                parts.append(f"฿{amounts['thb']:,.2f}")
            debt_lines.append(f"  • {name}: {' + '.join(parts)}")
        debt_section = "\n\n📋 *ລາຍຊື່ຄ້າງຊຳລະ:*\n" + "\n".join(debt_lines)
    else:
        debt_section = ""

    to_review = review(d)
    divider = "─" * 17
    msg = (
        f"📊 *ສະຫຼຸບຍອດ {d.strftime('%d/%m/%Y')}*\n"
        f"{divider}\n"
        f"🧾 ບິນທັງໝົດ:   *{len(sales)} ບິນ*\n"
        f"💰 ຍອດຂາຍລວມ: *{total_revenue:,.0f} ₭*\n"
        f"{divider}\n"
        f"  💵 ເງິນສົດ:     {cash_total:,.0f} ₭\n"
        f"  📲 ໂອນເງິນ:    {transfer_total:,.0f} ₭\n"
        + (f"  🚚 ໃນນີ້ເກັບຈາກບິນຈັດສົ່ງ: {received['delivery']:,.0f} ₭\n" if received["delivery"] else "")
        + (f"  ↩️ ຄືນເງິນລູກຄ້າ (ຫັກແລ້ວ): {received['refund']:,.0f} ₭\n" if received["refund"] else "") +
        f"  ⚠️  ຄ້າງຊຳລະ:  {debt_total:,.0f} ₭  ({debt_count} ບິນ)\n"
        f"{divider}"
        f"{debt_section}"
        f"{review_text(to_review)}"
    )

    return jsonify({
        "event": "daily_summary",
        "date": d.isoformat(),
        "date_lao": d.strftime("%d/%m/%Y"),
        "total_sales": len(sales),
        "total_revenue": total_revenue,
        "cash_total": cash_total,
        "transfer_total": transfer_total,
        "delivery_collected": received["delivery"],
        "refund_total": received["refund"],
        "debt_total": debt_total,
        "debt_count": debt_count,
        "whatsapp_msg": msg,
        "review": to_review,
        "debt_customers": [
            {"name": n, "lak": v["lak"], "thb": v["thb"]}
            for n, v in cust_outstanding.items()
        ],
        "sales": [
            {"sale_no": s.sale_no, "total": s.total,
             "currency": s.currency or "LAK",
             "payment_type": s.payment_type,
             "customer": s.customer.name if s.customer else ""}
            for s in sales
        ]
    })


# ──────────────── Mark debt as paid (Telegram callback) ────────────────
def _check_api_key():
    api_key = Setting.get("n8n_api_key", "")
    if not api_key:
        return True
    provided = (
        request.headers.get("X-API-Key")
        or request.args.get("key")
        or (request.get_json(silent=True) or {}).get("key")
    )
    return provided == api_key


@pos_bp.route("/api/sales/<sale_no>/mark-paid", methods=["POST"])
def api_mark_paid(sale_no):
    if not _check_api_key():
        return jsonify({"ok": False, "error": "unauthorized"}), 401

    data   = request.get_json(silent=True) or {}
    method = (data.get("method") or "").strip().lower()
    if method not in ("cash", "transfer"):
        return jsonify({"ok": False, "error": "invalid method"}), 400

    sale = Sale.query.filter_by(sale_no=sale_no).first()
    if not sale:
        return jsonify({"ok": False, "error": "sale not found"}), 404
    if sale.voided:
        return jsonify({"ok": False, "error": "sale voided"}), 400

    rate   = _get_rate()
    is_thb = (sale.currency or "LAK") == "THB"

    # ບິນທີ່ຈ່າຍຄົບແລ້ວ (ຈາກໜ້າເວັບ ຫຼື ກົດຊ້ຳ) ບໍ່ບັນທຶກຊ້ຳ
    if sale.payment_type != "debt" or not receive(sale, sale.debt_remaining, method, rate, note="ຊຳລະຜ່ານ Telegram"):
        paid_by = sale.payment_type if sale.payment_type != "debt" else sale.debt_payments[-1].method
        return jsonify({"ok": False, "error": "already paid", "status": paid_by or "paid"}), 400
    db.session.commit()

    method_label  = METHODS[method]
    status_label  = f"✅ ຊຳລະແລ້ວ ({method_label})"
    local_dt      = sale.created_at.replace(tzinfo=timezone.utc).astimezone(_TZ_LAO)
    customer_name = sale.customer.name if sale.customer else "ລູກຄ້າທົ່ວໄປ"
    total_display = f"฿{sale.total/rate:,.2f} ບາດ" if is_thb else f"{sale.total:,.0f} ກີບ"
    items_lines   = "\n".join(
        f"  • {si.product.name if si.product else '?'} ×{si.qty:g}  "
        + (f"฿{si.subtotal/rate:,.2f}" if is_thb else f"{si.subtotal:,.0f}₭")
        for si in sale.items
    )
    updated_msg = (
        f"🧾 *ບິນ #{sale.sale_no}*\n"
        f"📅 {local_dt.strftime('%d/%m/%Y %H:%M')}\n"
        f"👤 {customer_name}\n\n"
        f"{items_lines}\n\n"
        f"💰 ລວມ: *{total_display}*\n"
        f"{status_label}"
    )

    return jsonify({
        "ok": True,
        "sale_no": sale.sale_no,
        "method": method,
        "telegram_msg": updated_msg,
    })
