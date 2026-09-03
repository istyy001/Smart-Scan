from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from datetime import date, datetime

from app.config import settings
from app.database import init_db, get_db, SessionLocal
from app.auth import get_current_user, ensure_admin_exists, ensure_client_exists
from app.models import SalesEntry, UploadBatch

# Import route modules
from app.routes import auth_routes, upload_routes, entry_routes, report_routes, api_routes, credit_routes

app = FastAPI(title="SetuSync", docs_url="/docs", redoc_url=None)

# CORS for Chrome extension
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prevent aggressive browser caching of static files during development
@app.middleware("http")
async def add_no_cache_header(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response

# Static files
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Templates
templates = Jinja2Templates(directory="templates")

# Include routers
app.include_router(auth_routes.router)
app.include_router(upload_routes.router)
app.include_router(entry_routes.router)
app.include_router(report_routes.router)
app.include_router(api_routes.router)
app.include_router(credit_routes.router)


@app.on_event("startup")
def startup():
    """Initialize database and create admin and client users on startup."""
    init_db()
    db = SessionLocal()
    try:
        ensure_admin_exists(db)
        ensure_client_exists(db)
    finally:
        db.close()


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse("static/favicon.ico")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    """Main dashboard page."""
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    today = date.today()

    # Today's stats
    today_entries = db.query(SalesEntry).filter(SalesEntry.date == today).all()
    today_count = len(today_entries)
    today_amount = sum(e.total_amount for e in today_entries)
    today_quantity = sum(e.quantity for e in today_entries)

    # Pending batches
    pending_batches = db.query(UploadBatch).filter(
        UploadBatch.status == "PENDING"
    ).count()

    # Recent entries (last 10)
    recent_entries = db.query(SalesEntry).order_by(
        SalesEntry.created_at.desc()
    ).limit(10).all()

    # Total all-time stats
    from sqlalchemy import func
    total_entries = db.query(func.count(SalesEntry.id)).scalar() or 0
    total_amount = db.query(func.sum(SalesEntry.total_amount)).scalar() or 0

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "today": today,
        "today_count": today_count,
        "today_amount": today_amount,
        "today_quantity": today_quantity,
        "pending_batches": pending_batches,
        "recent_entries": recent_entries,
        "total_entries": total_entries,
        "total_amount": total_amount,
    })


@app.get("/test-autobiz", response_class=HTMLResponse)
async def autobiz_test_simulator(request: Request, db: Session = Depends(get_db)):
    """AutoBiz ERP test simulator replicating client's screenshot (resources/image.png)."""
    today = date.today()
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    today_formatted = f"{months[today.month - 1]} {today.day}, {today.year}"

    # Also seed a sample entry for testing if no unsynced entries exist for today
    today_unsynced = db.query(SalesEntry).filter(
        SalesEntry.date == today,
        SalesEntry.synced_to_erp == False
    ).first()

    if not today_unsynced:
        sample_test = SalesEntry(
            date=today,
            serial_no=1,
            customer_name="Kashem Manzil",
            address="Faridpur",
            ledger_page="M",
            vehicle_no="11-0313",
            challan_no="30626",
            brick_type="1st Class",
            quantity=3000,
            unit="PIS",
            rate_with_fare=12.00,
            rate_without_fare=11.00,
            truck_fare=0.20,
            total_amount=36000,
            dispatch_point="FACTORY",
            payment_type="CASH",
            remarks="Test simulation entry",
            synced_to_erp=False
        )
        db.add(sample_test)
        db.commit()

    return templates.TemplateResponse("autobiz_test.html", {
        "request": request,
        "today_formatted": today_formatted,
    })
