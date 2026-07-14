from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="admin")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Settings(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(200), default="Your Company Name")
    company_address = db.Column(db.String(300), default="")
    currency_label = db.Column(db.String(10), default="Rs.")
    working_days_per_month = db.Column(db.Integer, default=26)


class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    employees = db.relationship("Employee", backref="department", lazy=True)


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(30))
    designation = db.Column(db.String(120))
    department_id = db.Column(db.Integer, db.ForeignKey("department.id"))
    date_of_joining = db.Column(db.Date)
    date_of_leaving = db.Column(db.Date, nullable=True)
    pan = db.Column(db.String(20))
    uan = db.Column(db.String(30))
    bank_account = db.Column(db.String(40))
    bank_name = db.Column(db.String(120))
    status = db.Column(db.String(20), default="Active")

    salary_structures = db.relationship(
        "SalaryStructure",
        backref="employee",
        lazy=True,
        order_by="desc(SalaryStructure.effective_from)",
        cascade="all, delete-orphan",
    )
    attendance_records = db.relationship(
        "Attendance", backref="employee", lazy=True, cascade="all, delete-orphan"
    )
    leave_requests = db.relationship(
        "LeaveRequest", backref="employee", lazy=True, cascade="all, delete-orphan"
    )
    payslips = db.relationship(
        "Payslip", backref="employee", lazy=True, cascade="all, delete-orphan"
    )

    @property
    def current_salary(self):
        return self.salary_structures[0] if self.salary_structures else None


class SalaryStructure(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    basic = db.Column(db.Float, default=0)
    hra = db.Column(db.Float, default=0)
    conveyance = db.Column(db.Float, default=0)
    medical = db.Column(db.Float, default=0)
    special_allowance = db.Column(db.Float, default=0)
    pf_percent = db.Column(db.Float, default=12.0)
    professional_tax = db.Column(db.Float, default=200.0)
    tds = db.Column(db.Float, default=0)
    effective_from = db.Column(db.Date, default=date.today)

    @property
    def gross(self):
        return (self.basic or 0) + (self.hra or 0) + (self.conveyance or 0) + \
               (self.medical or 0) + (self.special_allowance or 0)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default="Present")  # Present/Absent/Leave/Half Day/Holiday
    __table_args__ = (db.UniqueConstraint("employee_id", "date", name="uq_emp_date"),)


class LeaveRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    leave_type = db.Column(db.String(30), default="Casual")
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255))
    status = db.Column(db.String(20), default="Pending")  # Pending/Approved/Rejected
    applied_on = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1


class PayrollRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    month = db.Column(db.Integer, nullable=False)
    year = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), default="Finalized")
    run_date = db.Column(db.DateTime, default=datetime.utcnow)
    payslips = db.relationship(
        "Payslip", backref="payroll_run", lazy=True, cascade="all, delete-orphan"
    )
    __table_args__ = (db.UniqueConstraint("month", "year", name="uq_month_year"),)


class Payslip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    payroll_run_id = db.Column(db.Integer, db.ForeignKey("payroll_run.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    basic = db.Column(db.Float, default=0)
    hra = db.Column(db.Float, default=0)
    conveyance = db.Column(db.Float, default=0)
    medical = db.Column(db.Float, default=0)
    special_allowance = db.Column(db.Float, default=0)
    gross_earnings = db.Column(db.Float, default=0)
    pf = db.Column(db.Float, default=0)
    professional_tax = db.Column(db.Float, default=0)
    tds = db.Column(db.Float, default=0)
    total_deductions = db.Column(db.Float, default=0)
    net_pay = db.Column(db.Float, default=0)
    days_paid = db.Column(db.Float, default=0)
    total_days = db.Column(db.Integer, default=0)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
