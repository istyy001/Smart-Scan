"""API routes for the Chrome Extension + Settings page routes."""
import os
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import (
    get_current_user, verify_api_key, verify_password,
    hash_password, generate_api_key
)
from app.models import SalesEntry, User, CreditRequest
from app.config import settings
from app.services.ocr import parse_memo_date

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# AutoBiz ERP Official Product Code Mapping
BRICK_PRODUCT_CODES = {
    "picket": "146001",
    "1st class": "146002",
    "1st": "146002",
    "first class": "146002",
    "2nd class": "146003",
    "2nd": "146003",
    "second class": "146003",
    "bolder": "146004",
    "boulder": "146004",
    "siptin": "146005",
    "macadam": "146006",
    "adhla": "146007",
    "rabish": "146008",
    "rubbish": "146008",
}


def get_product_code(brick_type: str) -> str:
    """Map brick type name to AutoBiz ERP product code."""
    if not brick_type:
        return ""
    cleaned = brick_type.strip().lower()
    if cleaned in BRICK_PRODUCT_CODES:
        return BRICK_PRODUCT_CODES[cleaned]
    for key, code in BRICK_PRODUCT_CODES.items():
        if key in cleaned or cleaned in key:
            return code
    return brick_type


# AutoBiz ERP Transportation Payable A/C Mapping
# M -> Abdul Mannan- Truck Fare Payable
# R -> Md. Rajib-Truck Fare
# own / uom / won / blank -> ""
def get_transport_payable_account(ledger_page: str | None) -> str:
    """Map memo ledger page notation to AutoBiz ERP Transportation Payable A/C."""
    if not ledger_page:
        return ""
    cleaned = str(ledger_page).strip().lower()
    if cleaned in ("own", "won", "uom", "nij", "নিজ", "self", "none"):
        return ""
    if cleaned == "m" or cleaned == "এম" or cleaned.startswith("mannan") or "abdul mannan" in cleaned:
        return "Abdul Mannan- Truck Fare Payable"
    if cleaned == "r" or cleaned == "আর" or cleaned.startswith("rajib") or "md. rajib" in cleaned:
        return "Md. Rajib-Truck Fare"
    if cleaned.startswith("m"):
        return "Abdul Mannan- Truck Fare Payable"
    if cleaned.startswith("r"):
        return "Md. Rajib-Truck Fare"
    return ""


# ==================== Chrome Extension API ====================

@router.get("/api/ext/entries")
async def ext_get_entries(
    request: Request,
    date: str = None,
    include_synced: bool = False,
    db: Session = Depends(get_db)
):
    """Get entries for the Chrome extension. Requires API key auth."""
    api_key = request.headers.get("X-API-Key", "")
    user = verify_api_key(api_key, db)
    if not user:
        return JSONResponse({"error": "Invalid API key"}, status_code=401)

    from datetime import datetime, date as date_type

    target_date = date_type.today()
    if date:
        try:
            target_date = parse_memo_date(date)
        except Exception:
            pass

    query = db.query(SalesEntry).filter(SalesEntry.date == target_date)
    if not include_synced:
        query = query.filter(SalesEntry.synced_to_erp == False)
    entries = query.order_by(SalesEntry.serial_no).all()

    return JSONResponse({
        "date": target_date.isoformat(),
        "entries": [
            {
                "id": e.id,
                "customer_name": e.customer_name,
                "address": e.address,
                "ledger_page": e.ledger_page or "",
                "transport_payable": get_transport_payable_account(e.ledger_page),
                "challan_no": e.challan_no,
                "brick_type": e.brick_type,
                "product_code": get_product_code(e.brick_type),
                "quantity": e.quantity,
                "unit": e.unit,
                "rate_with_fare": e.rate_with_fare,
                "rate_without_fare": e.rate_without_fare,
                "truck_fare": e.truck_fare,
                "loading_unloading": e.loading_unloading or 0,
                "sales_commission": e.sales_commission or 0,
                "total_amount": e.total_amount,
                "unit_price": e.rate_with_fare if (e.rate_with_fare and e.rate_with_fare > 0) else (round(e.total_amount / e.quantity, 2) if (e.quantity and e.quantity > 0 and e.total_amount) else (e.rate_without_fare or 0)),
                "dispatch_point": e.dispatch_point,
                "payment_type": e.payment_type,
                "vehicle_no": e.vehicle_no,
                "remarks": e.remarks or "",
                "synced_to_erp": e.synced_to_erp,
                "date": e.date.isoformat(),
                "date_formatted": e.date.strftime("%d/%m/%y"),
            }
            for e in entries
        ],
        "count": len(entries),
        "user": {
            "username": user.username,
            "role": user.role,
            "credits": user.credits if user.role == "client" else "Unlimited",
        },
    })


@router.post("/api/ext/entries/{entry_id}/synced")
async def ext_mark_synced(entry_id: int, request: Request, db: Session = Depends(get_db)):
    """Mark an entry as synced to ERP. Called by extension after form fill."""
    api_key = request.headers.get("X-API-Key", "")
    user = verify_api_key(api_key, db)
    if not user:
        return JSONResponse({"error": "Invalid API key"}, status_code=401)

    entry = db.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    if not entry:
        return JSONResponse({"error": "Entry not found"}, status_code=404)

    entry.synced_to_erp = True
    db.commit()
    return JSONResponse({"success": True})


# ==================== Settings Routes ====================

@router.get("/settings", response_class=HTMLResponse)
async def settings_page(
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    # Mask API key for admin
    api_key = settings.OPENROUTER_API_KEY
    masked = ""
    if api_key and len(api_key) > 8:
        masked = api_key[:6] + "..." + api_key[-4:]

    clients = []
    pending_requests = []
    past_requests = []
    my_requests = []

    if user.role == "admin":
        clients = db.query(User).filter(User.role == "client").order_by(User.id.asc()).all()
        pending_requests = (
            db.query(CreditRequest)
            .filter(CreditRequest.status == "PENDING")
            .order_by(CreditRequest.created_at.desc())
            .all()
        )
        past_requests = (
            db.query(CreditRequest)
            .filter(CreditRequest.status != "PENDING")
            .order_by(CreditRequest.resolved_at.desc())
            .limit(20)
            .all()
        )
    else:
        my_requests = (
            db.query(CreditRequest)
            .filter(CreditRequest.user_id == user.id)
            .order_by(CreditRequest.created_at.desc())
            .all()
        )

    return templates.TemplateResponse("settings.html", {
        "request": request,
        "user": user,
        "active_page": "settings",
        "app_url": settings.APP_URL,
        "masked_api_key": masked,
        "clients": clients,
        "pending_requests": pending_requests,
        "past_requests": past_requests,
        "my_requests": my_requests,
        "bkash_number": "+8801517835859",
        "password_success": request.query_params.get("pw_ok", False),
        "password_error": request.query_params.get("pw_err", ""),
        "api_success": request.query_params.get("api_ok", False),
        "recharge_success": request.query_params.get("recharge_ok", False),
        "recharge_error": request.query_params.get("recharge_err", ""),
    })


@router.post("/settings/password")
async def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    if not verify_password(current_password, user.password_hash):
        return RedirectResponse(url="/settings?pw_err=Current+password+is+incorrect", status_code=303)

    if new_password != confirm_password:
        return RedirectResponse(url="/settings?pw_err=Passwords+do+not+match", status_code=303)

    if len(new_password) < 6:
        return RedirectResponse(url="/settings?pw_err=Password+must+be+at+least+6+characters", status_code=303)

    user.password_hash = hash_password(new_password)
    db.commit()
    return RedirectResponse(url="/settings?pw_ok=1", status_code=303)


@router.post("/settings/apikey")
async def update_api_key(
    request: Request,
    openrouter_key: str = Form(...),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can update the AI API key.")

    # Update the root .env file
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_path = os.path.join(project_root, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r") as f:
            lines = f.readlines()
        with open(env_path, "w") as f:
            found = False
            for line in lines:
                if line.startswith("OPENROUTER_API_KEY="):
                    f.write(f"OPENROUTER_API_KEY={openrouter_key}\n")
                    found = True
                else:
                    f.write(line)
            if not found:
                f.write(f"OPENROUTER_API_KEY={openrouter_key}\n")

    # Update runtime config
    settings.OPENROUTER_API_KEY = openrouter_key
    return RedirectResponse(url="/settings?api_ok=1", status_code=303)


@router.post("/settings/regenerate-key")
async def regenerate_ext_key(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    new_key = generate_api_key()
    user.api_key = new_key
    db.commit()
    return JSONResponse({"api_key": new_key})
