# ລະບົບ POS ຮ້ານວັນນາ

ລະບົບ Point-of-Sale ສຳລັບຮ້ານຂາຍປີກ ພັດທະນາດ້ວຍ Python / Flask.  
ຮອງຮັບ 2 ສະກຸນເງິນ (ກີບ LAK / ບາດ THB), ຈັດການໜີ້, ສິນຄ້າ, ໃບສະເໜີລາຄາ, ເງິນເດືອນ, ແລະ ລາຍງານ.

---

## Tech Stack

| ສ່ວນ | ເທັກໂນໂລຈີ |
|------|------------|
| Backend | Python 3 · Flask 3.0 |
| Database | SQLite (default) · MySQL/PostgreSQL ຜ່ານ `DATABASE_URL` |
| ORM | Flask-SQLAlchemy 3.1 |
| Auth | Flask-Login 0.6 |
| Realtime | Flask-SocketIO 5.3 (WebSocket) |
| Templates | Jinja2 + Bootstrap 5 + Bootstrap Icons |
| Excel Export | openpyxl |

---

## ໂຄງສ້າງໄຟລ໌

```
pos/
├── app.py                  # App factory + ລົງທະບຽນ blueprints + migration runner
├── config.py               # Config class (SECRET_KEY, DATABASE_URL)
├── models.py               # SQLAlchemy models ທັງໝົດ
├── stock.py                # ຕົ້ນທຶນ FIFO: ຮັບເຂົ້າ, ຂາຍ, ຍົກເລີກບິນ
├── seed.py                 # ຂໍ້ມູນຕົວຢ່າງ (seed)
├── blueprints/
│   ├── auth.py             # Login / Logout
│   ├── pos.py              # ໜ້າຂາຍ POS หลัก + API
│   ├── products.py         # ຈັດການສິນຄ້າ
│   ├── customers.py        # ຈັດການລູກຄ້າ
│   ├── debts.py            # ໜີ້ສິນ
│   ├── bills.py            # ລາຍການບິນ, ຍົກເລີກ, ຮັບຄືນ, ປິດຍອດ
│   ├── expenses.py         # ລາຍຈ່າຍ
│   ├── employees.py        # ຈັດການພະນັກງານ
│   ├── payroll.py          # ເງິນເດືອນ + ບັນທຶກການເຂົ້າວຽກ
│   ├── salary_advance.py   # ເບີກເງິນລ່ວງໜ້າ
│   ├── stock_in.py         # ຮັບສິນຄ້າເຂົ້າ stock
│   ├── quotations.py       # ໃບສະເໜີລາຄາ
│   ├── reports.py          # ລາຍງານ + export Excel
│   ├── chat.py             # ແຊັດກຸ່ມ (SocketIO)
│   ├── dm.py               # ແຊັດສ່ວນຕົວ / ກຸ່ມ DM (SocketIO)
│   ├── settings.py         # ການຕັ້ງຄ່າລະບົບ
│   ├── calculator.py       # ເຄື່ອງຄິດໄລ່
│   └── import_data.py      # ນຳເຂົ້າຂໍ້ມູນ Excel
├── templates/
│   ├── base.html           # Layout ຫຼັກ (sidebar + navbar)
│   ├── dashboard.html
│   ├── pos/                # ໜ້າຂາຍ + ໃບບິນ
│   ├── products/
│   ├── customers/
│   ├── debts/
│   ├── expenses/
│   ├── employees/
│   ├── payroll/            # ໃບເງິນເດືອນ + ການເຂົ້າວຽກ
│   ├── salary_advance/
│   ├── stock_in/
│   ├── quotations/
│   ├── reports/
│   ├── chat/
│   ├── dm/
│   └── settings/
└── static/
    ├── css/style.css        # ສີທັງລະບົບຢູ່ຕົ້ນໄຟລ໌ (ໂໝດສະຫວ່າງ + ມືດ)
    ├── js/charts.js         # ກຣາຟແທ່ງ (dashboard, ລາຍງານລາຍປີ)
    └── uploads/
        ├── products/       # ຮູບສິນຄ້າ
        ├── chat/           # ໄຟລ໌ chat ກຸ່ມ
        └── dm/             # ໄຟລ໌ DM
```

---

## Database Models

### Setting
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| key | String(100) | unique |
| value | String(500) | |

ໃຊ້ `Setting.get(key, default)` / `Setting.set(key, value)` ທົ່ວລະບົບ.

---

### Category
| Column | Type |
|--------|------|
| id | Integer PK |
| name | String(100) |

---

### Product
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| id | Integer PK | |
| code | String(50) | unique, barcode |
| name | String(200) | |
| unit | String(50) | ໜ່ວຍນັບ |
| cost_price | Float | ລາຄາທຶນ |
| sell_price | Float | ລາຄາຂາຍ (LAK) |
| price_thb | Float | ລາຄາຂາຍ THB (optional) |
| stock_qty | Float | ຈຳນວນ stock |
| category_id | FK → categories | |
| active | Boolean | soft delete |
| image | String(200) | filename ໃນ uploads/products/ |

---

### Customer
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| id | Integer PK | |
| cust_code | String(50) | CID001 ... |
| name | String(200) | |
| phone | String(50) | |
| address | Text | |
| map_url | String(500) | Google Maps link |
| total_debt | Float | ຍອດໜີ້ລວມ |

---

### Employee
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| id | Integer PK | |
| name | String(200) | |
| username | String(100) | unique |
| password_hash | String(256) | |
| role | String(20) | admin / cashier / accountant / driver / porter |
| active | Boolean | soft delete |
| base_salary | Float | ເງິນເດືອນລາຍເດືອນ (LAK) |
| ot_rate | Float | ຄ່າ OT ຕໍ່ຊົ່ວໂມງ (LAK) |
| pay_type | String(10) | `monthly` ຫຼື `daily` |
| daily_rate | Float | ຄ່າແຮງລາຍວັນ (LAK) — ໃຊ້ເມື່ອ pay_type = daily |

**ສິດທິ (roles):**
| Role | ສິດທິ |
|------|-------|
| admin | ທຸກສ່ວນ |
| cashier | ຂາຍ, ບິນ, ລູກຄ້າ, ໜີ້, ຮັບສິນຄ້າເຂົ້າ. ເບິ່ງສິນຄ້າໄດ້ ແຕ່ແກ້ລາຄາ/ຕົ້ນທຶນ/stock, ນຳເຂົ້າ Excel ແລະ ອັດຕາບາດບໍ່ໄດ້ |
| accountant | ລາຍງານ, ລາຍຈ່າຍ, ເງິນເດືອນ, ເບີກລ່ວງໜ້າ |
| driver / porter | Login ເທົ່ານັ້ນ |

---

### Sale
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| id | Integer PK | |
| sale_no | String(30) | unique, `S` + ວວດດປປປປ + ລຳດັບ 4 ໂຕ (ບິນກ່ອນ 26/12/2026 ເປັນ ປປປປດດວວ) |
| customer_id | FK → customers | nullable |
| employee_id | FK → employees | |
| subtotal / discount / total | Float | |
| payment_type | String(10) | cash / debt / transfer / mixed |
| transfer_part | Float | mixed: ສ່ວນທີ່ໂອນ (ທີ່ເຫຼືອເປັນເງິນສົດ) |
| currency | String(5) | LAK / THB |
| paid_amount | Float | ຈຳນວນທີ່ຈ່າຍ |
| change_amount | Float | ເງິນທອນ |
| voided | Boolean | ຍົກເລີກ |
| voided_at / voided_by | DateTime / FK | |

**Property:** `debt_remaining`, `is_fully_paid`

---

### SaleItem
| Column | Type |
|--------|------|
| sale_id | FK → sales |
| product_id | FK → products |
| qty | Float |
| unit_price | Float |
| item_discount | Float (%) |
| subtotal | Float |

---

### DebtPayment
ການຊຳລະໜີ້ (ສຳລັບ payment_type = debt).

| Column | Type |
|--------|------|
| sale_id | FK → sales |
| customer_id | FK → customers |
| amount | Float |
| method | cash / transfer (ວ່າງ = ບັນທຶກເກົ່າ) |
| received_by | FK → employees (ວ່າງ = Telegram) |
| note | Text |
| paid_at | DateTime |

---

### Expense
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| id | Integer PK | |
| category | String(100) | ໝວດລາຍຈ່າຍ |
| amount | Float | |
| note | Text | |
| date | Date | |
| employee_id | Integer | nullable — ສ້າງ auto ສຳລັບ pay_type=daily |

---

### Attendance
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| employee_id | FK → employees | |
| date | Date | |
| status | String(20) | present / absent / late / half_day / holiday |
| ot_hours | Float | |
| note | Text | |

---

### SalaryAdvance
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| employee_id | FK → employees | |
| amount | Float | |
| reason | Text | |
| advance_date | Date | |
| repaid | Boolean | |
| repaid_at | DateTime | auto-set ຕອນ mark_paid payroll |

---

### PayrollRecord
| Column | Type | ໝາຍເຫດ |
|--------|------|---------|
| employee_id | FK → employees | |
| year / month | Integer | |
| base_salary | Float | snapshot ຕອນ generate |
| working_days | Integer | ບໍ່ໃຊ້ຄິດໄລ່ແລ້ວ (ໃບເກົ່າທີ່ຈ່າຍແລ້ວຈື່ຈຳນວນວັນທີ່ໃຊ້) |
| absent_days | Integer | ນັບຈາກ Attendance |
| ot_hours | Float | |
| ot_rate | Float | |
| bonus | Float | |
| other_deductions | Float | ຄ່າປັບ / ໜີ້ອື່ນ |
| advance_deduction | Float | ເບີກລ່ວງໜ້າ (auto-sum ຈາກ SalaryAdvance) |
| net_salary | Float | ຄຳນວນໂດຍ `calc_net()` |
| paid | Boolean | |
| paid_at | DateTime | |

**ສູດ `calc_net()`:**
```
daily_rate     = base_salary / 30        (SALARY_DAYS, ຄືກັນທຸກເດືອນ)
absent_deduct  = daily_rate × absent_days
net_salary     = base_salary - absent_deduct + (ot_hours × ot_rate) + bonus - other_deductions - advance_deduction
net_salary     = max(0, net_salary)
```

**ຍອດທີ່ພະນັກງານຍັງເບີກໄດ້** (dashboard, ສະເພາະ admin ແລະ accountant, `advance_left()` ໃນ `payroll.py`): ເງິນເດືອນຫຼັງຫັກວັນຂາດ − ເບີກລ່ວງໜ້າທີ່ຍັງຄ້າງ. ບໍ່ລວມພະນັກງານລາຍວັນ.

---

### StockIn
ປະຫວັດການຮັບສິນຄ້າເຂົ້າ — ເພີ່ມ stock_qty ໃຫ້ Product ໂດຍອັດຕະໂນມັດ.

---

### StockLot
ງວດສິນຄ້າທີ່ຍັງເຫຼືອ: product_id, qty_left, cost_price. ທຸກການປ່ຽນ stock ຕ້ອງຜ່ານ `stock.py` (`receive`, `sell`, `unsell`, `sync_lots`)

### Quotation / QuotationItem
ໃບສະເໜີລາຄາ — ສາມາດ convert ເປັນ Sale ໄດ້.

---

### ChatMessage / DMRoom / DMRoomMember / DMMessage
ລະບົບ chat ພາຍໃນ — ໃຊ້ Flask-SocketIO.

---

## URL Routes

| Prefix | Blueprint | ໜ້າທີ່ |
|--------|-----------|--------|
| `/login` `/logout` | auth | ເຂົ້າ-ອອກລະບົບ |
| `/pos/` | pos | ໜ້າຂາຍ POS ຫຼັກ |
| `/pos/dashboard` | pos | Dashboard ສະຫຼຸບ |
| `/pos/receipt/<id>` | pos | ໃບບິນ (A5 print) |
| `/bills/` | bills | ລາຍການບິນ, ຄົ້ນຫາ |
| `/bills/<id>` | bills | ຈັດການບິນ: ຮັບຄືນ, ຍົກເລີກ, ຍົກເລີກການຮັບເງິນ |
| `/bills/close-day` | bills | ປິດຍອດປະຈຳວັນ |
| `/products/` | products | ລາຍການສິນຄ້າ + CRUD |
| `/customers/` | customers | ລາຍການລູກຄ້າ + CRUD |
| `/debts/` | debts | ໜີ້ + ການຊຳລະ |
| `/expenses/` | expenses | ລາຍຈ່າຍ |
| `/employees/` | employees | ຈັດການພະນັກງານ |
| `/payroll/` | payroll | ໃບເງິນເດືອນ |
| `/payroll/attendance` | payroll | ບັນທຶກການເຂົ້າວຽກ |
| `/payroll/generate` | payroll | ສ້າງໃບເງິນເດືອນໃຫ້ທຸກຄົນ |
| `/salary-advance/` | salary_advance | ເບີກເງິນລ່ວງໜ້າ |
| `/stock-in/` | stock_in | ຮັບສິນຄ້າເຂົ້າ |
| `/quotations/` | quotations | ໃບສະເໜີລາຄາ |
| `/reports/` | reports | ລາຍງານ + export Excel |
| `/chat/` | chat | ແຊັດກຸ່ມ |
| `/dm/` | dm | ແຊັດສ່ວນຕົວ / ກຸ່ມ |
| `/settings/` | settings | ການຕັ້ງຄ່າ |
| `/calculator/` | calculator | ເຄື່ອງຄິດໄລ່ |

### API Endpoints
| URL | ໝາຍເຫດ |
|-----|---------|
| `GET /pos/search` | ຄົ້ນຫາສິນຄ້າ (JSON) |
| `GET /pos/customer-lookup` | ຄົ້ນຫາລູກຄ້າ (JSON) |
| `GET /debts/unpaid.json` | ບິນຈັດສົ່ງທີ່ຍັງຄ້າງ (JSON) |
| `POST /debts/<id>/pay` | ຮັບເງິນ: `amount`, `method` (cash/transfer), `note` |
| `GET /pos/cashback-status` | ຍອດ cashback (JSON) |
| `POST /pos/cashback-set` | ຕັ້ງ quota ເງິນທອນ |
| `GET /pos/api/daily-summary` | ສະຫຼຸບຍອດຂາຍປະຈຳວັນ (API key) |
| `POST /pos/api/sales/<no>/mark-paid` | ໝາຍໃບຂາຍວ່າຊຳລະແລ້ວ (API key) |
| `GET /salary-advance/employee/<id>/summary` | ສະຫຼຸບຍອດ advance (JSON) |

---

## ການຕັ້ງຄ່າລະບົບ (Settings)

ຕັ້ງຄ່າທີ່ `/settings/` — ເກັບໃນ `settings` table:

| Key | ໝາຍເຫດ |
|-----|---------|
| `shop_name` | ຊື່ຮ້ານ |
| `shop_address` | ທີ່ຢູ່ |
| `shop_phone` | ເບີໂທ |
| `shop_qr` | ຮູບ QR (upload) |
| `thb_to_lak` | ອັດຕາແລກປ່ຽນ THB→LAK (default 830) |
| `receipt_rows` | ຈຳນວນແຖວໃນໃບບິນ |
| `receipt_footer` | ຂໍ້ຄວາມທ້າຍໃບບິນ |
| `receipt_auto_print` | print ໂດຍອັດຕະໂນມັດ (0/1) |
| `cashback_daily_quota` | ວົງເງິນເງິນທອນປະຈຳວັນ |
| `ads_enabled` | ໂຄສະນາໜ້າ display (0/1) |
| `ads_product_ids` | ID ສິນຄ້າໂຄສະນາ (comma-separated) |

---

## ການທຳງານຫຼັກ

### ໜ້າຂາຍ POS
- ຄົ້ນຫາສິນຄ້າດ້ວຍ keyword ຫຼື barcode scan
- ເພີ່ມ / ລຶບ / ປ່ຽນ qty ລາຍການໃນກະຕ່າ
- ສ່ວນຫຼຸດທັງ cart ຫຼື ລາຍການ (%)
- ຊ່ອງທາງຊຳລະ: **ເງິນສົດ** / **ໂອນ** / **ສົດ + ໂອນ** / **ຈັດສົ່ງ (ໜີ້)**
- switch currency LAK / THB ໃນ modal ຈ່າຍເງິນ
- ໃບບິນ A5 (Jinja2 → print dialog)
- ຍົກເລີກໃບ (void) — stock ກັບຄືນ, ຕັດຈາກລາຍຮັບ

### ຜູກສະຕັອກ (ຂາຍສິນຄ້າດຽວຫຼາຍຮູບແບບ)
`products.base_id` + `pack_qty`: 1 ໜ່ວຍຂອງຮູບແບບນີ້ = `pack_qty` ໜ່ວຍຂອງສິນຄ້າຫຼັກ. ສະຕັອກ ແລະ ງວດ FIFO ຢູ່ທີ່ສິນຄ້າຫຼັກ; `stock_qty` ແລະ `cost_price` ຂອງຮູບແບບຄິດໃຫ້ເອງໃນ `_follow_base_stock()` (`models.py`).

### ຈັດການບິນ (`blueprints/bills.py`)
- **ຍົກເລີກບິນ / ຍົກເລີກການຮັບເງິນ:** ຕ້ອງມີເຫດຜົນ, ເກັບໃນ `bill_logs`. Cashier ເຮັດໄດ້ສະເພາະຂອງມື້ນີ້ (`can_undo`)
- **ຮັບສິນຄ້າຄືນ:** `take_back()` ຫຼຸດຈຳນວນໃນບິນ, ຄືນ stock ໃສ່ງວດ FIFO ທີ່ຕັດຫຼ້າສຸດ ແລະ ບັນທຶກໃນ `sale_returns`. ບິນຄ້າງຊຳລະຫັກໜີ້ກ່ອນ ຈຶ່ງຄືນເງິນ. ຍອດຂາຍ ແລະ ກຳໄລຫຼຸດໃນມື້ທີ່ຂາຍ, ເງິນທີ່ຄືນຫັກໃນມື້ທີ່ຄືນ
- **ປິດຍອດ:** `cash_counts` = ເງິນທອນເປີດຮ້ານ (ຕື່ມໃຫ້ຈາກ `cashback_daily_quota`) + `money_in()["cash"]` - ເງິນທີ່ເອົາອອກ, ທຽບກັບທີ່ນັບໄດ້ (ກີບ + ບາດ)

### ປ້ອງກັນການໂກງ (`review.py`)
- **ຂາຍຕ່ຳກວ່າລາຄາ:** ຜູ້ທີ່ບໍ່ແມ່ນ admin ຫຼຸດໄດ້ບໍ່ເກີນ `MAX_CUT` (5%) ຂອງບິນ. ເກີນນັ້ນ admin ໃສ່ລະຫັດຢູ່ໜ້າຂາຍ (`/pos/approve`) ໄດ້ໃບອະນຸມັດ 10 ນາທີ ສະເພາະບິນນັ້ນ. `sale_items.list_price` ຈື່ລາຄາປົກກະຕິ, `sales.approved_by` ຈື່ຜູ້ອະນຸມັດ
- **ບິນ offline** ທີ່ຕ່ຳກວ່າກຳນົດຖືກຮັບໄວ້ ແຕ່ຂຶ້ນໃນລາຍການຄວນກວດ. `sales.synced_at` ຈື່ເວລາທີ່ຮອດ server
- **ລາຍການຄວນກວດ:** `review(day)` ຕໍ່ທ້າຍສະຫຼຸບລາຍວັນ ນັບແຕ່ 17:30 ມື້ກ່ອນ
- **ປິດຍອດ:** cashier ບໍ່ເຫັນຍອດທີ່ຄວນມີ ແລະ ປິດໄດ້ມື້ລະເທື່ອ; ເອົາເງິນອອກຕ້ອງມີເຫດຜົນ. ເງິນສົດຫຼັງປິດຍອດນັບໃສ່ການປິດຍອດເທື່ອຕໍ່ໄປ (`_after_close()`, ທຽບກັບ `cash_counts.day_cash`); admin ລົບການປິດຍອດໄດ້

### ຮັບເງິນຈາກບິນຈັດສົ່ງ
ໜ້າຂາຍ, ໜ້າໜີ້ສິນ (`static/js/receive.js`) ແລະ Telegram (`mark-paid`) ໃຊ້ `receive()` ໃນ `money.py` ອັນດຽວກັນ. ບິນຍັງເປັນ `debt` ຫຼັງຈ່າຍຄົບ; ວິທີຈ່າຍ ແລະ ຜູ້ຮັບຢູ່ໃນ `debt_payments`. "ຮັບເງິນ" ໃນ dashboard, ສະຫຼຸບລາຍວັນ ແລະ ລາຍຮັບ/ລາຍຈ່າຍ ມາຈາກ `money_in()`: ບິນຈ່າຍທັນທີ + ເງິນທີ່ເກັບໄດ້ ຕາມວັນທີ່ຮັບ.

### ຊ່ອງໃສ່ຈຳນວນເງິນ
ໃສ່ `data-money` ໃນ `<input type="number">` ແລ້ວ `static/js/money-input.js` ຈະຂັ້ນຫຼັກພັນດ້ວຍ `,` ຕອນພິມ. `.value` ແລະ ຂໍ້ມູນທີ່ສົ່ງໄປ server ຍັງເປັນໂຕເລກທຳມະດາ.

### ພັກບິນ
ບິນທີ່ລໍລູກຄ້າຈ່າຍເກັບໃນ `localStorage.heldBills` ຂອງເຄື່ອງຂາຍ. ບໍ່ຕັດ stock ແລະ ບໍ່ສົ່ງຂຶ້ນ server ຈົນກວ່າຈະຢືນຢັນການຈ່າຍ.

### ຂາຍຕອນບໍ່ມີເນັດ
- `static/js/sw.js` (service worker, ເປີດທີ່ `/sw.js`): ເກັບໜ້າຂາຍ, ໃບບິນເປົ່າ, CSS/JS, ຕົວໜັງສື ແລະ ຮູບໄວ້ໃນເຄື່ອງ
- `static/js/offline.js`: ເກັບສິນຄ້າ, ລູກຄ້າ ແລະ ບິນໃນ IndexedDB, ສົ່ງບິນຄ້າງເອງເມື່ອມີເນັດ
- ບິນ offline ໃຊ້ເລກ `F` + ວວດດປປປປ + ລຳດັບ. `sales.client_uid` ກັນບິນຊ້ຳເວລາສົ່ງຄືນ
- `static/js/receipt.js`: ແຕ້ມໃບບິນ A5/80mm ທັງບິນຈາກ server ແລະ ບິນ offline

### ເງິນເດືອນ
1. **ບັນທຶກການເຂົ້າວຽກ** (`/payroll/attendance`) ທຸກວັນ
   - ພະນັກງານ **ລາຍວັນ** (pay_type=daily): ຖ້າ status=present → Expense ສ້າງ auto
   - **ຄ່າເຂົ້າ:** ມາ / ມາຊ້າ / ເຄິ່ງວັນ ໄດ້ `meal_allowance` ຕໍ່ຄົນ (ຍົກເວັ້ນ `employees.meals` = 0). ລົງລາຍຈ່າຍມື້ລະແຖວ ໝວດ "ຄ່າເຂົ້າພະນັກງານ"; `attendance.meal` ຈື່ລາຄາຂອງມື້ນັ້ນ
2. **ສ້າງໃບເງິນເດືອນ** (`/payroll/generate`) — 1 ຄັ້ງຕໍ່ເດືອນ
   - ນັບ absent_days ຈາກ Attendance
   - ລວມຍອດ SalaryAdvance ທີ່ຍັງບໍ່ຄືນ → `advance_deduction`
3. **ຈ່າຍ** (`/payroll/<id>/pay`) — SalaryAdvance ທີ່ relate mark repaid auto
   - ຍອດຫັກເບີກເກີນຍອດຄ້າງ (ມີຄົນກົດ "ຄືນແລ້ວ", ແກ້ ຫຼື ລຶບພາຍຫຼັງ) ຈະຈ່າຍບໍ່ໄດ້. ໜ້າແກ້ໄຂສະແດງທຸກລາຍການ (`advance_status()`) ແລະ ປ່ຽນ "ຄືນແລ້ວ" ກັບເປັນຍັງຄ້າງໄດ້

### ໃບສະເໜີລາຄາ
- ສ້າງ draft → ສົ່ງ → ຮັບ/ປະຕິເສດ
- convert ເປັນ Sale ໄດ້ (stock ຫັກ)

### ລາຍງານ
- ຊ່ວງວັນທີ filter
- ສະຫຼຸບ: ລາຍຮັບ, ກຳໄລ (ລາຄາທຶນ), ລາຍຈ່າຍ
- ກຳໄລຂອງບິນ = ຍອດບິນ − `SaleItem.cost_total`. ຕົ້ນທຶນຄິດແບບເຂົ້າກ່ອນ ອອກກ່ອນ (FIFO) ແລະ ບັນທຶກໄວ້ຕອນຂາຍ
- Export Excel (.xlsx)

---

## ເລີ່ມ Run

```bash
cd pos
pip install -r requirements.txt
python app.py
```

ຄ້ອຍ Default: `http://localhost:5000`

**Environment variables** (`.env` ຫຼື OS):
```
SECRET_KEY=your-secret
DATABASE_URL=sqlite:///pos.db       # ຫຼື mysql+pymysql://...
```

**DB migration** ດຳເນີນການ auto ຕອນ start ຜ່ານ `run_migrations()` ໃນ `app.py` — ໃຊ້ `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` pattern.

---

## ໝາຍເຫດ

- ສະກຸນເງິນ THB ໃຊ້ `thb_to_lak` rate ຈາກ Settings ຕລອດ
- `round_price()` ໃນ models.py: ປັດ 3 ໂຕທ້າຍ (≥500 ຂຶ້ນ, <500 ລົງ)
- SocketIO rooms: `chat_global` (group chat), `dm_<room_id>` (DM)
- Webhook N8N: `pos.py/_post_webhook()` — ແຈ້ງເຕືອນຕອນຂາຍສຳເລັດ
- Branch ພັດທະນາ: `claude/create-data-sales-website-hwTvV`

---

## ເຄຣດິດ

Icons by IconSaga · iconsaga.com — `pos/templates/icons/`, ໃຊ້ຕາມ [IconSaga License](https://iconsaga.com/license). ຢ່າລຶບແຖວ comment ຢູ່ຕົ້ນໄຟລ໌ SVG.
