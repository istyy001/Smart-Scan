import io
from datetime import date, datetime, timedelta
from calendar import monthrange

from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, extract
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models import SalesEntry, Customer

router = APIRouter(prefix="/reports")
templates = Jinja2Templates(directory="templates")


# ==================== Daily Report ====================

@router.get("/daily", response_class=HTMLResponse)
async def daily_report(
    request: Request,
    report_date: str = None,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    target_date = date.today()
    if report_date:
        try:
            target_date = datetime.strptime(report_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    entries = db.query(SalesEntry).filter(
        SalesEntry.date == target_date
    ).order_by(SalesEntry.serial_no).all()

    total_quantity = sum(e.quantity for e in entries)
    total_amount = sum(e.total_amount for e in entries)

    return templates.TemplateResponse("daily_report.html", {
        "request": request,
        "user": user,
        "active_page": "daily_report",
        "report_date": target_date,
        "entries": entries,
        "total_quantity": total_quantity,
        "total_amount": total_amount,
    })


# ==================== Monthly Summary ====================

@router.get("/monthly", response_class=HTMLResponse)
async def monthly_summary(
    request: Request,
    month: int = None,
    year: int = None,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    today = date.today()
    if not month:
        month = today.month
    if not year:
        year = today.year

    # Date range for the month
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])

    entries = db.query(SalesEntry).filter(
        SalesEntry.date >= first_day,
        SalesEntry.date <= last_day,
    ).all()

    # Aggregate by brick type
    brick_types_ordered = ['1st Class', 'Picket', '2nd Class', 'Macadam', 'Siptin', 'Rabish', 'Adhla']
    summary = []
    grand_total_qty = 0
    grand_total_ho = 0
    grand_total_factory = 0

    for bt in brick_types_ordered:
        bt_entries = [e for e in entries if e.brick_type == bt]
        total_qty = sum(e.quantity for e in bt_entries)
        ho_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'HEAD_OFFICE')
        factory_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'FACTORY')
        unit = 'CFT' if bt in ('Macadam', 'Siptin', 'Rabish', 'Adhla') else 'PIS'

        if total_qty > 0:
            summary.append({
                'brick_type': bt,
                'quantity': total_qty,
                'unit': unit,
                'head_office': ho_qty,
                'factory': factory_qty,
            })
            grand_total_qty += total_qty
            grand_total_ho += ho_qty
            grand_total_factory += factory_qty

    return templates.TemplateResponse("monthly_summary.html", {
        "request": request,
        "user": user,
        "active_page": "monthly",
        "month": month,
        "year": year,
        "summary": summary,
        "grand_total_qty": grand_total_qty,
        "grand_total_ho": grand_total_ho,
        "grand_total_factory": grand_total_factory,
        "month_name": first_day.strftime("%B"),
    })


# ==================== Party Ledger ====================

@router.get("/ledger", response_class=HTMLResponse)
async def party_ledger(
    request: Request,
    customer: str = None,
    start_date: str = None,
    end_date: str = None,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    # Get all unique customers
    customers = db.query(Customer).order_by(Customer.name).all()

    entries = []
    total_amount = 0
    total_quantity = 0
    running_balance = 0

    if customer:
        query = db.query(SalesEntry).filter(SalesEntry.customer_name == customer)

        if start_date:
            try:
                sd = datetime.strptime(start_date, "%Y-%m-%d").date()
                query = query.filter(SalesEntry.date >= sd)
            except ValueError:
                pass
        if end_date:
            try:
                ed = datetime.strptime(end_date, "%Y-%m-%d").date()
                query = query.filter(SalesEntry.date <= ed)
            except ValueError:
                pass

        entries = query.order_by(SalesEntry.date, SalesEntry.serial_no).all()

        # Calculate running balance
        running = 0
        for e in entries:
            running += e.total_amount
            e._running_balance = running

        total_amount = sum(e.total_amount for e in entries)
        total_quantity = sum(e.quantity for e in entries)

    return templates.TemplateResponse("ledger.html", {
        "request": request,
        "user": user,
        "active_page": "ledger",
        "customers": customers,
        "selected_customer": customer or "",
        "start_date": start_date or "",
        "end_date": end_date or "",
        "entries": entries,
        "total_amount": total_amount,
        "total_quantity": total_quantity,
    })


# ==================== Excel Export ====================

@router.get("/export/daily")
async def export_daily_excel(
    request: Request,
    report_date: str = None,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    target_date = date.today()
    if report_date:
        try:
            target_date = datetime.strptime(report_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    entries = db.query(SalesEntry).filter(
        SalesEntry.date == target_date
    ).order_by(SalesEntry.serial_no).all()

    # Generate Excel
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

    wb = Workbook()
    ws = wb.active
    ws.title = target_date.strftime("%d-%m-%Y")

    # Header
    ws.merge_cells('A1:H1')
    ws['A1'] = 'H.Auto Bricks Limited'
    ws['A1'].font = Font(bold=True, size=14)
    ws['A1'].alignment = Alignment(horizontal='center')

    ws.merge_cells('A2:H2')
    ws['A2'] = 'Sales Report'
    ws['A2'].font = Font(bold=True, size=12)
    ws['A2'].alignment = Alignment(horizontal='center')

    ws.merge_cells('A3:H3')
    ws['A3'] = f'Date: {target_date.strftime("%d.%m.%Y")}'
    ws['A3'].alignment = Alignment(horizontal='center')

    # Column headers
    headers = ['Date', 'Name of Party', 'Address', 'Challan No', 'Type of Bricks', 'Quantity', 'Rate', 'Amount']
    header_fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')
    header_font = Font(bold=True, size=11)

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=5, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    # Data rows
    for i, entry in enumerate(entries, 6):
        ws.cell(row=i, column=1, value=entry.date.strftime("%d.%m.%Y"))
        ws.cell(row=i, column=2, value=entry.customer_name)
        ws.cell(row=i, column=3, value=entry.address)
        ws.cell(row=i, column=4, value=entry.challan_no)
        ws.cell(row=i, column=5, value=entry.brick_type)
        ws.cell(row=i, column=6, value=entry.quantity)
        ws.cell(row=i, column=7, value=entry.rate_without_fare)
        ws.cell(row=i, column=8, value=entry.total_amount)

    # Total row
    total_row = 6 + len(entries)
    ws.cell(row=total_row, column=5, value='TOTAL').font = Font(bold=True)
    ws.cell(row=total_row, column=6, value=sum(e.quantity for e in entries)).font = Font(bold=True)
    ws.cell(row=total_row, column=8, value=sum(e.total_amount for e in entries)).font = Font(bold=True)

    # Auto column widths
    from openpyxl.utils import get_column_letter
    for col_idx, col in enumerate(ws.columns, 1):
        max_length = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_length + 4, 30)

    # Save to buffer
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"HAB_Sales_Report_{target_date.strftime('%d-%m-%Y')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/export/monthly")
async def export_monthly_excel(
    request: Request,
    month: int = None,
    year: int = None,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    today = date.today()
    if not month:
        month = today.month
    if not year:
        year = today.year

    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])

    entries = db.query(SalesEntry).filter(
        SalesEntry.date >= first_day,
        SalesEntry.date <= last_day,
    ).order_by(SalesEntry.date, SalesEntry.serial_no).all()

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    wb = Workbook()

    # Sheet 1: Full sales report
    ws1 = wb.active
    ws1.title = f"{first_day.strftime('%b-%Y')}"

    ws1.merge_cells('A1:H1')
    ws1['A1'] = 'H.Auto Bricks Limited'
    ws1['A1'].font = Font(bold=True, size=14)
    ws1['A1'].alignment = Alignment(horizontal='center')

    ws1.merge_cells('A2:H2')
    ws1['A2'] = 'Sales Report'
    ws1['A2'].font = Font(bold=True, size=12)
    ws1['A2'].alignment = Alignment(horizontal='center')

    ws1.merge_cells('A3:H3')
    ws1['A3'] = f'Date {first_day.strftime("%d.%m.%Y")} to {last_day.strftime("%d.%m.%Y")}'
    ws1['A3'].alignment = Alignment(horizontal='center')

    headers = ['Date', 'Name of Party', 'Address', 'Challan No', 'Type of Bricks', 'Quantity', 'Rate', 'Amount']
    header_fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')

    for col, header in enumerate(headers, 1):
        cell = ws1.cell(row=5, column=col, value=header)
        cell.font = Font(bold=True)
        cell.fill = header_fill

    for i, entry in enumerate(entries, 6):
        ws1.cell(row=i, column=1, value=entry.date.strftime("%d.%m.%Y"))
        ws1.cell(row=i, column=2, value=entry.customer_name)
        ws1.cell(row=i, column=3, value=entry.address)
        ws1.cell(row=i, column=4, value=entry.challan_no)
        ws1.cell(row=i, column=5, value=entry.brick_type)
        ws1.cell(row=i, column=6, value=entry.quantity)
        ws1.cell(row=i, column=7, value=entry.rate_without_fare)
        ws1.cell(row=i, column=8, value=entry.total_amount)

    from openpyxl.utils import get_column_letter
    for col_idx, col in enumerate(ws1.columns, 1):
        max_length = max(len(str(cell.value or '')) for cell in col)
        ws1.column_dimensions[get_column_letter(col_idx)].width = min(max_length + 4, 30)

    # Sheet 2: Brick type breakdown
    ws2 = wb.create_sheet(title="Summary")
    ws2.merge_cells('A1:E1')
    ws2['A1'] = f'{first_day.strftime("%B")} -{year} All Bricks Sales Report'
    ws2['A1'].font = Font(bold=True, size=14)

    ws2['A2'] = 'Breakdown'
    ws2['A2'].font = Font(bold=True, size=12)

    summary_headers = ['Type Of Bricks', 'Quantity', 'Unit', 'Head Office', 'Factory']
    for col, h in enumerate(summary_headers, 1):
        cell = ws2.cell(row=4, column=col, value=h)
        cell.font = Font(bold=True)
        cell.fill = header_fill

    brick_types_ordered = ['1st Class', 'Picket', '2nd Class', 'Macadam', 'Siptin', 'Rabish', 'Adhla']
    row = 5
    for bt in brick_types_ordered:
        bt_entries = [e for e in entries if e.brick_type == bt]
        total_qty = sum(e.quantity for e in bt_entries)
        ho_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'HEAD_OFFICE')
        factory_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'FACTORY')
        unit = 'CFT' if bt in ('Macadam', 'Siptin', 'Rabish', 'Adhla') else 'PIS'

        ws2.cell(row=row, column=1, value=bt)
        ws2.cell(row=row, column=2, value=total_qty)
        ws2.cell(row=row, column=3, value=unit)
        ws2.cell(row=row, column=4, value=ho_qty)
        ws2.cell(row=row, column=5, value=factory_qty)
        row += 1

    for col_idx, col in enumerate(ws2.columns, 1):
        max_length = max(len(str(cell.value or '')) for cell in col)
        ws2.column_dimensions[get_column_letter(col_idx)].width = min(max_length + 4, 20)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"HAB_Sales_Report_{first_day.strftime('%b_%Y')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/export/ledger")
async def export_ledger_excel(
    request: Request,
    customer: str = "",
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    if not customer:
        return RedirectResponse(url="/reports/ledger", status_code=303)

    entries = db.query(SalesEntry).filter(
        SalesEntry.customer_name == customer
    ).order_by(SalesEntry.date, SalesEntry.serial_no).all()

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = customer[:30]

    ws.merge_cells('A1:G1')
    ws['A1'] = f'Party Ledger - {customer}'

    ws['A1'].font = Font(bold=True, size=14)

    headers = ['Date', 'Brick Type', 'Quantity', 'Rate', 'Amount', 'Payment', 'Running Balance']
    header_fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col, value=h)
        cell.font = Font(bold=True)
        cell.fill = header_fill

    running = 0
    for i, entry in enumerate(entries, 4):
        running += entry.total_amount
        ws.cell(row=i, column=1, value=entry.date.strftime("%d.%m.%Y"))
        ws.cell(row=i, column=2, value=entry.brick_type)
        ws.cell(row=i, column=3, value=entry.quantity)
        ws.cell(row=i, column=4, value=entry.rate_without_fare)
        ws.cell(row=i, column=5, value=entry.total_amount)
        ws.cell(row=i, column=6, value=entry.payment_type)
        ws.cell(row=i, column=7, value=running)

    for col_idx, col in enumerate(ws.columns, 1):
        max_length = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_length + 4, 25)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    safe_name = customer.replace(' ', '_')[:30]
    filename = f"Ledger_{safe_name}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
