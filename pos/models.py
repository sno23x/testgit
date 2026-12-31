from datetime import datetime, timezone, date as date_type
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


def round_price(price):
    """ປັດ 3 ໂຕທ້າຍ: ≥500 ປັດຂຶ້ນ, <500 ປັດລົງ"""
    price = int(price)
    remainder = price % 1000
    if remainder >= 500:
        return price - remainder + 1000
    return price - remainder


class Setting(db.Model):
    __tablename__ = "settings"
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.String(500), default="")

    @staticmethod
    def get(key, default=""):
        s = Setting.query.filter_by(key=key).first()
        return s.value if s else default

    @staticmethod
    def set(key, value):
        s = Setting.query.filter_by(key=key).first()
        if s:
            s.value = str(value)
        else:
            db.session.add(Setting(key=key, value=str(value)))


class Category(db.Model):
    __tablename__ = "categories"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    products = db.relationship("Product", backref="category", lazy=True)

    def __repr__(self):
        return self.name


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(200), nullable=False)
    unit = db.Column(db.String(50), default="ອັນ")
    cost_price = db.Column(db.Float, default=0)
    price_thb = db.Column(db.Float, nullable=True)
    sell_price = db.Column(db.Float, nullable=False)
    stock_qty = db.Column(db.Float, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=True)
    active = db.Column(db.Boolean, default=True)
    image = db.Column(db.String(200), default="")  # filename in uploads/products/
    # ຮູບແບບຂາຍທີ່ໃຊ້ສະຕັອກຂອງສິນຄ້າອື່ນ: 1 ໜ່ວຍນີ້ = pack_qty ໜ່ວຍຂອງສິນຄ້າຫຼັກ
    base_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    pack_qty = db.Column(db.Float, nullable=True)
    base = db.relationship("Product", remote_side=[id], backref="variants")

    def to_dict(self):
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "unit": self.unit,
            "sell_price": self.sell_price,
            "price_thb": self.price_thb or 0,
            "stock_qty": self.stock_qty,
            "image": self.image or "",
            "base_id": self.base_id,
            "pack_qty": self.pack_qty,
        }


@db.event.listens_for(db.session, "before_flush")
def _follow_base_stock(session, *_):
    """ສິນຄ້າທີ່ຜູກສະຕັອກ: ຈຳນວນ ແລະ ຕົ້ນທຶນຄິດຈາກສິນຄ້າຫຼັກສະເໝີ ບໍ່ວ່າຈະປ່ຽນຈາກໜ້າໃດ"""
    touched = [o for o in (*session.new, *session.dirty) if isinstance(o, Product)]
    if not touched:
        return
    with session.no_autoflush:
        ids = {p.base_id or p.id for p in touched} - {None}
        linked = set(session.query(Product).filter(Product.base_id.in_(ids))) | set(touched)
        for p in linked:
            if p.base_id:
                base = session.get(Product, p.base_id)
                p.stock_qty = round((base.stock_qty or 0) / p.pack_qty, 6)
                p.cost_price = round((base.cost_price or 0) * p.pack_qty, 6)


class Customer(db.Model):
    __tablename__ = "customers"
    id = db.Column(db.Integer, primary_key=True)
    cust_code = db.Column(db.String(50), default="")   # External Cust ID (e.g. CID001)
    name = db.Column(db.String(200), nullable=False)
    phone = db.Column(db.String(50), default="")
    address = db.Column(db.Text, default="")
    map_url = db.Column(db.String(500), default="")
    total_debt = db.Column(db.Float, default=0)
    total_debt_thb = db.Column(db.Float, default=0)
    sales = db.relationship("Sale", backref="customer", lazy=True)


class Employee(db.Model, UserMixin):
    __tablename__ = "employees"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default="cashier")
    active = db.Column(db.Boolean, default=True)
    base_salary = db.Column(db.Float, default=0)
    ot_rate = db.Column(db.Float, default=0)   # ຄ່າ OT ຕໍ່ຊົ່ວໂມງ
    pay_type = db.Column(db.String(10), default='monthly')  # 'monthly' or 'daily'
    daily_rate = db.Column(db.Float, default=0)  # ຄ່າແຮງລາຍວັນ
    meals = db.Column(db.Boolean, default=True)  # ໄດ້ຄ່າເຂົ້າໃນມື້ທີ່ມາວຽກ

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def is_admin(self):
        return self.role == "admin"

    def is_accountant(self):
        return self.role in ("admin", "accountant")

    def can_sell(self):
        return self.role in ("admin", "cashier")

    def can_manage_products(self):
        """ແກ້ລາຄາ, ຕົ້ນທຶນ ແລະ stock. Cashier ເບິ່ງ ແລະ ຮັບສິນຄ້າເຂົ້າໄດ້ເທົ່ານັ້ນ"""
        return self.role in ("admin", "accountant")


class Sale(db.Model):
    __tablename__ = "sales"
    id = db.Column(db.Integer, primary_key=True)
    sale_no = db.Column(db.String(30), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    subtotal = db.Column(db.Float, default=0)
    discount = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    payment_type = db.Column(db.String(10), default="cash")  # cash / debt / transfer / mixed
    transfer_part = db.Column(db.Float, nullable=True)       # mixed: ສ່ວນທີ່ໂອນ, ທີ່ເຫຼືອເປັນເງິນສົດ
    currency = db.Column(db.String(5), default="LAK")
    paid_amount = db.Column(db.Float, default=0)
    change_amount = db.Column(db.Float, default=0)
    note = db.Column(db.Text, default="")
    approved_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)  # admin ທີ່ໃຫ້ຂາຍຕ່ຳກວ່າລາຄາ
    synced_at = db.Column(db.DateTime, nullable=True)     # ບິນ offline: ເວລາທີ່ຮອດ server
    client_uid = db.Column(db.String(40), nullable=True)  # ລະຫັດສະເພາະຈາກໜ້າຂາຍ ກັນບິນຊ້ຳເວລາສົ່ງຄືນ
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    voided = db.Column(db.Boolean, default=False)
    voided_at = db.Column(db.DateTime, nullable=True)
    voided_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)

    items = db.relationship("SaleItem", backref="sale", lazy=True, cascade="all, delete-orphan")
    debt_payments = db.relationship("DebtPayment", backref="sale", lazy=True)
    returns = db.relationship("SaleReturn", backref="sale", lazy=True)
    logs = db.relationship("BillLog", backref="sale", lazy=True)
    employee = db.relationship("Employee", foreign_keys=[employee_id])
    voided_by_emp = db.relationship("Employee", foreign_keys=[voided_by])
    approver = db.relationship("Employee", foreign_keys=[approved_by])

    @property
    def debt_remaining(self):
        paid = sum(p.amount for p in self.debt_payments) - sum(r.refund for r in self.returns)
        left = self.total - paid
        return left if left > 0.01 else 0

    @property
    def is_fully_paid(self):
        return self.debt_remaining <= 0

    @property
    def by_method(self):
        """ຍອດບິນແຍກຕາມປະເພດຊຳລະ"""
        if self.payment_type == "mixed":
            transferred = min(self.transfer_part or 0, self.total)
            return {"cash": self.total - transferred, "transfer": transferred}
        return {self.payment_type: self.total}

    @property
    def pay_badge(self):
        """(ປ້າຍ, ສີ) ຂອງການຊຳລະ"""
        if self.total <= 0 and self.returns:
            return "ຮັບຄືນໝົດ", "tone-mute"
        if self.payment_type == "mixed":
            return "ສົດ + ໂອນ", "tone-info"
        if self.payment_type == "cash":
            return "ເງິນສົດ", "tone-ok"
        if self.payment_type == "transfer":
            return "ໂອນເງິນ", "tone-info"
        return ("ຈັດສົ່ງ · ຈ່າຍແລ້ວ", "tone-ok") if self.is_fully_paid else ("ຈັດສົ່ງ · ຄ້າງຊຳລະ", "tone-warn")


class SaleItem(db.Model):
    __tablename__ = "sale_items"
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    list_price = db.Column(db.Float, nullable=True)  # ລາຄາປົກກະຕິຕອນຂາຍ (ວ່າງ = ບິນເກົ່າ)
    item_discount = db.Column(db.Float, default=0)   # ສ່ວນຫຼຸດລາຍການ (%)
    subtotal = db.Column(db.Float, nullable=False)
    cost_total = db.Column(db.Float, nullable=True)  # ຕົ້ນທຶນແທ້ໃນມື້ທີ່ຂາຍ (FIFO, ເບິ່ງ stock.py)
    cost_lots = db.Column(db.Text, nullable=True)    # JSON [[lot_id, ຈຳນວນ, ຕົ້ນທຶນ], ...]
    product = db.relationship("Product")


class DebtPayment(db.Model):
    __tablename__ = "debt_payments"
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(5), default="LAK")
    method = db.Column(db.String(10), nullable=True)  # cash / transfer (ວ່າງ = ບັນທຶກເກົ່າ)
    received_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)  # ວ່າງ = Telegram ຫຼື ບັນທຶກເກົ່າ
    note = db.Column(db.Text, default="")
    paid_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    customer = db.relationship("Customer")
    receiver = db.relationship("Employee")


class SaleReturn(db.Model):
    """ສິນຄ້າທີ່ລູກຄ້າສົ່ງຄືນ. ບິນຖືກຫຼຸດຈຳນວນແລ້ວ, ແຖວນີ້ຈື່ວ່າຄືນຫຍັງ ແລະ ຄືນເງິນເທົ່າໃດ"""
    __tablename__ = "sale_returns"
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    amount = db.Column(db.Float, nullable=False)           # ມູນຄ່າສິນຄ້າທີ່ຫຼຸດອອກຈາກບິນ (ກີບ, ຫຼັງສ່ວນຫຼຸດ)
    refund = db.Column(db.Float, default=0)                # ເງິນທີ່ຄືນໃຫ້ລູກຄ້າ (ບິນຄ້າງຊຳລະຫັກໜີ້ກ່ອນ)
    method = db.Column(db.String(10), nullable=True)       # cash / transfer
    reason = db.Column(db.Text, default="")
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    product = db.relationship("Product")
    employee = db.relationship("Employee")


class BillLog(db.Model):
    """ໃຜຍົກເລີກບິນ ຫຼື ຍົກເລີກການຮັບເງິນ ຍ້ອນຫຍັງ"""
    __tablename__ = "bill_logs"
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=False, index=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    action = db.Column(db.String(200), nullable=False)
    reason = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    employee = db.relationship("Employee")


class CashCount(db.Model):
    """ປິດຍອດ: ນັບເງິນໃນລີ້ນຊັກທຽບກັບລະບົບ. ຈຳນວນ *_lak ເປັນກີບ, *_thb ເປັນບາດ"""
    __tablename__ = "cash_counts"
    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.Date, nullable=False, index=True)
    rate = db.Column(db.Float, nullable=False)
    opening_lak = db.Column(db.Float, default=0)
    opening_thb = db.Column(db.Float, default=0)
    taken_out = db.Column(db.Float, default=0)
    day_cash = db.Column(db.Float, nullable=True)          # ເງິນສົດຂອງມື້ນັ້ນໃນລະບົບ ຕອນກົດປິດຍອດ
    expected = db.Column(db.Float, nullable=False)         # ຄວນມີໃນລີ້ນຊັກ ທຽບເປັນກີບ
    counted_lak = db.Column(db.Float, default=0)
    counted_thb = db.Column(db.Float, default=0)
    note = db.Column(db.Text, default="")
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    employee = db.relationship("Employee")

    @property
    def diff(self):
        return self.counted_lak + self.counted_thb * self.rate - self.expected


class Expense(db.Model):
    __tablename__ = "expenses"
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(100), default="ທົ່ວໄປ")
    amount = db.Column(db.Float, nullable=False)
    note = db.Column(db.Text, default="")
    date = db.Column(db.Date, default=lambda: datetime.now(timezone.utc).date())
    employee_id = db.Column(db.Integer, nullable=True)  # for daily-wage auto-expenses


class Attendance(db.Model):
    __tablename__ = "attendance"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    # present / absent / late / half_day / holiday
    status = db.Column(db.String(20), default="present")
    ot_hours = db.Column(db.Float, default=0)
    meal = db.Column(db.Float, default=0)    # ຄ່າເຂົ້າຂອງມື້ນີ້ (0 = ບໍ່ໄດ້)
    note = db.Column(db.Text, default="")
    employee = db.relationship("Employee")


class SalaryAdvance(db.Model):
    __tablename__ = "salary_advances"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    reason = db.Column(db.Text, default="")
    advance_date = db.Column(db.Date, default=lambda: datetime.now(timezone.utc).date())
    repaid = db.Column(db.Boolean, default=False)
    repaid_at = db.Column(db.DateTime, nullable=True)
    note = db.Column(db.Text, default="")
    employee = db.relationship("Employee")


class StockIn(db.Model):
    """ປະຫວັດການຮັບສິນຄ້າເຂົ້າ stock"""
    __tablename__ = "stock_ins"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    cost_price = db.Column(db.Float, default=0)
    supplier = db.Column(db.String(200), default="")
    note = db.Column(db.Text, default="")
    date = db.Column(db.Date, default=lambda: datetime.now(timezone.utc).date())
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    product = db.relationship("Product", backref="stock_ins")
    creator = db.relationship("Employee", foreign_keys=[created_by])


class StockLot(db.Model):
    """ງວດສິນຄ້າທີ່ຍັງເຫຼືອ ພ້ອມຕົ້ນທຶນຂອງງວດນັ້ນ (id ນ້ອຍ = ເຂົ້າກ່ອນ)"""
    __tablename__ = "stock_lots"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    qty_left = db.Column(db.Float, nullable=False)
    cost_price = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))


class Quotation(db.Model):
    """ໃບສະເໜີລາຄາ"""
    __tablename__ = "quotations"
    id = db.Column(db.Integer, primary_key=True)
    quote_no = db.Column(db.String(30), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=True)
    customer_name = db.Column(db.String(200), default="")
    date = db.Column(db.Date, default=lambda: datetime.now(timezone.utc).date())
    valid_days = db.Column(db.Integer, default=30)
    status = db.Column(db.String(20), default="draft")  # draft/sent/accepted/rejected/cancelled
    subtotal = db.Column(db.Float, default=0)
    discount = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    note = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    sale_id = db.Column(db.Integer, db.ForeignKey("sales.id"), nullable=True)
    items = db.relationship("QuotationItem", backref="quotation", lazy=True, cascade="all, delete-orphan")
    customer = db.relationship("Customer")
    creator = db.relationship("Employee", foreign_keys=[created_by])
    sale = db.relationship("Sale", foreign_keys=[sale_id])


class QuotationItem(db.Model):
    __tablename__ = "quotation_items"
    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey("quotations.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=True)
    description = db.Column(db.String(300), default="")
    unit = db.Column(db.String(50), default="")
    qty = db.Column(db.Float, default=1)
    unit_price = db.Column(db.Float, default=0)
    subtotal = db.Column(db.Float, default=0)
    product = db.relationship("Product")


SALARY_DAYS = 30    # ຄ່າແຮງຕໍ່ວັນ = ເງິນເດືອນ ÷ 30 ທຸກເດືອນ ບໍ່ວ່າເດືອນນັ້ນມີຈັກວັນ


class PayrollRecord(db.Model):
    __tablename__ = "payroll_records"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    month = db.Column(db.Integer, nullable=False)
    base_salary = db.Column(db.Float, default=0)
    working_days = db.Column(db.Integer, default=SALARY_DAYS)   # ບໍ່ໃຊ້ຄິດໄລ່ແລ້ວ. ໃບເກົ່າທີ່ຈ່າຍແລ້ວຈື່ຈຳນວນວັນທີ່ໃຊ້ຕອນນັ້ນ
    absent_days = db.Column(db.Integer, default=0)
    ot_hours = db.Column(db.Float, default=0)
    ot_rate = db.Column(db.Float, default=0)
    bonus = db.Column(db.Float, default=0)
    other_deductions = db.Column(db.Float, default=0)
    advance_deduction = db.Column(db.Float, default=0)
    net_salary = db.Column(db.Float, default=0)
    note = db.Column(db.Text, default="")
    paid = db.Column(db.Boolean, default=False)
    paid_at = db.Column(db.DateTime, nullable=True)
    employee = db.relationship("Employee")

    def calc_net(self):
        base    = float(self.base_salary or 0)
        absent  = int(self.absent_days or 0)
        ot_h    = float(self.ot_hours or 0)
        ot_r    = float(self.ot_rate or 0)
        bonus   = float(self.bonus or 0)
        deduct  = float(self.other_deductions or 0)
        adv     = float(self.advance_deduction or 0)
        daily_rate = base / SALARY_DAYS
        before_adv = max(0, base - daily_rate * absent + ot_h * ot_r + bonus - deduct)
        # ຫັກເບີກລ່ວງໜ້າໄດ້ບໍ່ເກີນເງິນທີ່ມີ, ສ່ວນທີ່ເຫຼືອຍັງຄ້າງຢູ່
        self.advance_deduction = min(adv, before_adv)
        self.net_salary = before_adv - self.advance_deduction
        return self.net_salary


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    message = db.Column(db.Text, default="")
    file_path = db.Column(db.String(300), default="")
    file_name = db.Column(db.String(300), default="")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    employee = db.relationship("Employee", backref="chat_messages")


class DMRoom(db.Model):
    __tablename__ = "dm_rooms"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), default="")
    is_group = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    members = db.relationship("DMRoomMember", backref="room", lazy=True, cascade="all, delete-orphan")
    messages = db.relationship("DMMessage", backref="room", lazy=True, cascade="all, delete-orphan")


class DMRoomMember(db.Model):
    __tablename__ = "dm_room_members"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("dm_rooms.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    last_read_at = db.Column(db.DateTime, nullable=True)
    employee = db.relationship("Employee")


class DMMessage(db.Model):
    __tablename__ = "dm_messages"
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("dm_rooms.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    message = db.Column(db.Text, default="")
    file_path = db.Column(db.String(300), default="")
    file_name = db.Column(db.String(300), default="")
    deleted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    employee = db.relationship("Employee")
