import io
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Request, Depends, Query
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, case
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models import SalesEntry, Customer, UploadBatch
from app.services.ocr import parse_memo_date

router = APIRouter()
templates = Jinja2Templates(directory="templates")

BRICK_TYPES = ['1st Class', 'Picket', '2nd Class', 'Macadam', 'Siptin', 'Rabish', 'Adhla']
PAYMENT_TYPES = ['CASH', 'ADVANCE', 'DUE', 'CHEQUE']
DISPATCH_POINTS = ['FACTORY', 'HEAD_OFFICE']


def build_filtered_query(
    db: Session,
    search: str = "",
    start_date: str = "",
    end_date: str = "",
    date_preset: str = "",
    brick_type: str = "",
    payment_type: str = "",
    dispatch_point: str = "",
    synced_to_erp: str = "",
    customer: str = ""
):
    """Helper function to build a filtered SalesEntry query based on multiple parameters."""
    query = db.query(SalesEntry)

    # 1. Search term
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                SalesEntry.customer_name.ilike(term),
                SalesEntry.challan_no.ilike(term),
                SalesEntry.vehicle_no.ilike(term),
                SalesEntry.address.ilike(term),
                SalesEntry.remarks.ilike(term),
                SalesEntry.ledger_page.ilike(term),
                SalesEntry.brick_type.ilike(term),
            )
        )

    # 2. Date presets
    today = date.today()
    if date_preset == "today":
        start_date = today.isoformat()
        end_date = today.isoformat()
    elif date_preset == "this_week":
        start_date = (today - timedelta(days=today.weekday())).isoformat()
        end_date = today.isoformat()
    elif date_preset == "this_month":
        start_date = date(today.year, today.month, 1).isoformat()
        end_date = today.isoformat()

    # 3. Custom Date range
    if start_date:
        try:
            sd = parse_memo_date(start_date)
            query = query.filter(SalesEntry.date >= sd)
        except Exception:
            pass

    if end_date:
        try:
            ed = parse_memo_date(end_date)
            query = query.filter(SalesEntry.date <= ed)
        except Exception:
            pass

    # 4. Brick type
    if brick_type and brick_type != "ALL":
        query = query.filter(SalesEntry.brick_type == brick_type)

    # 5. Payment type
    if payment_type and payment_type != "ALL":
        if payment_type.upper() in ("DUE", "K1", "K-1"):
            query = query.filter(SalesEntry.payment_type.in_(["DUE", "K1", "K-1"]))
        else:
            query = query.filter(SalesEntry.payment_type == payment_type)

    # 6. Dispatch point
    if dispatch_point and dispatch_point != "ALL":
        query = query.filter(SalesEntry.dispatch_point == dispatch_point)

    # 7. ERP Sync status
    if synced_to_erp == "true":
        query = query.filter(SalesEntry.synced_to_erp == True)
    elif synced_to_erp == "false":
        query = query.filter(SalesEntry.synced_to_erp == False)

    # 8. Customer
    if customer and customer != "ALL":
        query = query.filter(SalesEntry.customer_name == customer)

    return query, start_date, end_date


def apply_sorting(query, sort_by: str = "date", sort_order: str = "desc"):
    """Applies ordering to a SalesEntry query without affecting aggregate queries."""
    is_asc = (sort_order == "asc")
    if sort_by == "date":
        return query.order_by(
            SalesEntry.date.asc() if is_asc else SalesEntry.date.desc(),
            SalesEntry.serial_no.asc() if is_asc else SalesEntry.serial_no.desc()
        )
    elif sort_by == "amount":
        return query.order_by(SalesEntry.total_amount.asc() if is_asc else SalesEntry.total_amount.desc())
    elif sort_by == "quantity":
        return query.order_by(SalesEntry.quantity.asc() if is_asc else SalesEntry.quantity.desc())
    elif sort_by == "customer":
        return query.order_by(SalesEntry.customer_name.asc() if is_asc else SalesEntry.customer_name.desc())
    elif sort_by == "challan":
        return query.order_by(SalesEntry.challan_no.asc() if is_asc else SalesEntry.challan_no.desc())
    else:
        return query.order_by(SalesEntry.date.desc(), SalesEntry.serial_no.desc())


@router.get("/entries", response_class=HTMLResponse)
async def all_sales_entries(
    request: Request,
    search: str = "",
    start_date: str = "",
    end_date: str = "",
    date_preset: str = "",
    brick_type: str = "",
    payment_type: str = "",
    dispatch_point: str = "",
    synced_to_erp: str = "",
    customer: str = "",
    sort_by: str = "date",
    sort_order: str = "desc",
    db: Session = Depends(get_db)
):
    """
    Master Data Explorer for all Sales Entries.
    Provides multi-dimensional filtering, instant search, live KPI metrics, and export.
    """
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    query, start_date, end_date = build_filtered_query(
        db, search, start_date, end_date, date_preset,
        brick_type, payment_type, dispatch_point, synced_to_erp,
        customer
    )

    # Fast SQL aggregates for all matching records (clean SELECT without ORDER BY for Postgres compatibility)
    stats = query.with_entities(
        func.count(SalesEntry.id).label("total_count"),
        func.coalesce(func.sum(SalesEntry.quantity), 0).label("tot_qty"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0).label("tot_amt"),
        func.coalesce(func.sum(case((SalesEntry.synced_to_erp == True, 1), else_=0)), 0).label("tot_synced")
    ).first()

    total_count = int(stats.total_count) if stats and stats.total_count else 0
    total_quantity = float(stats.tot_qty) if stats and stats.tot_qty else 0.0
    total_amount = float(stats.tot_amt) if stats and stats.tot_amt else 0.0
    total_synced = int(stats.tot_synced) if stats and stats.tot_synced else 0
    avg_rate = (total_amount / total_quantity) if total_quantity > 0 else 0.0

    # Initial batch for first page load with sorting applied
    PAGE_SIZE = 40
    entries = apply_sorting(query, sort_by, sort_order).limit(PAGE_SIZE).all()
    has_more = total_count > len(entries)
    next_offset = len(entries)

    # Distinct values for dropdown options
    customers = db.query(Customer).order_by(Customer.name).all()

    return templates.TemplateResponse("entries.html", {
        "request": request,
        "user": user,
        "active_page": "entries",
        "entries": entries,
        "total_count": total_count,
        "has_more": has_more,
        "next_offset": next_offset,
        "page_size": PAGE_SIZE,
        "total_quantity": total_quantity,
        "total_amount": total_amount,
        "total_synced": total_synced,
        "avg_rate": avg_rate,
        # Filter state
        "search": search,
        "start_date": start_date,
        "end_date": end_date,
        "date_preset": date_preset,
        "brick_type": brick_type,
        "payment_type": payment_type,
        "dispatch_point": dispatch_point,
        "synced_to_erp": synced_to_erp,
        "customer": customer,
        "sort_by": sort_by,
        "sort_order": sort_order,
        # Dropdown choices
        "customers": customers,
        "brick_types": BRICK_TYPES,
        "payment_types": PAYMENT_TYPES,
        "dispatch_points": DISPATCH_POINTS,
    })


@router.get("/api/entries/query")
async def query_sales_entries(
    request: Request,
    search: str = "",
    start_date: str = "",
    end_date: str = "",
    date_preset: str = "",
    brick_type: str = "",
    payment_type: str = "",
    dispatch_point: str = "",
    synced_to_erp: str = "",
    customer: str = "",
    sort_by: str = "date",
    sort_order: str = "desc",
    offset: int = 0,
    limit: int = 40,
    db: Session = Depends(get_db)
):
    """
    Paginated JSON endpoint for sales entries explorer (supports infinite scroll / load more).
    """
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    query, _, _ = build_filtered_query(
        db, search, start_date, end_date, date_preset,
        brick_type, payment_type, dispatch_point, synced_to_erp,
        customer
    )

    total_count = query.with_entities(func.count(SalesEntry.id)).scalar() or 0
    entries = apply_sorting(query, sort_by, sort_order).offset(offset).limit(limit).all()

    entries_data = []
    for e in entries:
        entries_data.append({
            "id": e.id,
            "date": e.date.isoformat(),
            "date_formatted": e.date.strftime("%d/%m/%y"),
            "customer_name": e.customer_name,
            "address": e.address or "",
            "challan_no": e.challan_no or "",
            "vehicle_no": e.vehicle_no or "",
            "brick_type": e.brick_type,
            "quantity": float(e.quantity),
            "rate_without_fare": float(e.rate_without_fare),
            "truck_fare": float(e.truck_fare),
            "loading_unloading": float(e.loading_unloading or 0),
            "sales_commission": float(e.sales_commission or 0),
            "total_amount": float(e.total_amount),
            "payment_type": e.payment_type,
            "dispatch_point": e.dispatch_point,
            "synced_to_erp": bool(e.synced_to_erp),
            "remarks": e.remarks or ""
        })

    next_offset = offset + len(entries)
    has_more = next_offset < total_count

    return JSONResponse({
        "success": True,
        "entries": entries_data,
        "count": len(entries_data),
        "total_count": total_count,
        "has_more": has_more,
        "next_offset": next_offset
    })


@router.get("/entries/export")
async def export_filtered_entries(
    request: Request,
    search: str = "",
    start_date: str = "",
    end_date: str = "",
    date_preset: str = "",
    brick_type: str = "",
    payment_type: str = "",
    dispatch_point: str = "",
    synced_to_erp: str = "",
    customer: str = "",
    sort_by: str = "date",
    sort_order: str = "desc",
    db: Session = Depends(get_db)
):
    """Export the filtered sales entries to a formatted Excel file."""
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    query, _, _ = build_filtered_query(
        db, search, start_date, end_date, date_preset,
        brick_type, payment_type, dispatch_point, synced_to_erp,
        customer
    )
    entries = apply_sorting(query, sort_by, sort_order).all()

    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Sales Entries"

    # Title & Metadata
    ws.merge_cells('A1:L1')
    ws['A1'] = 'H. Auto Bricks Limited'
    ws['A1'].font = Font(name='Calibri', size=16, bold=True, color='0F172A')
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')

    ws.merge_cells('A2:L2')
    ws['A2'] = 'Master Sales Data Report (Filtered Export)'
    ws['A2'].font = Font(name='Calibri', size=12, bold=True, color='2563EB')
    ws['A2'].alignment = Alignment(horizontal='center', vertical='center')

    generated_time = datetime.now().strftime("%d-%b-%Y %I:%M %p")
    ws.merge_cells('A3:L3')
    ws['A3'] = f"Generated on: {generated_time} | Total Records: {len(entries)}"
    ws['A3'].font = Font(name='Calibri', size=10, italic=True, color='64748B')
    ws['A3'].alignment = Alignment(horizontal='center', vertical='center')

    # Table Headers
    headers = [
        '#', 'Date', 'Party / Customer Name', 'Address', 'Challan No',
        'Vehicle No', 'Brick Type', 'Quantity', 'Rate (w/o fare)',
        'Truck Fare', 'Load/Unload', 'Sales Comm.', 'Total Amount (৳)', 'Payment Type', 'Dispatch Point', 'ERP Synced'
    ]
    header_fill = PatternFill(start_color='1E293B', end_color='1E293B', fill_type='solid')
    header_font = Font(name='Calibri', size=10, bold=True, color='FFFFFF')
    thin_border = Border(
        left=Side(style='thin', color='E2E8F0'),
        right=Side(style='thin', color='E2E8F0'),
        top=Side(style='thin', color='E2E8F0'),
        bottom=Side(style='thin', color='E2E8F0')
    )

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=5, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    # Data Rows
    for i, entry in enumerate(entries, 6):
        ws.cell(row=i, column=1, value=i - 5).alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=2, value=entry.date.strftime("%d/%m/%y")).alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=3, value=entry.customer_name)
        ws.cell(row=i, column=4, value=entry.address or '-')
        ws.cell(row=i, column=5, value=entry.challan_no or '-').alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=6, value=entry.vehicle_no or '-').alignment = Alignment(horizontal='center')

        ws.cell(row=i, column=7, value=entry.brick_type).alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=8, value=entry.quantity).number_format = '#,##0'
        ws.cell(row=i, column=9, value=entry.rate_without_fare).number_format = '#,##0.00'
        ws.cell(row=i, column=10, value=entry.truck_fare).number_format = '#,##0.00'
        ws.cell(row=i, column=11, value=entry.loading_unloading or 0).number_format = '#,##0.00'
        ws.cell(row=i, column=12, value=entry.sales_commission or 0).number_format = '#,##0.00'
        ws.cell(row=i, column=13, value=entry.total_amount).number_format = '৳#,##0.00'
        ws.cell(row=i, column=14, value=entry.payment_type).alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=15, value=entry.dispatch_point).alignment = Alignment(horizontal='center')
        ws.cell(row=i, column=16, value='YES' if entry.synced_to_erp else 'NO').alignment = Alignment(horizontal='center')

        for c in range(1, len(headers) + 1):
            ws.cell(row=i, column=c).border = thin_border

    # Summary Total Row
    total_row = 6 + len(entries)
    ws.cell(row=total_row, column=7, value="TOTAL").font = Font(name='Calibri', bold=True)
    ws.cell(row=total_row, column=7).alignment = Alignment(horizontal='right')
    total_qty = sum(e.quantity for e in entries)
    ws.cell(row=total_row, column=8, value=total_qty).font = Font(name='Calibri', bold=True)
    ws.cell(row=total_row, column=8).number_format = '#,##0'

    total_amt = sum(e.total_amount for e in entries)
    ws.cell(row=total_row, column=13, value=total_amt).font = Font(name='Calibri', bold=True)
    ws.cell(row=total_row, column=13).number_format = '৳#,##0.00'

    tot_fill = PatternFill(start_color='F1F5F9', end_color='F1F5F9', fill_type='solid')
    for c in range(1, len(headers) + 1):
        ws.cell(row=total_row, column=c).fill = tot_fill
        ws.cell(row=total_row, column=c).border = thin_border

    # Adjust column widths
    for col_idx, col in enumerate(ws.columns, 1):
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 3, 11), 32)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    filename = f"HAB_Sales_Data_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/api/entries/{entry_id}/toggle-sync")
async def toggle_entry_sync(entry_id: int, request: Request, db: Session = Depends(get_db)):
    """Toggle the ERP sync status of a specific entry directly from the data explorer."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    entry = db.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    if not entry:
        return JSONResponse({"error": "Entry not found"}, status_code=404)

    entry.synced_to_erp = not entry.synced_to_erp
    db.commit()

    return JSONResponse({
        "success": True,
        "entry_id": entry.id,
        "synced_to_erp": entry.synced_to_erp,
        "message": "ERP sync status updated"
    })


@router.get("/api/entries/daily")
async def get_daily_entries(
    request: Request,
    entry_date: str = None,
    db: Session = Depends(get_db)
):
    """Get all entries for a specific date (JSON API)."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    target_date = date.today()
    if entry_date:
        try:
            target_date = datetime.strptime(entry_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    entries = db.query(SalesEntry).filter(
        SalesEntry.date == target_date
    ).order_by(SalesEntry.serial_no).all()

    return JSONResponse({
        "date": target_date.isoformat(),
        "entries": [
            {
                "id": e.id,
                "serial_no": e.serial_no,
                "customer_name": e.customer_name,
                "address": e.address,
                "ledger_page": e.ledger_page,
                "vehicle_no": e.vehicle_no,
                "challan_no": e.challan_no,
                "brick_type": e.brick_type,
                "quantity": e.quantity,
                "unit": e.unit,
                "rate_with_fare": e.rate_with_fare,
                "rate_without_fare": e.rate_without_fare,
                "truck_fare": e.truck_fare,
                "loading_unloading": e.loading_unloading or 0,
                "sales_commission": e.sales_commission or 0,
                "total_amount": e.total_amount,
                "dispatch_point": e.dispatch_point,
                "payment_type": e.payment_type,
                "remarks": e.remarks,
                "synced_to_erp": e.synced_to_erp,
            }
            for e in entries
        ],
        "count": len(entries),
    })


@router.put("/api/entries/{entry_id}")
async def update_entry(entry_id: int, request: Request, db: Session = Depends(get_db)):
    """Update a single entry."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    entry = db.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    if not entry:
        return JSONResponse({"error": "Entry not found"}, status_code=404)

    body = await request.json()
    for field in [
        "customer_name", "address", "ledger_page", "vehicle_no", "challan_no",
        "brick_type", "quantity", "unit", "rate_with_fare", "rate_without_fare",
        "truck_fare", "loading_unloading", "sales_commission", "total_amount", "dispatch_point", "payment_type", "remarks"
    ]:
        if field in body:
            value = body[field]
            if field in ("quantity", "rate_with_fare", "rate_without_fare", "truck_fare", "loading_unloading", "sales_commission", "total_amount"):
                value = float(value) if value else 0
            if field == "payment_type" and isinstance(value, str) and value.upper() in ("K1", "K-1"):
                value = "DUE"
            setattr(entry, field, value)

    db.commit()
    return JSONResponse({"success": True, "message": "Entry updated"})


@router.delete("/api/entries/{entry_id}")
async def delete_entry(entry_id: int, request: Request, db: Session = Depends(get_db)):
    """Delete a single entry. Allows any authenticated user."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    entry = db.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    if not entry:
        return JSONResponse({"error": "Entry not found"}, status_code=404)

    db.delete(entry)
    db.commit()
    return JSONResponse({"success": True, "message": "Entry deleted"})


@router.post("/api/entries/bulk-delete")
async def bulk_delete_entries(request: Request, db: Session = Depends(get_db)):
    """Bulk delete multiple entries at once. Allows any authenticated user."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    entry_ids = body.get("entry_ids", []) if isinstance(body, dict) else []
    if not entry_ids or not isinstance(entry_ids, list):
        return JSONResponse({"error": "No entry IDs provided"}, status_code=400)

    try:
        valid_ids = [int(eid) for eid in entry_ids]
    except (ValueError, TypeError):
        return JSONResponse({"error": "Invalid entry IDs format"}, status_code=400)

    if not valid_ids:
        return JSONResponse({"error": "No valid entry IDs provided"}, status_code=400)

    deleted_count = db.query(SalesEntry).filter(SalesEntry.id.in_(valid_ids)).delete(synchronize_session=False)
    db.commit()

    return JSONResponse({
        "success": True,
        "deleted_count": deleted_count,
        "message": f"Successfully deleted {deleted_count} entries"
    })


# ==================== Customer Directory & Party Merge APIs ====================

@router.get("/api/customers/list")
async def get_customers_list(
    request: Request,
    db: Session = Depends(get_db)
):
    """Return all active customer names and their recorded aliases."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    from app.services.party_service import get_all_canonical_customers, get_customer_aliases_map
    customers = get_all_canonical_customers(db)
    aliases_map = get_customer_aliases_map(db)

    return JSONResponse({
        "success": True,
        "customers": [
            {
                "id": c.id,
                "name": c.name,
                "address": c.address or "",
                "ledger_page": c.ledger_page or "",
            }
            for c in customers
        ],
        "aliases": aliases_map
    })


@router.post("/api/customers/merge")
async def api_merge_customers(
    request: Request,
    db: Session = Depends(get_db)
):
    """Consolidate duplicate party spellings into a single master customer."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    source_name = body.get("source_name", "").strip() if isinstance(body, dict) else ""
    target_name = body.get("target_name", "").strip() if isinstance(body, dict) else ""

    if not source_name or not target_name:
        return JSONResponse({"error": "Both source_name and target_name are required."}, status_code=400)

    if source_name.lower() == target_name.lower():
        return JSONResponse({"error": "Source and target party names cannot be identical."}, status_code=400)

    from app.services.party_service import merge_customers
    try:
        result = merge_customers(db, source_name=source_name, target_name=target_name)
        return JSONResponse(result)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:
        db.rollback()
        return JSONResponse({"error": f"Merge failed: {str(e)}"}, status_code=500)


@router.delete("/api/customers/{customer_id}")
async def api_delete_customer(
    customer_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    """Delete an individual customer and their aliases from the directory."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    from app.services.party_service import delete_customer
    try:
        result = delete_customer(db, customer_id=customer_id)
        return JSONResponse(result)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    except Exception as e:
        db.rollback()
        return JSONResponse({"error": f"Delete failed: {str(e)}"}, status_code=500)


