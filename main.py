from fastapi import FastAPI, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy.orm import Session
from datetime import date, datetime

from app.config import settings
from app.database import init_db, get_db, SessionLocal
from app.auth import get_current_user, ensure_admin_exists, ensure_client_exists
from app.models import SalesEntry, UploadBatch

# Import route modules
from app.routes import auth_routes, upload_routes, entry_routes, report_routes, api_routes, credit_routes

app = FastAPI(title="Smart Scan", docs_url="/docs", redoc_url=None)

# Enable GZip Compression for payloads >= 500 bytes (reduces HTML/JSON/CSS transfer size by 75-80%)
app.add_middleware(GZipMiddleware, minimum_size=500)

# CORS configuration: Allow local development hosts, configured APP_URL, and Chrome extension origins
allowed_origins = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
]
if settings.APP_URL and settings.APP_URL not in allowed_origins:
    allowed_origins.append(settings.APP_URL)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^chrome-extension://.*$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# High-performance static asset caching middleware
@app.middleware("http")
async def add_cache_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/static"):
        # Immutable long-lived cache for media, logos, and fonts (7 days)
        if any(path.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".woff", ".woff2", ".ttf"]):
            response.headers["Cache-Control"] = "public, max-age=604800, immutable"
        else:
            # CSS and JS (versioned via query strings ?v=X in templates)
            response.headers["Cache-Control"] = "public, max-age=86400, stale-while-revalidate=3600"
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


@app.get("/sw.js", include_in_schema=False)
async def service_worker():
    return FileResponse("static/sw.js", media_type="application/javascript")


@app.get("/health")
async def health_check():
    """Lightweight health check endpoint for cron jobs and uptime monitoring."""
    return {"status": "ok", "app": "Smart Scan"}


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    """Main dashboard page."""
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    today = date.today()

    # Optimized operational aggregates for executive dashboard
    from sqlalchemy import func, case

    # 1. Today's metrics
    today_res = db.query(
        func.count(SalesEntry.id),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0),
        func.coalesce(func.sum(SalesEntry.quantity), 0.0)
    ).filter(SalesEntry.date == today).first()

    today_count = today_res[0] if today_res else 0
    today_amount = float(today_res[1]) if today_res else 0.0
    today_quantity = float(today_res[2]) if today_res else 0.0
    today_avg_rate = (today_amount / today_quantity) if today_quantity > 0 else 0.0

    # 2. Cumulative all-time totals & ERP sync count (Postgres & SQLite compatible)
    all_stats = db.query(
        func.count(SalesEntry.id).label("total_entries"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0).label("total_amount"),
        func.coalesce(func.sum(SalesEntry.quantity), 0.0).label("total_quantity"),
        func.coalesce(func.sum(case((SalesEntry.synced_to_erp == True, 1), else_=0)), 0).label("synced_count")
    ).first()

    total_entries = all_stats.total_entries if all_stats else 0
    total_amount = float(all_stats.total_amount) if all_stats else 0.0
    total_quantity = float(all_stats.total_quantity) if all_stats else 0.0
    synced_count = int(all_stats.synced_count) if all_stats else 0
    sync_percentage = round((synced_count / total_entries * 100)) if total_entries > 0 else 0

    # 3. Payment method distribution (All-time breakdown)
    payment_raw = db.query(
        SalesEntry.payment_type,
        func.count(SalesEntry.id).label("count"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0).label("amount")
    ).group_by(SalesEntry.payment_type).all()

    payment_stats = []
    for row in payment_raw:
        amt = float(row.amount)
        pct = round((amt / total_amount * 100)) if total_amount > 0 else 0
        payment_stats.append({
            "type": row.payment_type,
            "count": row.count,
            "amount": amt,
            "percentage": pct
        })

    # 4. Top brick grades by quantity
    brick_raw = db.query(
        SalesEntry.brick_type,
        func.coalesce(func.sum(SalesEntry.quantity), 0.0).label("quantity")
    ).group_by(SalesEntry.brick_type).order_by(func.sum(SalesEntry.quantity).desc()).limit(4).all()

    brick_stats = []
    for row in brick_raw:
        qty = float(row.quantity)
        pct = round((qty / total_quantity * 100)) if total_quantity > 0 else 0
        brick_stats.append({
            "type": row.brick_type,
            "quantity": qty,
            "percentage": pct
        })

    # 5. Pending batches
    pending_batches = db.query(UploadBatch).filter(
        UploadBatch.status == "PENDING"
    ).count()

    # 6. Recent entries (last 10 - indexed by created_at)
    recent_entries = db.query(SalesEntry).order_by(
        SalesEntry.created_at.desc()
    ).limit(10).all()

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "today": today,
        "today_count": today_count,
        "today_amount": today_amount,
        "today_quantity": today_quantity,
        "today_avg_rate": today_avg_rate,
        "pending_batches": pending_batches,
        "recent_entries": recent_entries,
        "total_entries": total_entries,
        "total_amount": total_amount,
        "total_quantity": total_quantity,
        "synced_count": synced_count,
        "sync_percentage": sync_percentage,
        "payment_stats": payment_stats,
        "brick_stats": brick_stats,
    })


@app.get("/test-autobiz", response_class=HTMLResponse)
async def autobiz_test_simulator(request: Request):
    """AutoBiz ERP test simulator replicating client's screenshot (resources/sample_memos)."""
    today = date.today()
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    today_formatted = f"{months[today.month - 1]} {today.day}, {today.year}"

    return templates.TemplateResponse("autobiz_test.html", {
        "request": request,
        "today_formatted": today_formatted,
    })
