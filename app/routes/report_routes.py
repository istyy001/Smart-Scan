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
from app.services.ocr import parse_memo_date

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
            target_date = parse_memo_date(report_date)
        except Exception:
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
            target_date = parse_memo_date(report_date)
        except Exception:
            pass

    entries = db.query(SalesEntry).filter(
        SalesEntry.date == target_date
    ).order_by(SalesEntry.serial_no).all()

    # Generate Excel matching client production template
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

    wb = Workbook()
    ws = wb.active
    ws.title = target_date.strftime("%d-%m-%Y")

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    # Header block
    ws.merge_cells('A1:H1')
    ws['A1'] = 'H.Auto Bricks Limited'
    ws['A1'].font = Font(name='Calibri', bold=True, size=16)
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')

    ws.merge_cells('A2:H2')
    ws['A2'] = 'Sales Report'
    ws['A2'].font = Font(name='Calibri', bold=True, size=12)
    ws['A2'].alignment = Alignment(horizontal='center', vertical='center')

    ws.merge_cells('A3:H3')
    ws['A3'] = f'Date: {target_date.strftime("%d/%m/%y")}'
    ws['A3'].font = Font(name='Calibri', size=11)
    ws['A3'].alignment = Alignment(horizontal='center', vertical='center')

    # Column headers (Row 4)
    headers = ['Date', 'Name of Party', 'Address', 'Challan No', 'Type of Bricks', 'Quantity', 'Rate without truck Fare', 'Amount']
    header_fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')
    header_font = Font(name='Calibri', bold=True, size=11)

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    if not entries:
        ws.cell(row=5, column=1, value='No sales entries for this date').font = Font(name='Calibri', italic=True)
        last_row = 5
    else:
        for i, entry in enumerate(entries, start=5):
            c1 = ws.cell(row=i, column=1, value=entry.date.strftime("%d/%m/%y"))
            c1.alignment = Alignment(horizontal='center')
            c1.border = thin_border

            c2 = ws.cell(row=i, column=2, value=entry.customer_name)
            c2.border = thin_border

            c3 = ws.cell(row=i, column=3, value=entry.address or '')
            c3.border = thin_border

            chal_val = int(entry.challan_no) if (entry.challan_no and str(entry.challan_no).isdigit()) else (entry.challan_no or '-')
            c4 = ws.cell(row=i, column=4, value=chal_val)
            c4.alignment = Alignment(horizontal='center')
            c4.border = thin_border

            c5 = ws.cell(row=i, column=5, value=entry.brick_type)
            c5.alignment = Alignment(horizontal='center')
            c5.border = thin_border

            c6 = ws.cell(row=i, column=6, value=entry.quantity)
            c6.number_format = '#,##0'
            c6.border = thin_border

            c7 = ws.cell(row=i, column=7, value=float(entry.rate_without_fare or 0))
            c7.number_format = '#,##0.00'
            c7.border = thin_border

            c8 = ws.cell(row=i, column=8, value=f"=F{i}*G{i}")
            c8.number_format = '#,##0.00'
            c8.border = thin_border

        last_row = 4 + len(entries)

    # Subtotal row
    total_row = last_row + 1
    ws.cell(row=total_row, column=5, value='Total').font = Font(name='Calibri', bold=True)
    ws.cell(row=total_row, column=5).alignment = Alignment(horizontal='center')

    c_tot_qty = ws.cell(row=total_row, column=6, value=f"=SUBTOTAL(9,F5:F{last_row})" if entries else 0)
    c_tot_qty.font = Font(name='Calibri', bold=True)
    c_tot_qty.number_format = '#,##0'
    c_tot_qty.border = thin_border

    c_tot_amt = ws.cell(row=total_row, column=8, value=f"=SUBTOTAL(9,H5:H{last_row})" if entries else 0)
    c_tot_amt.font = Font(name='Calibri', bold=True)
    c_tot_amt.number_format = '#,##0.00'
    c_tot_amt.border = thin_border

    widths = {'A': 12, 'B': 24, 'C': 18, 'D': 12, 'E': 14, 'F': 14, 'G': 22, 'H': 16}
    for col_letter, width in widths.items():
        ws.column_dimensions[col_letter].width = width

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
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

    wb = Workbook()

    # Sheet 1: Matches HAB Sales Report.xlsx
    ws1 = wb.active
    ws1.title = f"{first_day.strftime('%b-%y')}"

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    # Title block
    ws1.merge_cells('A1:H1')
    ws1['A1'] = 'H.Auto Bricks Limited'
    ws1['A1'].font = Font(name='Calibri', bold=True, size=16)
    ws1['A1'].alignment = Alignment(horizontal='center', vertical='center')

    ws1.merge_cells('A2:H2')
    ws1['A2'] = 'Sales Report'
    ws1['A2'].font = Font(name='Calibri', bold=True, size=12)
    ws1['A2'].alignment = Alignment(horizontal='center', vertical='center')

    ws1.merge_cells('A3:H3')
    ws1['A3'] = f'Date {first_day.strftime("%d/%m/%y")} to {last_day.strftime("%d/%m/%y")}'
    ws1['A3'].font = Font(name='Calibri', size=11)
    ws1['A3'].alignment = Alignment(horizontal='center', vertical='center')

    # Column headers (Row 4)
    headers = ['Date', 'Name of Party', 'Address', 'Challan No', 'Type of Bricks', 'Quantity', 'Rate without truck Fare', 'Amount']
    header_fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')
    header_font = Font(name='Calibri', bold=True, size=11)

    for col, header in enumerate(headers, 1):
        cell = ws1.cell(row=4, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    if not entries:
        ws1.cell(row=5, column=1, value='No sales entries found for this period').font = Font(name='Calibri', italic=True)
        last_row = 5
    else:
        for i, entry in enumerate(entries, start=5):
            c1 = ws1.cell(row=i, column=1, value=entry.date.strftime("%d/%m/%y"))
            c1.alignment = Alignment(horizontal='center')
            c1.border = thin_border

            c2 = ws1.cell(row=i, column=2, value=entry.customer_name)
            c2.border = thin_border

            c3 = ws1.cell(row=i, column=3, value=entry.address or '')
            c3.border = thin_border

            chal_val = int(entry.challan_no) if (entry.challan_no and str(entry.challan_no).isdigit()) else (entry.challan_no or '-')
            c4 = ws1.cell(row=i, column=4, value=chal_val)
            c4.alignment = Alignment(horizontal='center')
            c4.border = thin_border

            c5 = ws1.cell(row=i, column=5, value=entry.brick_type)
            c5.alignment = Alignment(horizontal='center')
            c5.border = thin_border

            c6 = ws1.cell(row=i, column=6, value=entry.quantity)
            c6.number_format = '#,##0'
            c6.border = thin_border

            c7 = ws1.cell(row=i, column=7, value=float(entry.rate_without_fare or 0))
            c7.number_format = '#,##0.00'
            c7.border = thin_border

            c8 = ws1.cell(row=i, column=8, value=f"=F{i}*G{i}")
            c8.number_format = '#,##0.00'
            c8.border = thin_border

        last_row = 4 + len(entries)

    # Subtotal row
    total_row = last_row + 1
    ws1.cell(row=total_row, column=5, value='Total').font = Font(name='Calibri', bold=True)
    ws1.cell(row=total_row, column=5).alignment = Alignment(horizontal='center')

    c_tot_qty = ws1.cell(row=total_row, column=6, value=f"=SUBTOTAL(9,F5:F{last_row})" if entries else 0)
    c_tot_qty.font = Font(name='Calibri', bold=True)
    c_tot_qty.number_format = '#,##0'
    c_tot_qty.border = thin_border

    c_tot_amt = ws1.cell(row=total_row, column=8, value=f"=SUBTOTAL(9,H5:H{last_row})" if entries else 0)
    c_tot_amt.font = Font(name='Calibri', bold=True)
    c_tot_amt.number_format = '#,##0.00'
    c_tot_amt.border = thin_border

    # Break Down table at bottom (Row total_row + 3)
    bd_title_row = total_row + 3
    ws1.cell(row=bd_title_row, column=1, value='Break Down').font = Font(name='Calibri', size=12, bold=True)

    bd_header_row = bd_title_row + 1
    bd_headers = ['SL', 'Type of Bricks', 'Quantity', 'Amount']
    for c_idx, h in enumerate(bd_headers, 1):
        cell = ws1.cell(row=bd_header_row, column=c_idx, value=h)
        cell.font = Font(name='Calibri', bold=True)
        cell.fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border

    brick_types = ['1st Class', 'Picket', '2nd Class', 'Macadam', 'Siptin', 'Rabish', 'Adhla']
    first_bd_data = bd_header_row + 1
    for idx, bt in enumerate(brick_types, 1):
        curr_r = bd_header_row + idx
        c_sl = ws1.cell(row=curr_r, column=1, value=idx)
        c_sl.alignment = Alignment(horizontal='center')
        c_sl.border = thin_border

        c_bt = ws1.cell(row=curr_r, column=2, value=bt)
        c_bt.border = thin_border

        if entries:
            c_q = ws1.cell(row=curr_r, column=3, value=f'=SUMIF(E$5:E${last_row}, "{bt}", F$5:F${last_row})')
            c_a = ws1.cell(row=curr_r, column=4, value=f'=SUMIF(E$5:E${last_row}, "{bt}", H$5:H${last_row})')
        else:
            c_q = ws1.cell(row=curr_r, column=3, value=0)
            c_a = ws1.cell(row=curr_r, column=4, value=0)
        c_q.number_format = '#,##0'
        c_q.border = thin_border
        c_a.number_format = '#,##0.00'
        c_a.border = thin_border

    last_bd_data = bd_header_row + len(brick_types)
    bd_total_row = last_bd_data + 1
    ws1.cell(row=bd_total_row, column=2, value='Total').font = Font(name='Calibri', bold=True)
    c_bd_tot_q = ws1.cell(row=bd_total_row, column=3, value=f"=SUM(C{first_bd_data}:C{last_bd_data})")
    c_bd_tot_q.font = Font(name='Calibri', bold=True)
    c_bd_tot_q.number_format = '#,##0'
    c_bd_tot_q.border = thin_border

    c_bd_tot_a = ws1.cell(row=bd_total_row, column=4, value=f"=SUM(D{first_bd_data}:D{last_bd_data})")
    c_bd_tot_a.font = Font(name='Calibri', bold=True)
    c_bd_tot_a.number_format = '#,##0.00'
    c_bd_tot_a.border = thin_border

    widths1 = {'A': 12, 'B': 24, 'C': 18, 'D': 12, 'E': 14, 'F': 14, 'G': 22, 'H': 16}
    for col_letter, width in widths1.items():
        ws1.column_dimensions[col_letter].width = width

    # Sheet 2: Category & Dispatch Summary
    ws2 = wb.create_sheet(title="Dispatch Summary")
    ws2.merge_cells('A1:E1')
    ws2['A1'] = f'{first_day.strftime("%B")} {year} Bricks Sales Summary'
    ws2['A1'].font = Font(name='Calibri', bold=True, size=14)

    ws2['A2'] = 'Breakdown by Dispatch Location'
    ws2['A2'].font = Font(name='Calibri', bold=True, size=11, italic=True)

    summary_headers = ['Type Of Bricks', 'Quantity', 'Unit', 'Head Office', 'Factory']
    for col, h in enumerate(summary_headers, 1):
        cell = ws2.cell(row=4, column=col, value=h)
        cell.font = Font(name='Calibri', bold=True)
        cell.fill = PatternFill(start_color='DBEAFE', end_color='DBEAFE', fill_type='solid')
        cell.alignment = Alignment(horizontal='center')
        cell.border = thin_border

    row_s = 5
    for bt in brick_types:
        bt_entries = [e for e in entries if e.brick_type == bt]
        total_qty = sum(e.quantity for e in bt_entries)
        ho_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'HEAD_OFFICE')
        factory_qty = sum(e.quantity for e in bt_entries if e.dispatch_point == 'FACTORY')
        unit = 'CFT' if bt in ('Macadam', 'Siptin', 'Rabish', 'Adhla') else 'PIS'

        ws2.cell(row=row_s, column=1, value=bt).border = thin_border
        c_tq = ws2.cell(row=row_s, column=2, value=total_qty)
        c_tq.number_format = '#,##0'
        c_tq.border = thin_border
        ws2.cell(row=row_s, column=3, value=unit).border = thin_border
        c_ho = ws2.cell(row=row_s, column=4, value=ho_qty)
        c_ho.number_format = '#,##0'
        c_ho.border = thin_border
        c_fac = ws2.cell(row=row_s, column=5, value=factory_qty)
        c_fac.number_format = '#,##0'
        c_fac.border = thin_border
        row_s += 1

    widths2 = {'A': 18, 'B': 14, 'C': 10, 'D': 14, 'E': 14}
    for col_letter, width in widths2.items():
        ws2.column_dimensions[col_letter].width = width

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"HAB_Sales_Report_{first_day.strftime('%b_%Y')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


def _sanitize_sheet_title(name: str, existing_names: set) -> str:
    """Sanitize sheet name to max 31 valid Excel characters without collisions."""
    invalid_chars = set("[]:*?/\\")
    clean = "".join(c for c in (name or "Sheet") if c not in invalid_chars).strip()
    clean = clean[:31] if clean else "Sheet"
    final_name = clean
    counter = 1
    while final_name.lower() in {n.lower() for n in existing_names}:
        suffix = f"_{counter}"
        final_name = f"{clean[:31 - len(suffix)]}{suffix}"
        counter += 1
    existing_names.add(final_name)
    return final_name


def _build_party_ledger_sheet(ws, customer_name: str, customer_address: str, entries: list) -> tuple[int, int, int]:
    """
    Populates an openpyxl Worksheet matching the client's party ledger template
    from Bricks Sale-Head office.xlsx.
    Returns (last_data_row, summary_row, due_row).
    """
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    # Customer Name & Address Header
    ws.cell(row=2, column=1, value=customer_name).font = Font(name='Calibri', size=18, bold=True)
    if customer_address:
        ws.cell(row=3, column=1, value=customer_address).font = Font(name='Calibri', size=11, italic=True)

    # Split Section Headers: Sales Details (A4:F4) & Received Details (G4:I4)
    ws.merge_cells('A4:F4')
    ws['A4'] = 'Sales Details'
    ws['A4'].font = Font(name='Calibri', size=13, bold=True)
    ws['A4'].alignment = Alignment(horizontal='center', vertical='center')
    ws['A4'].fill = PatternFill(start_color='E2E8F0', end_color='E2E8F0', fill_type='solid')

    ws.merge_cells('G4:I4')
    ws['G4'] = 'Received Details'
    ws['G4'].font = Font(name='Calibri', size=13, bold=True)
    ws['G4'].alignment = Alignment(horizontal='center', vertical='center')
    ws['G4'].fill = PatternFill(start_color='CBD5E1', end_color='CBD5E1', fill_type='solid')

    for col in range(1, 10):
        ws.cell(row=4, column=col).border = thin_border

    # Column Headers (Row 5)
    headers = ['Date', 'Challan', 'PO No.', 'Quantity', 'Rate', 'Amount', 'Date', 'Cheque No', 'Amount']
    header_fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
    header_font = Font(name='Calibri', size=11, bold=True)

    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=5, column=col, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = thin_border

    if not entries:
        ws.cell(row=6, column=1, value='No transactions found').font = Font(name='Calibri', italic=True)
        for col in range(1, 10):
            ws.cell(row=6, column=col).border = thin_border
        last_data_row = 6
        summary_row = 8
        due_row = 9

        ws.cell(row=summary_row, column=4, value=0).font = Font(name='Calibri', bold=True)
        ws.cell(row=summary_row, column=6, value=0).font = Font(name='Calibri', bold=True)
        ws.cell(row=summary_row, column=9, value=0).font = Font(name='Calibri', bold=True)
        ws.cell(row=due_row, column=8, value='Due').font = Font(name='Calibri', bold=True)
        ws.cell(row=due_row, column=9, value=0).font = Font(name='Calibri', bold=True)
    else:
        for i, entry in enumerate(entries, start=6):
            r = i
            # Sales columns
            c_date = ws.cell(row=r, column=1, value=entry.date.strftime("%d/%m/%y"))
            c_date.alignment = Alignment(horizontal='center')
            c_date.border = thin_border

            challan_val = int(entry.challan_no) if (entry.challan_no and str(entry.challan_no).isdigit()) else (entry.challan_no or '-')
            c_chal = ws.cell(row=r, column=2, value=challan_val)
            c_chal.alignment = Alignment(horizontal='center')
            c_chal.border = thin_border

            c_po = ws.cell(row=r, column=3, value=entry.vehicle_no or '')
            c_po.alignment = Alignment(horizontal='center')
            c_po.border = thin_border

            c_qty = ws.cell(row=r, column=4, value=entry.quantity)
            c_qty.number_format = '#,##0'
            c_qty.alignment = Alignment(horizontal='right')
            c_qty.border = thin_border

            c_rate = ws.cell(row=r, column=5, value=float(entry.rate_without_fare or 0))
            c_rate.number_format = '#,##0.00'
            c_rate.alignment = Alignment(horizontal='right')
            c_rate.border = thin_border

            c_amt = ws.cell(row=r, column=6, value=f"=D{r}*E{r}")
            c_amt.number_format = '#,##0.00'
            c_amt.alignment = Alignment(horizontal='right')
            c_amt.border = thin_border

            # Received columns (if payment type is CASH, CHEQUE, or ADVANCE)
            is_payment = (entry.payment_type or '').upper() in ('CASH', 'CHEQUE', 'ADVANCE')
            pay_date = entry.date.strftime("%d/%m/%y") if is_payment else ''
            pay_ref = entry.payment_type if is_payment else ''
            pay_amt = float(entry.total_amount) if is_payment else ''

            c_rdate = ws.cell(row=r, column=7, value=pay_date)
            c_rdate.alignment = Alignment(horizontal='center')
            c_rdate.border = thin_border

            c_rref = ws.cell(row=r, column=8, value=pay_ref)
            c_rref.alignment = Alignment(horizontal='center')
            c_rref.border = thin_border

            c_ramt = ws.cell(row=r, column=9, value=pay_amt)
            if pay_amt != '':
                c_ramt.number_format = '#,##0.00'
                c_ramt.alignment = Alignment(horizontal='right')
            c_ramt.border = thin_border

        last_data_row = 5 + len(entries)
        summary_row = last_data_row + 2
        due_row = summary_row + 1

        # Summary row (SUM formulas)
        c_sum_qty = ws.cell(row=summary_row, column=4, value=f"=SUM(D6:D{last_data_row})")
        c_sum_qty.font = Font(name='Calibri', bold=True)
        c_sum_qty.number_format = '#,##0'
        c_sum_qty.border = thin_border

        c_sum_amt = ws.cell(row=summary_row, column=6, value=f"=SUM(F6:F{last_data_row})")
        c_sum_amt.font = Font(name='Calibri', bold=True)
        c_sum_amt.number_format = '#,##0.00'
        c_sum_amt.border = thin_border

        c_sum_rec = ws.cell(row=summary_row, column=9, value=f"=SUM(I6:I{last_data_row})")
        c_sum_rec.font = Font(name='Calibri', bold=True)
        c_sum_rec.number_format = '#,##0.00'
        c_sum_rec.border = thin_border

        # Due row
        c_due_lbl = ws.cell(row=due_row, column=8, value='Due')
        c_due_lbl.font = Font(name='Calibri', bold=True)
        c_due_lbl.alignment = Alignment(horizontal='right')
        c_due_lbl.border = thin_border

        c_due_val = ws.cell(row=due_row, column=9, value=f"=F{summary_row}-I{summary_row}")
        c_due_val.font = Font(name='Calibri', bold=True)
        c_due_val.number_format = '#,##0.00'
        c_due_val.border = thin_border

    # Set column widths
    col_widths = {'A': 12, 'B': 10, 'C': 12, 'D': 12, 'E': 10, 'F': 14, 'G': 12, 'H': 14, 'I': 14}
    for col_letter, width in col_widths.items():
        ws.column_dimensions[col_letter].width = width

    return last_data_row, summary_row, due_row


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

    cust_obj = db.query(Customer).filter(Customer.name == customer).first()
    entries = db.query(SalesEntry).filter(
        SalesEntry.customer_name == customer
    ).order_by(SalesEntry.date, SalesEntry.serial_no).all()

    address = cust_obj.address if (cust_obj and cust_obj.address) else ""
    if not address and entries:
        for e in entries:
            if e.address:
                address = e.address
                break

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    existing_sheet_names = set()
    ws.title = _sanitize_sheet_title(customer, existing_sheet_names)

    _build_party_ledger_sheet(ws, customer, address, entries)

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


@router.get("/export/ledger/all")
async def export_all_ledgers_excel(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Generate a complete multi-sheet master ledger workbook matching
    Bricks Sale-Head office.xlsx with an 'All Due' summary sheet linking
    dynamically to individual party ledger tabs.
    """
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    customers = db.query(Customer).order_by(Customer.name).all()
    entry_customer_names = [r[0] for r in db.query(SalesEntry.customer_name).distinct().all() if r[0]]
    known_names = {c.name for c in customers}
    for name in entry_customer_names:
        if name not in known_names:
            customers.append(Customer(name=name, address=""))
            known_names.add(name)

    customers.sort(key=lambda c: c.name.lower())

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

    wb = Workbook()
    ws_master = wb.active
    ws_master.title = "All Due"

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    # Master Sheet Header (Row 1)
    ws_master.merge_cells('B1:G1')
    ws_master['B1'] = 'All Dhaka Party Outstanding Balance'
    ws_master['B1'].font = Font(name='Calibri', size=16, bold=True)
    ws_master['B1'].alignment = Alignment(horizontal='left', vertical='center')

    ws_master.cell(row=1, column=8, value=f"Up to-{date.today().strftime('%d/%m/%y')}").font = Font(name='Calibri', size=13, bold=True)

    # Column Headers (Row 2)
    master_headers = [
        (2, 'SL'),
        (3, 'Name of Party'),
        (4, 'Received Cheque Amount'),
        (5, 'Total Due'),
        (6, 'Cheque Amount Less after Due'),
        (7, 'Rate'),
        (8, 'Quality'),
        (9, 'Last Payment Date'),
        (10, 'Last Order Date'),
    ]

    header_fill = PatternFill(start_color='E2E8F0', end_color='E2E8F0', fill_type='solid')
    header_font = Font(name='Calibri', size=11, bold=True)

    for col_idx, h_text in master_headers:
        cell = ws_master.cell(row=2, column=col_idx, value=h_text)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = thin_border

    existing_names = {"All Due"}
    active_parties_count = 0
    row_idx = 3

    for cust in customers:
        entries = db.query(SalesEntry).filter(
            SalesEntry.customer_name == cust.name
        ).order_by(SalesEntry.date, SalesEntry.serial_no).all()

        if entries:
            active_parties_count += 1
            safe_sheet_name = _sanitize_sheet_title(cust.name, existing_names)
            ws_party = wb.create_sheet(title=safe_sheet_name)

            cust_addr = cust.address or ""
            if not cust_addr:
                for e in entries:
                    if e.address:
                        cust_addr = e.address
                        break

            last_data_row, sum_row, due_row = _build_party_ledger_sheet(ws_party, cust.name, cust_addr, entries)

            latest_entry = entries[-1]
            latest_rate = float(latest_entry.rate_without_fare or 0)
            latest_brick = latest_entry.brick_type or ""
            last_order_date = latest_entry.date.strftime("%d/%m/%y")

            payment_entries = [e for e in entries if (e.payment_type or '').upper() in ('CASH', 'CHEQUE', 'ADVANCE')]
            last_pay_date = payment_entries[-1].date.strftime("%d/%m/%y") if payment_entries else '-'

            c_sl = ws_master.cell(row=row_idx, column=2, value=active_parties_count)
            c_sl.alignment = Alignment(horizontal='center')
            c_sl.border = thin_border

            c_name = ws_master.cell(row=row_idx, column=3, value=cust.name)
            c_name.border = thin_border

            # Dynamic formulas linking to party sheet
            c_rec = ws_master.cell(row=row_idx, column=4, value=f"='{safe_sheet_name}'!I{sum_row}")
            c_rec.number_format = '#,##0.00'
            c_rec.border = thin_border

            c_due = ws_master.cell(row=row_idx, column=5, value=f"='{safe_sheet_name}'!F{sum_row}")
            c_due.number_format = '#,##0.00'
            c_due.border = thin_border

            c_net = ws_master.cell(row=row_idx, column=6, value=f"=E{row_idx}-D{row_idx}")
            c_net.number_format = '#,##0.00'
            c_net.border = thin_border

            c_rate = ws_master.cell(row=row_idx, column=7, value=latest_rate)
            c_rate.number_format = '#,##0.00'
            c_rate.alignment = Alignment(horizontal='center')
            c_rate.border = thin_border

            c_qual = ws_master.cell(row=row_idx, column=8, value=latest_brick)
            c_qual.alignment = Alignment(horizontal='center')
            c_qual.border = thin_border

            c_lp = ws_master.cell(row=row_idx, column=9, value=last_pay_date)
            c_lp.alignment = Alignment(horizontal='center')
            c_lp.border = thin_border

            c_lo = ws_master.cell(row=row_idx, column=10, value=last_order_date)
            c_lo.alignment = Alignment(horizontal='center')
            c_lo.border = thin_border

            row_idx += 1

    # Master Sheet Totals Row
    last_r = max(2, row_idx - 1)
    tot_r = row_idx
    ws_master.cell(row=tot_r, column=3, value='Total').font = Font(name='Calibri', bold=True)
    ws_master.cell(row=tot_r, column=3).alignment = Alignment(horizontal='center')
    ws_master.cell(row=tot_r, column=3).border = thin_border

    if active_parties_count > 0:
        c_tot_rec = ws_master.cell(row=tot_r, column=4, value=f"=SUM(D3:D{last_r})")
        c_tot_due = ws_master.cell(row=tot_r, column=5, value=f"=SUM(E3:E{last_r})")
        c_tot_net = ws_master.cell(row=tot_r, column=6, value=f"=SUM(F3:F{last_r})")
    else:
        c_tot_rec = ws_master.cell(row=tot_r, column=4, value=0)
        c_tot_due = ws_master.cell(row=tot_r, column=5, value=0)
        c_tot_net = ws_master.cell(row=tot_r, column=6, value=0)

    for cell in (c_tot_rec, c_tot_due, c_tot_net):
        cell.font = Font(name='Calibri', bold=True)
        cell.number_format = '#,##0.00'
        cell.border = thin_border

    master_col_widths = {
        'A': 4, 'B': 6, 'C': 26, 'D': 22, 'E': 20,
        'F': 24, 'G': 12, 'H': 16, 'I': 16, 'J': 16
    }
    for col_letter, width in master_col_widths.items():
        ws_master.column_dimensions[col_letter].width = width

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"Bricks_Sale_Head_Office_Master_Ledger_{date.today().strftime('%d-%m-%Y')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
