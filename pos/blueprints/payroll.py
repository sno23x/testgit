import calendar
from datetime import date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from models import db, Employee, Attendance, PayrollRecord, SalaryAdvance, Expense, Setting, SALARY_DAYS

payroll_bp = Blueprint("payroll", __name__)

MEAL_CAT = "ຄ່າເຂົ້າພະນັກງານ"          # ໝວດລາຍຈ່າຍທີ່ລະບົບລົງເອງ
MEAL_STATUS = ("present", "late", "half_day")


def meal_price(day):
    """ຄ່າເຂົ້າຕໍ່ຄົນ. ມື້ທີ່ເຄີຍບັນທຶກແລ້ວໃຊ້ລາຄາເກົ່າຂອງມື້ນັ້ນ ເຖິງວ່າຈະປ່ຽນການຕັ້ງຄ່າພາຍຫຼັງ"""
    old = db.session.query(db.func.max(Attendance.meal)).filter_by(date=day).scalar()
    return old or float(Setting.get("meal_allowance", "30000") or 0)


@payroll_bp.before_request
def _accountant_only():
    if current_user.is_authenticated and not current_user.is_accountant():
        flash("ສິດທິ admin ຫຼື accountant ເທົ່ານັ້ນ", "danger")
        return redirect(url_for("pos.pos_page"))


def advance_left(emp, today):
    """ຍອດທີ່ພະນັກງານລາຍເດືອນຍັງເບີກໄດ້ໃນເດືອນນີ້ =
    ເງິນເດືອນ (ຫັກວັນຂາດແລ້ວ) - ເບີກລ່ວງໜ້າທີ່ຍັງຄ້າງ"""
    rec = PayrollRecord.query.filter_by(
        employee_id=emp.id, year=today.year, month=today.month).first()
    if not rec:
        att = Attendance.query.filter(
            Attendance.employee_id == emp.id,
            db.extract("year",  Attendance.date) == today.year,
            db.extract("month", Attendance.date) == today.month).all()
        rec = PayrollRecord(
            base_salary=emp.base_salary, ot_rate=emp.ot_rate,
            absent_days=sum(1 for a in att if a.status == "absent"),
            ot_hours=sum(a.ot_hours or 0 for a in att))
        rec.calc_net()
    salary = rec.net_salary + rec.advance_deduction
    owed = sum(a.amount for a in SalaryAdvance.query.filter_by(employee_id=emp.id, repaid=False))
    # ສ່ວນທີ່ຈະຫັກໃນໃບເງິນເດືອນຂອງເດືອນອື່ນຢູ່ແລ້ວ ບໍ່ນັບຊ້ຳ
    owed -= sum(r.advance_deduction or 0 for r in PayrollRecord.query.filter_by(
        employee_id=emp.id, paid=False) if (r.year, r.month) != (today.year, today.month))
    owed = max(0, owed)
    return {"emp": emp, "salary": salary, "absent": rec.absent_days or 0, "owed": owed,
            "paid": bool(rec.paid), "left": 0 if rec.paid else max(0, salary - owed)}


def advance_status(rec):
    """ລາຍການເບີກລ່ວງໜ້າທີ່ກ່ຽວກັບໃບເງິນເດືອນນີ້ ແລະ ຍອດທີ່ຫັກໄດ້ (ຍັງຄ້າງ - ທີ່ໃບອື່ນຈະຫັກ)"""
    first = date(rec.year, rec.month, 1)
    settled = {r.paid_at: r for r in PayrollRecord.query.filter_by(employee_id=rec.employee_id, paid=True)}
    rows, owed = [], 0
    for a in SalaryAdvance.query.filter_by(employee_id=rec.employee_id).order_by(SalaryAdvance.advance_date, SalaryAdvance.id):
        if not a.repaid:
            owed += a.amount
        if not a.repaid or a.advance_date >= first or (a.repaid_at and a.repaid_at.date() >= first):
            rows.append((a, settled.get(a.repaid_at) if a.repaid else None))
    other = sum(r.advance_deduction or 0 for r in PayrollRecord.query.filter_by(employee_id=rec.employee_id, paid=False) if r.id != rec.id)
    free = max(0, owed - other)
    return {"rows": rows, "owed": owed, "other": other, "free": free,
            "over": 0 if rec.paid else max(0, (rec.advance_deduction or 0) - free)}


# ──────────────── Attendance ────────────────
@payroll_bp.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    employees = Employee.query.filter_by(active=True).order_by(Employee.name).all()
    sel_date = request.args.get("date", date.today().isoformat())
    try:
        sel = date.fromisoformat(sel_date)
    except ValueError:
        sel = date.today()

    price = meal_price(sel)
    if request.method == "POST":
        for emp in employees:
            status = request.form.get(f"status_{emp.id}", "present")
            meal   = price if emp.meals and status in MEAL_STATUS else 0
            ot_h   = float(request.form.get(f"ot_{emp.id}", 0) or 0)
            note   = request.form.get(f"note_{emp.id}", "")
            a = Attendance.query.filter_by(employee_id=emp.id, date=sel).first()
            if a:
                a.status   = status
                a.ot_hours = ot_h
                a.meal     = meal
                a.note     = note
            else:
                db.session.add(Attendance(employee_id=emp.id, date=sel,
                                          status=status, ot_hours=ot_h, meal=meal, note=note))

            # Auto-expense for daily-wage employees
            if emp.pay_type == 'daily' and emp.daily_rate and emp.daily_rate > 0:
                # Remove existing auto-expense for this employee+date (re-save safe)
                Expense.query.filter_by(
                    employee_id=emp.id, date=sel, category="ຄ່າແຮງງານລາຍວັນ"
                ).delete()
                if status == 'present':
                    db.session.add(Expense(
                        category="ຄ່າແຮງງານລາຍວັນ",
                        amount=emp.daily_rate,
                        note=f"ຈ່າຍເງິນລາຍວັນໃຫ້ {emp.name}",
                        date=sel,
                        employee_id=emp.id,
                    ))

        # ຄ່າເຂົ້າ: ລາຍຈ່າຍ 1 ແຖວຕໍ່ມື້, ບັນທຶກຄືນແລ້ວປ່ຽນຕາມ
        db.session.flush()
        eaters = Attendance.query.filter(Attendance.date == sel, Attendance.meal > 0).all()
        Expense.query.filter_by(date=sel, category=MEAL_CAT).delete()
        done = "ບັນທຶກການເຂົ້າວຽກສໍາເລັດ"
        if eaters:
            total = sum(a.meal for a in eaters)
            db.session.add(Expense(category=MEAL_CAT, amount=total, date=sel, note=f"{len(eaters)} ຄົນ × {price:,.0f}"))
            done += f". ຄ່າເຂົ້າ {len(eaters)} ຄົນ = {total:,.0f} ກີບ ລົງລາຍຈ່າຍແລ້ວ"
        db.session.commit()
        flash(done, "success")
        return redirect(url_for("payroll.attendance", date=sel_date))

    records = {a.employee_id: a
               for a in Attendance.query.filter_by(date=sel).all()}
    return render_template("payroll/attendance.html",
                           employees=employees, records=records,
                           sel_date=sel_date, meal_price=price, meal_status=MEAL_STATUS)


# ──────────────── Payroll list ────────────────
@payroll_bp.route("/")
@login_required
def index():
    year  = int(request.args.get("year",  date.today().year))
    month = int(request.args.get("month", date.today().month))
    records = PayrollRecord.query.filter_by(year=year, month=month)\
        .join(Employee).order_by(Employee.name).all()
    employees = Employee.query.filter_by(active=True).order_by(Employee.name).all()
    over = {r.id: advance_status(r)["over"] for r in records if not r.paid and r.advance_deduction}
    return render_template("payroll/index.html",
                           records=records, employees=employees, over=over,
                           year=year, month=month)


# ──────────────── Generate payroll for month ────────────────
@payroll_bp.route("/generate", methods=["POST"])
@login_required
def generate():
    year  = int(request.form.get("year",  date.today().year))
    month = int(request.form.get("month", date.today().month))

    employees = Employee.query.filter_by(active=True).all()
    for emp in employees:
        if emp.pay_type == "daily":  # ຈ່າຍແລ້ວຕອນບັນທຶກການເຂົ້າວຽກ
            continue
        existing = PayrollRecord.query.filter_by(
            employee_id=emp.id, year=year, month=month).first()
        if existing:
            continue

        # Count attendance for this month
        att_list = Attendance.query.filter_by(employee_id=emp.id)\
            .filter(db.extract("year",  Attendance.date) == year)\
            .filter(db.extract("month", Attendance.date) == month).all()

        absent_days = sum(1 for a in att_list if a.status in ("absent",))
        ot_hours    = sum(a.ot_hours for a in att_list)

        # Sum all unrepaid advances for this employee taken up to end of this month
        last_day = date(year, month, calendar.monthrange(year, month)[1])
        advance_total = db.session.query(
            db.func.coalesce(db.func.sum(SalaryAdvance.amount), 0)
        ).filter(
            SalaryAdvance.employee_id == emp.id,
            SalaryAdvance.repaid == False,
            SalaryAdvance.advance_date <= last_day,
        ).scalar() or 0
        # Advances already deducted in other payroll records that are not paid yet
        pending = db.session.query(
            db.func.coalesce(db.func.sum(PayrollRecord.advance_deduction), 0)
        ).filter_by(employee_id=emp.id, paid=False).scalar() or 0

        rec = PayrollRecord(
            employee_id=emp.id, year=year, month=month,
            base_salary=emp.base_salary,
            absent_days=absent_days,
            ot_hours=ot_hours,
            ot_rate=emp.ot_rate,
            advance_deduction=max(0, advance_total - pending),
        )
        rec.calc_net()
        db.session.add(rec)

    db.session.commit()
    flash(f"ສ້າງໃບເງິນເດືອນ {month}/{year} ສໍາເລັດ", "success")
    return redirect(url_for("payroll.index", year=year, month=month))


# ──────────────── Edit single payroll record ────────────────
@payroll_bp.route("/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def edit(rid):
    rec = PayrollRecord.query.get_or_404(rid)
    if request.method == "POST":
        rec.base_salary       = float(request.form.get("base_salary", rec.base_salary) or 0)
        rec.absent_days       = int(request.form.get("absent_days", rec.absent_days) or 0)
        rec.ot_hours          = float(request.form.get("ot_hours", rec.ot_hours) or 0)
        rec.ot_rate           = float(request.form.get("ot_rate", rec.ot_rate) or 0)
        rec.bonus             = float(request.form.get("bonus", rec.bonus) or 0)
        rec.other_deductions  = float(request.form.get("other_deductions", rec.other_deductions) or 0)
        rec.advance_deduction = float(request.form.get("advance_deduction", rec.advance_deduction) or 0)
        rec.note              = request.form.get("note", "")
        rec.calc_net()
        db.session.commit()
        flash("ອັບເດດສໍາເລັດ", "success")
        return redirect(url_for("payroll.index", year=rec.year, month=rec.month))
    return render_template("payroll/edit.html", rec=rec, salary_days=SALARY_DAYS, adv=advance_status(rec), lao=timedelta(hours=7))


# ──────────────── Mark paid ────────────────
@payroll_bp.route("/<int:rid>/pay", methods=["POST"])
@login_required
def mark_paid(rid):
    from datetime import datetime, timezone
    rec = PayrollRecord.query.get_or_404(rid)
    if rec.paid:
        return redirect(url_for("payroll.index", year=rec.year, month=rec.month))
    now = datetime.now(timezone.utc)

    # Settle advances oldest first, only up to the amount actually deducted
    if rec.advance_deduction and rec.advance_deduction > 0:
        # ບໍ່ຈຳກັດວັນທີ: ຖ້າຈ່າຍໃບເດືອນຫຼັງກ່ອນ ມັນຫັກລາຍການເກົ່າສຸດໄປແລ້ວ, ໃບເດືອນກ່ອນຈຶ່ງຕ້ອງຫັກລາຍການທີ່ເຫຼືອ
        advances = SalaryAdvance.query.filter(
            SalaryAdvance.employee_id == rec.employee_id,
            SalaryAdvance.repaid == False,
        ).order_by(SalaryAdvance.advance_date, SalaryAdvance.id).all()
        left = rec.advance_deduction
        owed = sum(a.amount for a in advances)
        if left > owed + 0.01:
            flash(f"ຍັງຈ່າຍບໍ່ໄດ້: ໃບນີ້ຈະຫັກເບີກລ່ວງໜ້າ {left:,.0f} ແຕ່ຍັງຄ້າງພຽງ {owed:,.0f} (ຕ່າງ {left - owed:,.0f} ກີບ). ກວດລາຍການເບີກກ່ອນ", "danger")
            return redirect(url_for("payroll.edit", rid=rec.id))
        for adv in advances:
            if left <= 0.01:
                break
            if adv.amount > left + 0.01:
                # ຫັກໄດ້ບາງສ່ວນ: ແຍກສ່ວນທີ່ຫັກແລ້ວອອກ, ສ່ວນທີ່ເຫຼືອຍັງຄ້າງ
                adv.amount -= left
                db.session.add(SalaryAdvance(
                    employee_id=adv.employee_id, amount=left, reason=adv.reason,
                    advance_date=adv.advance_date, note=adv.note,
                    repaid=True, repaid_at=now))
                break
            left -= adv.amount
            adv.repaid    = True
            adv.repaid_at = now

    rec.paid    = True
    rec.paid_at = now
    db.session.commit()
    flash("ບັນທຶກການຈ່າຍເງິນເດືອນສໍາເລັດ", "success")
    return redirect(url_for("payroll.index", year=rec.year, month=rec.month))
