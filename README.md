# SetuSync Enterprise

> **Sales Automation & Management Platform for H. Auto Bricks Limited**  
> Designed and architected by [SetuOps](https://setuops.xyz)

SetuSync automates the daily brick sales workflow - transforming physical handwritten daily memos into structured digital ledger entries, verified daily/monthly accounting reports, and instant one-click synchronization with AutoBiz ERP.

## Core Capabilities

1. **AI Vision Transcription**: Multimodal GPT-4o Vision extracts handwritten Bengali memos with party names, vehicle numbers, quantities, and rates.
2. **Review & Verification Grid**: Real-time editable grid with keyboard navigation to review and edit extracted figures.
3. **Automated Accounting Pipeline**: Auto-updates all-time sales records, daily reports, and party-wise running balance ledgers.
4. **Excel Export**: Pixel-perfect `.xlsx` exports matching the company's official spreadsheets with auto-styled columns and formulas.
5. **AutoBiz ERP Chrome Extension**: Manifest V3 browser extension to autofill ERP Sales Memo vouchers with zero manual typing.

## Key Features

- Multimodal handwritten memo OCR (OpenRouter API + GPT-4o Vision)
- Daily sales report matching official HAB corporate template
- Monthly brick category distribution with Head Office vs. Factory breakdown
- Party-wise ledger with automatic running balance computation
- Native Excel export (`openpyxl`) for all financial views
- Chrome extension for AutoBiz ERP form automation
- Single-user authenticated session security
- Fully responsive, high-performance UI (zero emojis, crisp Lucide vector icons)
- Print-optimized layouts for official records

## Technology Stack

- **Backend**: Python FastAPI with SQLAlchemy ORM
- **Database**: SQLite (local development) / PostgreSQL (production)
- **Frontend**: Responsive modern HTML/CSS/JS + Jinja2 + Lucide vector icons
- **AI/OCR**: OpenRouter Vision API (GPT-4o Vision)
- **Extension**: Chrome Manifest V3 (Content Script + Popup)
- **Reporting**: openpyxl streaming binary generator

## Quick Start

### 1. Setup Environment

```bash
git clone https://github.com/SETUOPS-HQ/SetuSync.git
cd SetuSync
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Configure OPENROUTER_API_KEY in .env
```

### 3. Launch Application

```bash
python -m uvicorn main:app --reload
```

Access `http://localhost:8000`:
- **Admin Account**: `admin` / `admin123` (Unlimited credits, master OpenRouter key management, credit approvals)
- **Client Account**: `client` / `client123` (Credit-based, 1 memo = 1 credit, bKash recharge)

### 4. Install Chrome Extension

1. Navigate to `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked" and select the `extension/` directory
4. Click the SetuSync icon, open Settings, and enter your server URL and API key

## Project Structure

```
SetuSync/
├── main.py                    # FastAPI application & entry point
├── requirements.txt           # Python dependencies
├── app/
│   ├── config.py              # Application settings & dotenv
│   ├── database.py            # SQLAlchemy database engine & migration logic
│   ├── models.py              # User, Customer, UploadBatch, SalesEntry, CreditRequest
│   ├── schemas.py             # Pydantic validation schemas
│   ├── auth.py                # RBAC session auth & API key handling
│   ├── services/
│   │   └── ocr.py             # OpenRouter Vision OCR pipeline
│   └── routes/
│       ├── auth_routes.py     # Authentication endpoints
│       ├── upload_routes.py   # Memo image processing & credit deduction
│       ├── entry_routes.py    # Sales entry management
│       ├── report_routes.py   # Reports & Excel generators
│       ├── credit_routes.py   # bKash recharge & admin credit approvals
│       └── api_routes.py      # Chrome extension REST endpoints & Settings
├── templates/                 # Jinja2 templates (Lucide icons, modern theme)
├── static/                    # CSS, JS, favicons & brand assets
├── extension/                 # Chrome Manifest V3 extension
├── resources/                 # Reference memos, branding source, Excel samples
└── uploads/                   # Uploaded memo images & payment proofs
```

## Production Deployment (Railway)

1. Connect the GitHub repository to [Railway](https://railway.app)
2. Provision a PostgreSQL service
3. Configure environment variables:
   - `DATABASE_URL` (injected automatically by Railway PostgreSQL)
   - `OPENROUTER_API_KEY`
   - `SECRET_KEY`
   - `ADMIN_USERNAME`
   - `ADMIN_PASSWORD`
   - `APP_URL`

## License

Private Enterprise Application - H. Auto Bricks Limited / [SetuOps](https://setuops.xyz)

