# SetuSync

> **Sales Automation System for H. Auto Bricks Limited**  
> A product by [SetuOps](https://setuops.xyz)

SetuSync automates the daily brick sales workflow — from handwritten memo to database entry, reports, and ERP system integration.

## 🚀 What It Does

1. **Upload Memo Photo** → AI reads the handwritten Bengali memo and extracts all data
2. **Review & Edit** → Editable table to correct any AI mistakes
3. **One Click Save** → Data goes to the database with the memo date
4. **Auto Reports** → Daily sales report, monthly brick summary, party-wise ledger
5. **Excel Export** → Download reports in the exact same format as your current sheets
6. **Chrome Extension** → Auto-fill the AutoBiz ERP form with one click

## 📋 Features

- 🤖 AI-powered handwritten Bengali memo OCR (via OpenRouter + GPT-4o)
- 📊 Daily sales report matching the HAB Sales Report template
- 📈 Monthly brick type summary with Head Office vs Factory breakdown
- 📒 Party-wise ledger with running balance
- 📥 Excel export for all reports
- 🧩 Chrome extension for AutoBiz ERP form auto-fill
- 🔒 Single-user login system
- 📱 Mobile-friendly responsive design
- 🖨️ Print-optimized report layouts

## 🛠️ Tech Stack

- **Backend**: Python FastAPI
- **Database**: SQLite (dev) / PostgreSQL (prod)
- **Frontend**: Vanilla HTML/CSS/JS + Jinja2
- **AI/OCR**: OpenRouter API (GPT-4o Vision)
- **Extension**: Chrome Manifest V3

## ⚡ Quick Start

### 1. Clone & Setup

```bash
git clone https://github.com/SETUOPS-HQ/SetuSync.git
cd SetuSync
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env and add your OpenRouter API key
```

### 3. Run

```bash
python -m uvicorn main:app --reload
```

Open `http://localhost:8000` and login with:
- **Username**: `admin`
- **Password**: `admin123`

### 4. Chrome Extension

1. Open `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked"
4. Select the `extension/` folder
5. Click the SetuSync icon → Settings → Enter your server URL and API key

## 📁 Project Structure

```
SetuSync/
├── main.py                    # FastAPI entry point
├── requirements.txt
├── app/
│   ├── config.py              # Settings
│   ├── database.py            # DB setup
│   ├── models.py              # SQLAlchemy models
│   ├── schemas.py             # Pydantic schemas
│   ├── auth.py                # Authentication
│   ├── services/
│   │   └── ocr.py             # AI OCR service
│   └── routes/
│       ├── auth_routes.py     # Login/logout
│       ├── upload_routes.py   # Memo upload + OCR
│       ├── entry_routes.py    # CRUD entries
│       ├── report_routes.py   # Reports + Excel export
│       └── api_routes.py      # Chrome extension API
├── templates/                 # Jinja2 HTML templates
├── static/                    # CSS & JS
├── extension/                 # Chrome extension
└── uploads/                   # Uploaded memo images
```

## 🌐 Deployment

### Railway (Recommended)

1. Push to GitHub
2. Connect to [Railway](https://railway.app)
3. Add PostgreSQL database
4. Set environment variables:
   - `DATABASE_URL` (auto from Railway PostgreSQL)
   - `OPENROUTER_API_KEY`
   - `SECRET_KEY`
   - `ADMIN_USERNAME`
   - `ADMIN_PASSWORD`
   - `APP_URL` (your Railway domain)

## 📄 License

Private — H. Auto Bricks Limited / SetuOps

---

Built with ❤️ by SetuOps
