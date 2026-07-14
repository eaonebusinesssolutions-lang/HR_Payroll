"""
Payslip PDF generation.

Built with reportlab's Platypus layer (Table/Paragraph) instead of manual
coordinate placement (doc.text(x, y, ...) style). Platypus wraps text inside
its column width automatically and grows row heights to fit, so a long
employee name, address, or designation can never collide with a neighbouring
cell or the next row -- this is what caused the overlapping text in the
earlier single-file HTML/jsPDF version. Keep using Paragraph cells inside
Tables for any future additions to this layout, not raw text-at-coordinates.

Currency is rendered as a plain-text label (e.g. "Rs.") rather than a symbol
like the Rupee sign, because reportlab's built-in Helvetica font does not
include that glyph either (same failure mode as jsPDF's core fonts).
"""

import calendar
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#1b3a5c")
NAVY_DARK = colors.HexColor("#12283f")
LIGHT = colors.HexColor("#f8fafc")
TOTALS_BG = colors.HexColor("#edf2f7")
BORDER = colors.HexColor("#d9e1ea")
MUTED = colors.HexColor("#64748b")
TEXT = colors.HexColor("#22303f")

_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n):
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")


def _three_digits(n):
    if n < 100:
        return _two_digits(n)
    return _ONES[n // 100] + " Hundred" + (" " + _two_digits(n % 100) if n % 100 else "")


def number_to_words_indian(num):
    """Convert an integer to words using the Indian numbering system (Crore/Lakh)."""
    num = int(num)
    if num == 0:
        return "Zero"
    negative = num < 0
    num = abs(num)
    crore, num = divmod(num, 10000000)
    lakh, num = divmod(num, 100000)
    thousand, num = divmod(num, 1000)
    rest = num
    parts = []
    if crore:
        parts.append(_three_digits(crore) + " Crore")
    if lakh:
        parts.append(_three_digits(lakh) + " Lakh")
    if thousand:
        parts.append(_three_digits(thousand) + " Thousand")
    if rest:
        parts.append(_three_digits(rest))
    return ("Minus " if negative else "") + " ".join(parts)


def _money(v):
    return "{:,.2f}".format(v or 0)


def generate_payslip_pdf(payslip, settings):
    """Return a BytesIO containing the rendered payslip PDF for one Payslip row."""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm,
        title="Payslip",
    )
    styles = getSampleStyleSheet()
    story = []

    emp = payslip.employee
    month_name = calendar.month_name[payslip.payroll_run.month]
    cur = settings.currency_label or "Rs."

    # ---- Header -----------------------------------------------------
    title_style = ParagraphStyle("title", parent=styles["Normal"], fontSize=16,
                                  leading=19, textColor=colors.white,
                                  alignment=TA_CENTER, fontName="Helvetica-Bold")
    addr_style = ParagraphStyle("addr", parent=styles["Normal"], fontSize=9.5,
                                 leading=12, textColor=colors.white, alignment=TA_CENTER)
    period_style = ParagraphStyle("period", parent=styles["Normal"], fontSize=10.5,
                                   leading=13, textColor=colors.white, alignment=TA_CENTER,
                                   fontName="Helvetica-Bold", spaceBefore=3)

    header_rows = [[Paragraph(settings.company_name or "Company Name", title_style)]]
    if settings.company_address:
        header_rows.append([Paragraph(settings.company_address, addr_style)])
    header_rows.append(
        [Paragraph(f"PAYSLIP FOR {month_name.upper()} {payslip.payroll_run.year}", period_style)]
    )
    header_tbl = Table(header_rows, colWidths=[180 * mm])
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY_DARK),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
        ("TOPPADDING", (0, 1), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -2), 2),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 8 * mm))

    # ---- Employee details --------------------------------------------
    label_style = ParagraphStyle("lbl", parent=styles["Normal"], fontSize=8.5,
                                  leading=10.5, textColor=MUTED, fontName="Helvetica-Bold")
    value_style = ParagraphStyle("val", parent=styles["Normal"], fontSize=9.5,
                                  leading=11.5, textColor=TEXT)

    def fmt_date(d):
        return d.strftime("%d-%b-%Y") if d else "-"

    emp_rows_raw = [
        ("Employee Name", emp.name, "Employee ID", emp.employee_code),
        ("Designation", emp.designation or "-", "Department",
         emp.department.name if emp.department else "-"),
        ("Date of Joining", fmt_date(emp.date_of_joining), "Days Paid",
         f"{payslip.days_paid:g}/{payslip.total_days}"),
        ("PAN", emp.pan or "-", "UAN / PF No.", emp.uan or "-"),
        ("Bank Account No.", emp.bank_account or "-", "Bank Name", emp.bank_name or "-"),
    ]
    emp_table_data = [
        [Paragraph(l1, label_style), Paragraph(str(v1), value_style),
         Paragraph(l2, label_style), Paragraph(str(v2), value_style)]
        for l1, v1, l2, v2 in emp_rows_raw
    ]
    emp_table = Table(emp_table_data, colWidths=[30 * mm, 60 * mm, 30 * mm, 60 * mm])
    emp_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(emp_table)
    story.append(Spacer(1, 8 * mm))

    # ---- Earnings & deductions ----------------------------------------
    head_style = ParagraphStyle("eh", parent=styles["Normal"], fontSize=9.5,
                                 leading=11.5, textColor=colors.white, fontName="Helvetica-Bold")
    row_style = ParagraphStyle("row", parent=styles["Normal"], fontSize=9.5,
                                leading=11.5, textColor=TEXT)
    row_right = ParagraphStyle("rowr", parent=row_style, alignment=TA_RIGHT)
    bold_row = ParagraphStyle("boldrow", parent=row_style, fontName="Helvetica-Bold")
    bold_right = ParagraphStyle("boldright", parent=bold_row, alignment=TA_RIGHT)

    earnings = [
        ("Basic Salary", payslip.basic),
        ("House Rent Allowance", payslip.hra),
        ("Conveyance Allowance", payslip.conveyance),
        ("Medical Allowance", payslip.medical),
        ("Special Allowance", payslip.special_allowance),
    ]
    deductions = [
        ("Provident Fund", payslip.pf),
        ("Professional Tax", payslip.professional_tax),
        ("Income Tax (TDS)", payslip.tds),
        (None, None),
        (None, None),
    ]

    ed_data = [[
        Paragraph("EARNINGS", head_style), Paragraph(f"AMOUNT ({cur})", head_style),
        Paragraph("DEDUCTIONS", head_style), Paragraph(f"AMOUNT ({cur})", head_style),
    ]]
    for (el, ev), (dl, dv) in zip(earnings, deductions):
        ed_data.append([
            Paragraph(el, row_style),
            Paragraph(_money(ev), row_right),
            Paragraph(dl, row_style) if dl else Paragraph("", row_style),
            Paragraph(_money(dv), row_right) if dv is not None else Paragraph("", row_right),
        ])
    ed_data.append([
        Paragraph("Gross Earnings", bold_row), Paragraph(_money(payslip.gross_earnings), bold_right),
        Paragraph("Total Deductions", bold_row), Paragraph(_money(payslip.total_deductions), bold_right),
    ])

    ed_table = Table(ed_data, colWidths=[48 * mm, 42 * mm, 48 * mm, 42 * mm])
    ed_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("BACKGROUND", (0, -1), (-1, -1), TOTALS_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(ed_table)
    story.append(Spacer(1, 8 * mm))

    # ---- Net pay --------------------------------------------------------
    net_label_style = ParagraphStyle("netl", parent=styles["Normal"], fontSize=12,
                                      leading=15, textColor=colors.white, fontName="Helvetica-Bold")
    net_value_style = ParagraphStyle("netr", parent=net_label_style, fontSize=14, alignment=TA_RIGHT)
    words_style = ParagraphStyle("words", parent=styles["Normal"], fontSize=8.5,
                                  leading=10.5, textColor=colors.white)

    net_words = number_to_words_indian(round(payslip.net_pay)) + " Only"
    net_table = Table([
        [Paragraph("NET PAY", net_label_style), Paragraph(f"{cur} {_money(payslip.net_pay)}", net_value_style)],
        [Paragraph(f"In Words: {cur} {net_words}", words_style), ""],
    ], colWidths=[90 * mm, 90 * mm])
    net_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY_DARK),
        ("SPAN", (0, 1), (-1, 1)),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(net_table)
    story.append(Spacer(1, 6 * mm))

    footer_style = ParagraphStyle("footer", parent=styles["Normal"], fontSize=8,
                                   leading=10, textColor=MUTED, alignment=TA_CENTER,
                                   fontName="Helvetica-Oblique")
    story.append(Paragraph("This is a computer-generated payslip and does not require a signature.",
                            footer_style))

    doc.build(story)
    buf.seek(0)
    return buf
