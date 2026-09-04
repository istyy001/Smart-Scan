# Executive Dashboard Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign the executive dashboard into an Executive Command Center featuring a welcome hero, live operational progress bars, an interactive workflow launchpad, and a 2-column live activity and distribution breakdown grid.

**Architecture:** Enhance backend aggregation in `main.py` with SQL group-bys and case aggregates for sync and payment distribution, and build a modern, high-density dashboard UI in `templates/dashboard.html`.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, Jinja2, Lucide Icons, Vanilla CSS (CSS Grid, Flexbox).

---

### Task 1: Backend Aggregates & Metrics in `main.py`

**Files:**
- Modify: `main.py:90-130`
- Test: `tests/test_dashboard.py`

**Interfaces:**
- Produces: `synced_count`, `sync_percentage`, `today_avg_rate`, `payment_stats`, `brick_stats` passed to `dashboard.html`.

- [ ] **Step 1: Write the failing test for dashboard data rendering**

```python
def test_dashboard_executive_metrics(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Executive Command Center" in response.text or "HAB Auto Bricks" in response.text
    assert "workflow-grid" in response.text
```

- [ ] **Step 2: Update `main.py` dashboard route with fast SQL aggregates**

```python
    from sqlalchemy import func, case
    
    # 1. Today's metrics
    today_count, today_amount, today_quantity = db.query(
        func.count(SalesEntry.id),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0),
        func.coalesce(func.sum(SalesEntry.quantity), 0.0)
    ).filter(SalesEntry.date == today).first()
    today_avg_rate = (float(today_amount) / float(today_quantity)) if today_quantity and today_quantity > 0 else 0.0

    # 2. Cumulative all-time totals & ERP sync count
    all_stats = db.query(
        func.count(SalesEntry.id).label("total_entries"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0).label("total_amount"),
        func.coalesce(func.sum(case((SalesEntry.synced_to_erp == True, 1), else_=0)), 0).label("synced_count")
    ).first()

    total_entries = all_stats.total_entries if all_stats else 0
    total_amount = float(all_stats.total_amount) if all_stats else 0.0
    synced_count = int(all_stats.synced_count) if all_stats else 0
    sync_percentage = round((synced_count / total_entries * 100)) if total_entries > 0 else 0

    # 3. Payment method distribution
    payment_stats = db.query(
        SalesEntry.payment_type,
        func.count(SalesEntry.id).label("count"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0.0).label("amount")
    ).group_by(SalesEntry.payment_type).all()

    # 4. Top brick grades by quantity
    brick_stats = db.query(
        SalesEntry.brick_type,
        func.coalesce(func.sum(SalesEntry.quantity), 0.0).label("quantity")
    ).group_by(SalesEntry.brick_type).order_by(func.sum(SalesEntry.quantity).desc()).limit(4).all()
```

- [ ] **Step 3: Run test to verify passes**
- [ ] **Step 4: Commit**

```bash
git add main.py tests/test_dashboard.py
git commit -m "feat(dashboard): add operational aggregates for sync, payment, and brick mix"
```

---

### Task 2: Implement Dashboard UI Layout & Styles in `templates/dashboard.html`

**Files:**
- Modify: `templates/dashboard.html`

- [ ] **Step 1: Define CSS classes for hero, launchpad, progress meters, and 2-column layout**
- [ ] **Step 2: Build Welcome Hero Banner with live pulse indicator and action buttons**
- [ ] **Step 3: Build 4 Enhanced KPI Cards with ERP Sync progress bar and unit rate**
- [ ] **Step 4: Build 5-tile Interactive Workflow Launchpad**
- [ ] **Step 5: Build Two-Column Operations Grid (Recent Dispatches feed + Operational Mix)**
- [ ] **Step 6: Verify template rendering and automated tests**

Run: `python -m pytest`
Expected: All tests pass

- [ ] **Step 7: Commit and Push**

```bash
git add templates/dashboard.html main.py tests/test_dashboard.py
git commit -m "feat(ui): redesign executive dashboard into modern operational command center"
git push origin main
```
