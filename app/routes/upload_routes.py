import uuid
import os
from datetime import date, datetime

from fastapi import APIRouter, Request, Depends, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models import UploadBatch, SalesEntry, Customer
from app.config import settings
from app.services.ocr import extract_memo_data, parse_memo_date

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/upload", response_class=HTMLResponse)
async def upload_page(request: Request, db: Session = Depends(get_db)):
    """Show the memo upload page."""
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    customers = db.query(Customer).order_by(Customer.name).all()
    return templates.TemplateResponse("upload.html", {
        "request": request,
        "user": user,
        "active_page": "upload",
        "customers": customers,
    })


@router.post("/upload/process")
async def process_upload(
    request: Request,
    file: UploadFile = File(...),
    rotation: int = Form(0),
    db: Session = Depends(get_db)
):
    """Process an uploaded memo image with AI OCR."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    # Check credit balance for client accounts
    if user.role == "client" and user.credits < 1:
        return JSONResponse({
            "error": "Insufficient credits. Your balance is 0 credits. Please recharge via bKash (+8801517835859) in Settings to process memos.",
            "insufficient_credits": True,
            "remaining_credits": 0,
        }, status_code=402)

    # Validate file type
    allowed = {".jpg", ".jpeg", ".png", ".webp"}
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in allowed:
        return JSONResponse({"error": "Only JPG, PNG, or WebP images are allowed"}, status_code=400)

    # Read uploaded file into memory (zero-disk storage)
    batch_id = str(uuid.uuid4())
    contents = await file.read()

    # Run OCR with rotation angle handling & known customer and address directories for alignment in memory
    try:
        active_customers = [c[0] for c in db.query(Customer.name).order_by(Customer.name).all() if c[0]]
        
        # Collect verified delivery destination addresses
        cust_addrs = [c[0] for c in db.query(Customer.address).distinct().all() if c[0] and c[0].strip()]
        entry_addrs = [e[0] for e in db.query(SalesEntry.address).distinct().all() if e[0] and e[0].strip()]
        default_addrs = [
            "Faridpur", "Shibrampur", "Mukshedpur", "Bhanga", "Vanga", "Kashiani",
            "Magura", "Nayanhat", "Noyerhat", "Boalmari", "Modhukhali", "Talma Bazar",
            "Karonnopur", "Karimpur", "Vabukdia", "Lalmatia", "Indira Road", "Khilgaon",
            "Jolshiri", "Tolshiri", "Boshundhara", "Dhaka", "Narayangonj", "Bogura",
            "Borishal", "Salta", "Kalinagor", "Royenbazar", "Ibrahimpur", "Mollikpur", "Mills",
            "Chattagonj Road", "Chattagram Road"
        ]
        active_addresses = list(dict.fromkeys(cust_addrs + entry_addrs + default_addrs))

        # Collect verified vehicle numbers
        entry_vehicles = [v[0] for v in db.query(SalesEntry.vehicle_no).distinct().all() if v[0] and v[0].strip()]
        default_vehicles = [
            "11-0313", "11-0398", "15-5358", "11-0290", "18-8341", "22-6246",
            "20-4669", "18-8384", "22-5383", "16-6052", "24-6293", "11-0066",
            "1039", "9290", "4063", "4069", "1028", "1013", "8078", "Votvoti", "Tractor"
        ]
        active_vehicles = list(dict.fromkeys(entry_vehicles + default_vehicles))

        ocr_result = await extract_memo_data(
            contents,
            rotation=rotation,
            known_customers=active_customers,
            known_addresses=active_addresses,
            known_vehicles=active_vehicles,
        )
    except Exception as e:
        return JSONResponse({
            "error": f"OCR processing failed: {str(e)}",
            "batch_id": batch_id
        }, status_code=500)

    # Automatically normalize extracted entries against recorded customer aliases
    from app.services.party_service import normalize_customer_name
    for e in ocr_result.get("entries", []):
        if e.get("customer_name"):
            e["customer_name"] = normalize_customer_name(e["customer_name"], db)

    # Deduct 1 credit for client accounts upon successful OCR processing
    if user.role == "client":
        user.credits = max(0, user.credits - 1)

    # Parse date (checks 'তারিখ' from memo, defaults to date.today())
    memo_date = parse_memo_date(ocr_result.get("date"))

    # Create batch record (image_path is blank because image is processed in memory and not stored)
    batch = UploadBatch(
        id=batch_id,
        memo_date=memo_date,
        image_path="",
        status="PENDING",
        entry_count=len(ocr_result.get("entries", [])),
    )
    db.add(batch)
    db.commit()

    return JSONResponse({
        "success": True,
        "batch_id": batch_id,
        "date": memo_date.strftime("%d/%m/%y"),
        "date_iso": memo_date.isoformat(),
        "count": len(ocr_result.get("entries", [])),
        "entries": ocr_result.get("entries", []),
        "remaining_credits": user.credits,
        "role": user.role,
    })



@router.post("/upload/commit")
async def commit_entries(request: Request, db: Session = Depends(get_db)):
    """Commit reviewed entries to the database."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    body = await request.json()
    batch_id = body.get("batch_id", "")
    entries_data = body.get("entries", [])
    # Parse date with today fallback
    memo_date = parse_memo_date(body.get("date"))

    from app.services.party_service import normalize_customer_name
    saved_count = 0
    for entry_data in entries_data:
        # Auto-create or find customer with alias normalization
        raw_customer_name = entry_data.get("customer_name", "").strip()
        customer_name = normalize_customer_name(raw_customer_name, db) if raw_customer_name else ""
        if customer_name:
            customer = db.query(Customer).filter(
                Customer.name == customer_name
            ).first()
            if not customer:
                customer = Customer(
                    name=customer_name,
                    address=entry_data.get("address", ""),
                    ledger_page=entry_data.get("ledger_page", ""),
                )
                db.add(customer)
                db.flush()
            customer_id = customer.id
        else:
            customer_id = None


        entry = SalesEntry(
            date=memo_date,
            serial_no=entry_data.get("serial_no", 0),
            customer_name=customer_name,
            address=entry_data.get("address", ""),
            ledger_page=entry_data.get("ledger_page", ""),
            vehicle_no=entry_data.get("vehicle_no", ""),
            challan_no=str(entry_data.get("challan_no", "")),
            brick_type=entry_data.get("brick_type", "1st Class"),
            quantity=float(entry_data.get("quantity", 0)),
            unit=entry_data.get("unit", "PIS"),
            rate_with_fare=float(entry_data.get("rate_with_fare", 0)),
            rate_without_fare=float(entry_data.get("rate_without_fare", 0)),
            truck_fare=float(entry_data.get("truck_fare", 0)),
            loading_unloading=float(entry_data.get("loading_unloading", 0)),
            sales_commission=float(entry_data.get("sales_commission", 0)),
            total_amount=float(entry_data.get("total_amount", 0)),
            dispatch_point=entry_data.get("dispatch_point", "FACTORY"),
            payment_type="DUE" if entry_data.get("payment_type", "").upper() in ("K1", "K-1") else entry_data.get("payment_type", "CASH"),
            remarks=entry_data.get("remarks", ""),
            batch_id=batch_id if batch_id else None,
            customer_id=customer_id,
        )
        db.add(entry)
        saved_count += 1

    # Update batch status
    if batch_id:
        batch = db.query(UploadBatch).filter(UploadBatch.id == batch_id).first()
        if batch:
            batch.status = "COMMITTED"
            batch.entry_count = saved_count

    db.commit()

    return JSONResponse({
        "success": True,
        "message": f"{saved_count} entries saved successfully!",
        "count": saved_count,
    })
