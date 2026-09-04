# Executive Dashboard Redesign Specification

## Problem Statement
The current executive dashboard (`templates/dashboard.html`) is basic and outdated:
1. **Plain Stat Cards**: Metrics are displayed in standard cards without visual progress indicators, sync status percentages, or unit rates.
2. **Clumsy Quick Actions**: Workflows are presented as four plain buttons in a generic card without descriptions or visual hierarchy, omitting the newly introduced Sales Data Explorer.
3. **Flat Transaction List**: The recent dispatches list lacks visual depth, customer ledger linkages, and responsive treatment.
4. **Missing Operational Insights**: The dashboard provides no breakdown of product categories (brick grades) or payment distribution (Cash vs Advance vs K-1), which are essential for day-to-day brick kiln management.

## Goals & Success Criteria
- **Operational Command Center**: Deliver an executive dashboard with high visual polish, operational KPI progress bars, and live system status.
- **Workflow Launchpad**: Replace plain buttons with five interactive action tiles featuring icons, bold titles, and explanatory micro-copy.
- **Two-Column Activity & Distribution Grid**: Pair a high-density recent dispatch table (65% width) with an operational distribution panel (35% width) displaying brick type and payment method breakdowns.
- **PostgreSQL & SQLite Performance**: Single fast SQL aggregate and group-by queries in `main.py` ensuring instant page loads.

## Detailed Architecture & Components

### 1. Backend Data Aggregation (`main.py`)
Enhance `/` route in `main.py` to aggregate:
- **Today's Totals**: `today_count`, `today_amount`, `today_quantity` (filtered by `date == today`).
- **All-Time Totals**: `total_entries`, `total_amount`, `total_quantity`, and `synced_count` (using SQL `case` aggregate for ERP synced records).
- **Payment Method Split**: Group-by on `SalesEntry.payment_type` computing count and amount.
- **Top Brick Grades**: Group-by on `SalesEntry.brick_type` computing sum of quantity, ordered by quantity descending (top 4).
- **Recent Entries**: Last 10 sales entries ordered by `created_at.desc()`.

### 2. Welcome & Status Hero Banner
- User greeting: "Welcome back, {{ user.name or user.username }}!"
- Subtitle: "HAB Auto Bricks Operations • {{ today.strftime('%A, %d %B %Y') }}"
- System Status Pill: Pulsing green dot with "AutoBiz ERP Bridge Ready"
- Quick Actions: "Upload Memo" (primary) + "Sales Explorer" (secondary)

### 3. Enhanced KPI Metric Cards (4 Cards)
1. **Today's Revenue** (Green): Gross billing with today's memo count.
2. **Dispatched Volume** (Amber): Total units delivered with average rate/unit calculation.
3. **AutoBiz ERP Sync Rate** (Blue): `synced_count / total_entries` (`sync_pct%`) with 6px progress bar and count of pending records.
4. **Cumulative Turnover** (Purple): All-time turnover across total lifetime records.

### 4. Interactive Workflow Launchpad (5 Cards)
- **Upload Handwritten Memo**: AI OCR extraction & AutoBiz formatting (`/upload`)
- **Master Sales Explorer**: Infinite scroll registry with multi-column filters (`/entries`)
- **Daily Sales Report**: Official daily dispatch tally (`/reports/daily`)
- **Monthly Category Summary**: Monthly grade volumes & totals (`/reports/monthly`)
- **Party Wise Ledger**: Customer balances, payments & challans (`/reports/ledger`)

### 5. Two-Column Operations Grid
- **Recent Dispatches (65% width)**:
  - Table with Date, Customer (linked to ledger), Challan, Brick Type badge, Quantity, Total Amount, Payment badge, and ERP sync badge.
  - Link to "View All in Explorer →" in header.
- **Operational Distribution (35% width)**:
  - **Brick Type Distribution**: Horizontal percentage bars for top brick grades.
  - **Payment Methods Breakdown**: Cash vs Advance vs K-1 volume split with mini progress meters.
  - **Pending Memos Alert**: Counter of any unfinalized upload batches.
