import calendar
import os
from datetime import date, datetime
from functools import wraps

from flask import (Flask, flash, redirect, render_template, request,
                    send_file, session, url_for)

from models import (Attendance, Department, Employee, LeaveRequest,
                     Payslip, PayrollRun, SalaryStructure, Settings, User, db)
from pdf_generator import generate_payslip_pdf

basedir = os.path.abspath(os.path.dirname(__file__))
instance_dir = os.path.join(basedir, "instance")
os.makedirs(instance_dir, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")

db_url = os.environ.get("DATABASE_URL", "sqlite:///" + os.path.join(instance_dir, "hr_payroll.db"))
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

DEFAULT_ADMIN_USER = os.environ.get("DEFAULT_ADMIN_USER", "admin")
DEFAULT_ADMIN_PASSWORD = os.environ.get("DEFAULT_ADMIN_PASSWORD", "admin123")

MONTH_NAMES = list(calendar.month_name)[1:]

STATUS_CHOICES = ["Present", "Absent", "Leave", "Half Day", "Holiday"]
LEAVE_TYPES = ["Casual", "Sick", "Earned", "Unpaid"]


def _heal_sqlite_file_if_corrupt():
    """If DATABASE_URL points at a local sqlite file that exists but is
    unreadable (e.g. left over from an interrupted write), remove it so
    create_all() can start fresh instead of the app refusing to boot."""
    if not db_url.startswith("sqlite:///"):
        return
    db_path = db_url.replace("sqlite:///", "", 1)
    if not os.path.exists(db_path):
        return
    import sqlite3
    try:
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA schema_version")
        conn.close()
    except sqlite3.DatabaseError:
        for path in (db_path, db_path + "-journal", db_path + "-wal", db_path + "-shm"):
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass


def bootstrap():
    _heal_sqlite_file_if_corrupt()
    db.create_all()
    if not Settings.query.first():
        db.session.add(Settings())
    if not User.query.first():
        u = User(username=DEFAULT_ADMIN_USER, role="admin")
        u.set_password(DEFAULT_ADMIN_PASSWORD)
        db.session.add(u)
    db.session.commit()


with app.app_context():
    bootstrap()


def get_settings():
    s = Settings.query.first()
    if not s:
        s = Settings()
        db.session.add(s)
        db.session.commit()
    return s


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper


@app.context_processor
def inject_globals():
    today = date.today()
    return dict(settings=get_settings(), current_year=today.year, current_month=today.month)


def parse_date(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


# ---------------------------------------------------------------- auth ----
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session["user_id"] = user.id
            session["username"] = user.username
            flash("Welcome back, " + user.username + ".", "success")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ------------------------------------------------------------ dashboard ---
@app.route("/")
@login_required
def dashboard():
    employee_count = Employee.query.filter_by(status="Active").count()
    department_count = Department.query.count()
    pending_leaves = LeaveRequest.query.filter_by(status="Pending").count()
    latest_run = PayrollRun.query.order_by(PayrollRun.year.desc(), PayrollRun.month.desc()).first()
    recent_employees = Employee.query.order_by(Employee.id.desc()).limit(5).all()
    return render_template(
        "dashboard.html",
        employee_count=employee_count,
        department_count=department_count,
        pending_leaves=pending_leaves,
        latest_run=latest_run,
        recent_employees=recent_employees,
        month_names=MONTH_NAMES,
    )


# ------------------------------------------------------------ employees ---
@app.route("/employees")
@login_required
def employees_list():
    q = request.args.get("q", "").strip()
    query = Employee.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Employee.name.ilike(like), Employee.employee_code.ilike(like)))
    employees = query.order_by(Employee.name).all()
    return render_template("employees_list.html", employees=employees, q=q)


@app.route("/employees/new", methods=["GET", "POST"])
@login_required
def employee_new():
    departments = Department.query.order_by(Department.name).all()
    if request.method == "POST":
        emp = Employee(
            employee_code=request.form["employee_code"].strip(),
            name=request.form["name"].strip(),
            email=request.form.get("email", "").strip(),
            phone=request.form.get("phone", "").strip(),
            designation=request.form.get("designation", "").strip(),
            department_id=request.form.get("department_id") or None,
            date_of_joining=parse_date(request.form.get("date_of_joining")),
            pan=request.form.get("pan", "").strip(),
            uan=request.form.get("uan", "").strip(),
            bank_account=request.form.get("bank_account", "").strip(),
            bank_name=request.form.get("bank_name", "").strip(),
            status="Active",
        )
        db.session.add(emp)
        try:
            db.session.commit()
            flash(f"Employee {emp.name} added.", "success")
            return redirect(url_for("employee_detail", employee_id=emp.id))
        except Exception:
            db.session.rollback()
            flash("Could not save employee - check that the Employee ID is unique.", "error")
    return render_template("employee_form.html", employee=None, departments=departments)


@app.route("/employees/<int:employee_id>")
@login_required
def employee_detail(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    payslips = (
        Payslip.query.filter_by(employee_id=emp.id)
        .join(PayrollRun)
        .order_by(PayrollRun.year.desc(), PayrollRun.month.desc())
        .all()
    )
    leaves = LeaveRequest.query.filter_by(employee_id=emp.id).order_by(LeaveRequest.start_date.desc()).all()
    return render_template(
        "employee_detail.html", employee=emp, payslips=payslips, leaves=leaves, month_names=MONTH_NAMES
    )


@app.route("/employees/<int:employee_id>/edit", methods=["GET", "POST"])
@login_required
def employee_edit(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    departments = Department.query.order_by(Department.name).all()
    if request.method == "POST":
        emp.employee_code = request.form["employee_code"].strip()
        emp.name = request.form["name"].strip()
        emp.email = request.form.get("email", "").strip()
        emp.phone = request.form.get("phone", "").strip()
        emp.designation = request.form.get("designation", "").strip()
        emp.department_id = request.form.get("department_id") or None
        emp.date_of_joining = parse_date(request.form.get("date_of_joining"))
        emp.date_of_leaving = parse_date(request.form.get("date_of_leaving"))
        emp.pan = request.form.get("pan", "").strip()
        emp.uan = request.form.get("uan", "").strip()
        emp.bank_account = request.form.get("bank_account", "").strip()
        emp.bank_name = request.form.get("bank_name", "").strip()
        emp.status = request.form.get("status", "Active")
        try:
            db.session.commit()
            flash("Employee updated.", "success")
            return redirect(url_for("employee_detail", employee_id=emp.id))
        except Exception:
            db.session.rollback()
            flash("Could not update employee - check that the Employee ID is unique.", "error")
    return render_template("employee_form.html", employee=emp, departments=departments)


@app.route("/employees/<int:employee_id>/salary", methods=["GET", "POST"])
@login_required
def employee_salary(employee_id):
    emp = Employee.query.get_or_404(employee_id)
    if request.method == "POST":
        s = SalaryStructure(
            employee_id=emp.id,
            basic=float(request.form.get("basic") or 0),
            hra=float(request.form.get("hra") or 0),
            conveyance=float(request.form.get("conveyance") or 0),
            medical=float(request.form.get("medical") or 0),
            special_allowance=float(request.form.get("special_allowance") or 0),
            pf_percent=float(request.form.get("pf_percent") or 0),
            professional_tax=float(request.form.get("professional_tax") or 0),
            tds=float(request.form.get("tds") or 0),
            effective_from=parse_date(request.form.get("effective_from")) or date.today(),
        )
        db.session.add(s)
        db.session.commit()
        flash("Salary structure saved.", "success")
        return redirect(url_for("employee_detail", employee_id=emp.id))
    return render_template("salary_form.html", employee=emp, current=emp.current_salary)


# ---------------------------------------------------------- departments ---
@app.route("/departments", methods=["GET", "POST"])
@login_required
def departments():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            if Department.query.filter_by(name=name).first():
                flash("A department with that name already exists.", "error")
            else:
                db.session.add(Department(name=name))
                db.session.commit()
                flash(f"Department '{name}' added.", "success")
        return redirect(url_for("departments"))
    depts = Department.query.order_by(Department.name).all()
    return render_template("departments.html", departments=depts)


# ----------------------------------------------------------- attendance ---
@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    today = date.today()
    sel_date = parse_date(request.args.get("date")) or today
    if request.method == "POST":
        sel_date = parse_date(request.form.get("date")) or today
        for key, value in request.form.items():
            if key.startswith("status_"):
                emp_id = int(key.split("_", 1)[1])
                record = Attendance.query.filter_by(employee_id=emp_id, date=sel_date).first()
                if not record:
                    record = Attendance(employee_id=emp_id, date=sel_date)
                    db.session.add(record)
                record.status = value
        db.session.commit()
        flash(f"Attendance saved for {sel_date.strftime('%d-%b-%Y')}.", "success")
        return redirect(url_for("attendance", date=sel_date.isoformat()))

    employees = Employee.query.filter_by(status="Active").order_by(Employee.name).all()
    records = {r.employee_id: r.status for r in Attendance.query.filter_by(date=sel_date).all()}
    return render_template(
        "attendance.html", employees=employees, records=records, sel_date=sel_date,
        status_choices=STATUS_CHOICES,
    )


# ---------------------------------------------------------------- leave ---
@app.route("/leave", methods=["GET", "POST"])
@login_required
def leave_list():
    if request.method == "POST":
        lr = LeaveRequest(
            employee_id=int(request.form["employee_id"]),
            leave_type=request.form.get("leave_type", "Casual"),
            start_date=parse_date(request.form["start_date"]),
            end_date=parse_date(request.form["end_date"]),
            reason=request.form.get("reason", "").strip(),
            status="Pending",
        )
        db.session.add(lr)
        db.session.commit()
        flash("Leave request submitted.", "success")
        return redirect(url_for("leave_list"))

    status_filter = request.args.get("status", "")
    query = LeaveRequest.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    leaves = query.order_by(LeaveRequest.applied_on.desc()).all()
    employees = Employee.query.filter_by(status="Active").order_by(Employee.name).all()
    return render_template(
        "leave_list.html", leaves=leaves, employees=employees, status_filter=status_filter,
        leave_types=LEAVE_TYPES,
    )


@app.route("/leave/<int:leave_id>/<action>", methods=["POST"])
@login_required
def leave_action(leave_id, action):
    lr = LeaveRequest.query.get_or_404(leave_id)
    if action == "approve":
        lr.status = "Approved"
        # mirror approved leave days into attendance so payroll proration picks them up
        cur = lr.start_date
        while cur <= lr.end_date:
            record = Attendance.query.filter_by(employee_id=lr.employee_id, date=cur).first()
            if not record:
                record = Attendance(employee_id=lr.employee_id, date=cur)
                db.session.add(record)
            record.status = "Leave" if lr.leave_type != "Unpaid" else "Absent"
            cur = date.fromordinal(cur.toordinal() + 1)
    elif action == "reject":
        lr.status = "Rejected"
    db.session.commit()
    flash(f"Leave request {lr.status.lower()}.", "success")
    return redirect(url_for("leave_list"))


# ------------------------------------------------------------- payroll ----
def compute_payslip_values(employee, salary, month, year):
    total_days = calendar.monthrange(year, month)[1]
    records = Attendance.query.filter(
        Attendance.employee_id == employee.id,
        db.extract("month", Attendance.date) == month,
        db.extract("year", Attendance.date) == year,
    ).all()

    day_value = {"Present": 1, "Half Day": 0.5, "Holiday": 1, "Leave": 1, "Absent": 0}
    marked_dates = set()
    days_paid = 0.0
    for r in records:
        marked_dates.add(r.date)
        days_paid += day_value.get(r.status, 1)
    unmarked_days = total_days - len(marked_dates)
    days_paid += max(unmarked_days, 0)  # unmarked days assumed present

    ratio = (days_paid / total_days) if total_days else 1
    basic = round((salary.basic or 0) * ratio, 2)
    hra = round((salary.hra or 0) * ratio, 2)
    conveyance = round((salary.conveyance or 0) * ratio, 2)
    medical = round((salary.medical or 0) * ratio, 2)
    special = round((salary.special_allowance or 0) * ratio, 2)
    gross = round(basic + hra + conveyance + medical + special, 2)
    pf = round(basic * (salary.pf_percent or 0) / 100, 2)
    prof_tax = salary.professional_tax or 0
    tds = salary.tds or 0
    total_ded = round(pf + prof_tax + tds, 2)
    net = round(gross - total_ded, 2)
    return dict(
        basic=basic, hra=hra, conveyance=conveyance, medical=medical, special_allowance=special,
        gross_earnings=gross, pf=pf, professional_tax=prof_tax, tds=tds,
        total_deductions=total_ded, net_pay=net, days_paid=days_paid, total_days=total_days,
    )


@app.route("/payroll")
@login_required
def payroll_list():
    runs = PayrollRun.query.order_by(PayrollRun.year.desc(), PayrollRun.month.desc()).all()
    return render_template("payroll_list.html", runs=runs, month_names=MONTH_NAMES)


@app.route("/payroll/run", methods=["POST"])
@login_required
def payroll_run_create():
    month = int(request.form["month"])
    year = int(request.form["year"])
    if PayrollRun.query.filter_by(month=month, year=year).first():
        flash(f"A payroll run for {MONTH_NAMES[month-1]} {year} already exists.", "error")
        return redirect(url_for("payroll_list"))

    run = PayrollRun(month=month, year=year)
    db.session.add(run)
    db.session.flush()

    employees = Employee.query.filter_by(status="Active").all()
    created = 0
    skipped = []
    for emp in employees:
        salary = emp.current_salary
        if not salary:
            skipped.append(emp.name)
            continue
        values = compute_payslip_values(emp, salary, month, year)
        db.session.add(Payslip(payroll_run_id=run.id, employee_id=emp.id, **values))
        created += 1
    db.session.commit()

    msg = f"Payroll run created for {MONTH_NAMES[month-1]} {year} with {created} payslip(s)."
    if skipped:
        msg += " Skipped (no salary structure): " + ", ".join(skipped)
    flash(msg, "success")
    return redirect(url_for("payroll_detail", run_id=run.id))


@app.route("/payroll/<int:run_id>")
@login_required
def payroll_detail(run_id):
    run = PayrollRun.query.get_or_404(run_id)
    payslips = Payslip.query.filter_by(payroll_run_id=run.id).join(Employee).order_by(Employee.name).all()
    total_net = sum(p.net_pay for p in payslips)
    return render_template(
        "payroll_run_detail.html", run=run, payslips=payslips, total_net=total_net,
        month_names=MONTH_NAMES,
    )


@app.route("/payslip/<int:payslip_id>/pdf")
@login_required
def payslip_pdf(payslip_id):
    ps = Payslip.query.get_or_404(payslip_id)
    settings = get_settings()
    buf = generate_payslip_pdf(ps, settings)
    filename = "Payslip_{}_{}_{}.pdf".format(
        ps.employee.name.replace(" ", "_"), MONTH_NAMES[ps.payroll_run.month - 1], ps.payroll_run.year
    )
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=filename)


# -------------------------------------------------------------- settings --
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings_page():
    s = get_settings()
    if request.method == "POST":
        s.company_name = request.form.get("company_name", "").strip() or "Your Company Name"
        s.company_address = request.form.get("company_address", "").strip()
        s.currency_label = request.form.get("currency_label", "").strip() or "Rs."
        s.working_days_per_month = int(request.form.get("working_days_per_month") or 26)
        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("settings_page"))
    return render_template("settings.html", s=s)


@app.route("/account/password", methods=["POST"])
@login_required
def change_password():
    user = User.query.get(session["user_id"])
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    if not user.check_password(current):
        flash("Current password is incorrect.", "error")
    elif len(new) < 6:
        flash("New password must be at least 6 characters.", "error")
    else:
        user.set_password(new)
        db.session.commit()
        flash("Password updated.", "success")
    return redirect(url_for("settings_page"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
