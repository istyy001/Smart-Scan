import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Request, Depends, Form, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user, require_admin
from app.models import User, CreditRequest
from app.config import settings

router = APIRouter()

RECHARGE_UPLOAD_DIR = os.path.join(settings.UPLOAD_DIR, "recharge")
os.makedirs(RECHARGE_UPLOAD_DIR, exist_ok=True)


@router.get("/api/user/credits")
async def get_user_credits(request: Request, db: Session = Depends(get_db)):
    """Get current user credit balance and role."""
    user = get_current_user(request, db)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    return JSONResponse({
        "username": user.username,
        "role": user.role,
        "credits": user.credits,
    })


@router.post("/credits/request")
async def request_credits(
    request: Request,
    credits_requested: int = Form(...),
    amount_bdt: float = Form(...),
    sender_number: str = Form(...),
    transaction_id: str = Form(...),
    notes: str = Form(""),
    screenshot: UploadFile = File(None),
    db: Session = Depends(get_db),
):
    """Client submits a bKash recharge credit request with TrxID and optional screenshot."""
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    sender_number = sender_number.strip()
    transaction_id = transaction_id.strip()

    if credits_requested < 1:
        return RedirectResponse(url="/settings?recharge_err=Credits+requested+must+be+at+least+1", status_code=303)

    if not sender_number or not transaction_id:
        return RedirectResponse(url="/settings?recharge_err=bKash+number+and+Transaction+ID+are+required", status_code=303)

    screenshot_path = None
    if screenshot and screenshot.filename:
        ext = os.path.splitext(screenshot.filename)[1].lower()
        if ext in {".jpg", ".jpeg", ".png", ".webp"}:
            unique_filename = f"bkash_{uuid.uuid4().hex[:12]}{ext}"
            saved_file_path = os.path.join(RECHARGE_UPLOAD_DIR, unique_filename)
            contents = await screenshot.read()
            with open(saved_file_path, "wb") as f:
                f.write(contents)
            screenshot_path = f"/uploads/recharge/{unique_filename}"

    credit_req = CreditRequest(
        user_id=user.id,
        credits_requested=credits_requested,
        amount_bdt=amount_bdt,
        sender_number=sender_number,
        transaction_id=transaction_id,
        screenshot_path=screenshot_path,
        notes=notes.strip() if notes else None,
        status="PENDING",
    )
    db.add(credit_req)
    db.commit()

    return RedirectResponse(url="/settings?recharge_ok=1", status_code=303)


@router.post("/admin/credits/approve/{request_id}")
async def approve_credit_request(
    request_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Admin approves a bKash credit request and increments user credits."""
    admin_user = get_current_user(request, db)
    if not admin_user or admin_user.role != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    credit_req = db.query(CreditRequest).filter(CreditRequest.id == request_id).first()
    if not credit_req:
        return JSONResponse({"error": "Credit request not found"}, status_code=404)

    if credit_req.status != "PENDING":
        return JSONResponse({"error": f"Request has already been {credit_req.status.lower()}"}, status_code=400)

    target_user = credit_req.user
    if not target_user:
        target_user = db.query(User).filter(User.id == credit_req.user_id).first()

    target_user.credits += credit_req.credits_requested
    credit_req.status = "APPROVED"
    credit_req.resolved_at = datetime.utcnow()
    db.commit()

    return JSONResponse({
        "success": True,
        "message": f"Approved {credit_req.credits_requested} credits for {target_user.username}",
        "user_id": target_user.id,
        "username": target_user.username,
        "new_balance": target_user.credits,
    })


@router.post("/admin/credits/reject/{request_id}")
async def reject_credit_request(
    request_id: int,
    request: Request,
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    """Admin rejects a credit request."""
    admin_user = get_current_user(request, db)
    if not admin_user or admin_user.role != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    credit_req = db.query(CreditRequest).filter(CreditRequest.id == request_id).first()
    if not credit_req:
        return JSONResponse({"error": "Credit request not found"}, status_code=404)

    if credit_req.status != "PENDING":
        return JSONResponse({"error": f"Request has already been {credit_req.status.lower()}"}, status_code=400)

    credit_req.status = "REJECTED"
    credit_req.resolved_at = datetime.utcnow()
    if notes:
        credit_req.notes = f"{credit_req.notes or ''} [Rejection note: {notes}]".strip()
    db.commit()

    return JSONResponse({
        "success": True,
        "message": f"Request #{request_id} has been rejected",
    })


@router.post("/admin/credits/manual-adjust")
async def manual_credit_adjust(
    request: Request,
    user_id: int = Form(...),
    adjustment: int = Form(...),
    db: Session = Depends(get_db),
):
    """Admin manually adjusts credits (+ or -) for a client."""
    admin_user = get_current_user(request, db)
    if not admin_user or admin_user.role != "admin":
        return JSONResponse({"error": "Admin access required"}, status_code=403)

    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        return JSONResponse({"error": "Target user not found"}, status_code=404)

    target_user.credits = max(0, target_user.credits + adjustment)
    db.commit()

    return JSONResponse({
        "success": True,
        "message": f"Updated balance for {target_user.username}: {target_user.credits} credits",
        "user_id": target_user.id,
        "username": target_user.username,
        "new_balance": target_user.credits,
    })
