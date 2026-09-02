from datetime import date
from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models import SalesEntry

router = APIRouter()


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
            from datetime import datetime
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
        "truck_fare", "total_amount", "dispatch_point", "payment_type", "remarks"
    ]:
        if field in body:
            value = body[field]
            if field in ("quantity", "rate_with_fare", "rate_without_fare", "truck_fare", "total_amount"):
                value = float(value) if value else 0
            setattr(entry, field, value)

    db.commit()
    return JSONResponse({"success": True, "message": "Entry updated"})


@router.delete("/api/entries/{entry_id}")
async def delete_entry(entry_id: int, request: Request, db: Session = Depends(get_db)):
    """Delete a single entry."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    entry = db.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    if not entry:
        return JSONResponse({"error": "Entry not found"}, status_code=404)

    db.delete(entry)
    db.commit()
    return JSONResponse({"success": True, "message": "Entry deleted"})
