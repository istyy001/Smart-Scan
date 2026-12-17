# Smart Scan

<p align="left">
  <img src="static/img/logo.png" alt="Smart Scan Logo" width="72" height="72">
</p>

**Smart Scan** is a responsive web app, PWA, Chrome extension, and Android app for handwritten dispatch memo OCR, daily/monthly sales ledgers, and one-click **AutoBiz ERP** synchronization.

## Features

- **AI Vision Memo OCR**: Extracts handwritten memos (party names, vehicle numbers, challans, quantities, and rates) via OpenRouter Vision.
- **Editable Review Grid**: Inline table editing with keyboard navigation before committing to the database.
- **Accounting & Reports**: Executive dashboard, Sales Explorer with multi-filters & infinite scroll, Daily Sales Report, Monthly Category Summary, and Party Ledger with running balances.
- **Excel Export**: Formatted `.xlsx` exports for sales registries, daily sheets, monthly summaries, and party ledgers.
- **Mobile App & PWA**: Olive & white responsive UI with a 5-tab mobile bottom bar, installable PWA (`manifest.webmanifest` + `sw.js`), and a native Android WebView wrapper (`android-app/`).
- **AutoBiz ERP Chrome Extension**: Manifest V3 extension (`extension/`) to autofill ERP Sales Memo vouchers.

## Quick Start (Local)

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (or: source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
cp .env.example .env          # Add your OPENROUTER_API_KEY
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`:
- **Admin**: `admin` / `admin123`
- **Client**: `client` / `client123`

## Android Release APK (`android-app/`)

1. Push this repository to GitHub.
2. Open **Actions -> Build Smart Scanner Android Release APK -> Run workflow**.
3. Download the `.apk` artifact and install it on your Android phone, then enter your live server URL on first launch.

## Chrome Extension (`extension/`)

1. Open `chrome://extensions/` and enable **Developer mode**.
2. Click **Load unpacked** and select `extension/` (or use `extension.zip`).
3. Open **Settings** in Smart Scan, copy your API key, and paste it into the extension popup.

## Project Structure

```text
Smart Scanner/
├── main.py                  # FastAPI entry point
├── app/                     # Config, auth, models, OCR & route handlers
├── templates/               # Olive & white responsive Jinja2 UI
├── static/                  # CSS, JS, PWA manifest, service worker & icons
├── android-app/             # Native Android WebView app project
├── extension/               # Chrome Manifest V3 extension
├── tests/                   # Pytest suite
├── render.yaml              # Render free-tier deployment blueprint
├── railway.json             # Railway deployment config
└── Procfile                 # Process start command
```

## Free Deployment Options

1. **Render (Recommended — Free Tier)**: `render.yaml` is already included. Push to GitHub, go to [render.com](https://render.com) -> **New + -> Blueprint**, connect your repo, and add `OPENROUTER_API_KEY` + `SECRET_KEY` in Environment Variables.
2. **Koyeb (Free Web Service)**: Connect your GitHub repo on [koyeb.com](https://www.koyeb.com), set build command `pip install -r requirements.txt`, run command `uvicorn main:app --host 0.0.0.0 --port $PORT`, and add your `.env` variables.
3. **Railway (Free Trial / Hobby)**: `railway.json` is included; connect your repo on [railway.app](https://railway.app) and attach a PostgreSQL database (`DATABASE_URL`).

## License

MIT License — see [LICENSE](LICENSE).
