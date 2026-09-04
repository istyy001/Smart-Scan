# Sales Explorer Infinite Scroll & Responsive Mobile Experience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement scalable chunked lazy loading (hybrid infinite scroll + load more fallback) and a mobile-first responsive card layout for the All Sales Data Explorer (`/entries`).

**Architecture:** 
- The backend calculates KPI totals in SQL and serves the first 40 records on page load, exposing a new endpoint `GET /api/entries/query` for subsequent 40-record batches.
- The frontend uses `IntersectionObserver` on `#scrollSentinel` with a fallback "Load More" button.
- A responsive layout presents a dense 14-column table on desktop ($\ge 768\text{px}$) and sleek, touch-friendly transaction cards on mobile ($< 768\text{px}$).

**Tech Stack:** FastAPI, SQLAlchemy, Jinja2, Vanilla JavaScript (IntersectionObserver, Fetch API), Vanilla CSS, Lucide Icons, Pytest.

## Global Constraints
- Python 3.11+, FastAPI, SQLAlchemy
- Desktop table remains active on $\ge 768\text{px}$, cards on $< 768\text{px}$
- Batch size: 40 entries per page
- IntersectionObserver rootMargin: 300px
- Preserves full functionality of Excel export (`/entries/export`), ERP sync toggle, and inline edit modal

---

### Task 1: Backend Chunked Query API & Fast SQL Aggregates

**Files:**
- Modify: `app/routes/entry_routes.py`
- Test: `tests/test_entries_query.py`

**Interfaces:**
- Produces: `GET /api/entries/query` returning `{ "success": true, "entries": [...], "count": int, "total_count": int, "has_more": bool, "next_offset": int }`
- Updates: `GET /entries` passing initial 40 entries, `has_more`, `next_offset = 40`, and SQL aggregate KPI values.

- [ ] **Step 1: Write tests for chunked query and aggregates**

Create `tests/test_entries_query.py`:
```python
from fastapi.testclient import TestClient
from main import app
from app.auth import get_current_user
from app.models.models import User

def mock_get_current_user():
    return User(id=1, username="admin", email="admin@hab.com", full_name="Admin User", role="admin", is_active=True)

app.dependency_overrides[get_current_user] = mock_get_current_user
client = TestClient(app)

def test_api_entries_query_pagination():
    response = client.get("/api/entries/query?limit=5&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "entries" in data
    assert "total_count" in data
    assert "has_more" in data
    assert "next_offset" in data
    assert len(data["entries"]) <= 5
    if data["entries"]:
        entry = data["entries"][0]
        assert "customer_name" in entry
        assert "date_formatted" in entry
        assert "total_amount" in entry
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_entries_query.py -v`  
Expected: FAIL with 404 Not Found on `/api/entries/query`

- [ ] **Step 3: Implement `GET /api/entries/query` and SQL aggregates in `app/routes/entry_routes.py`**

1. In `app/routes/entry_routes.py`:
- Use `func.count`, `func.coalesce(func.sum(SalesEntry.quantity), 0)`, `func.coalesce(func.sum(SalesEntry.total_amount), 0)` to calculate aggregates over filtered query without pulling all records into memory.
- Slices initial entries with `.limit(40)`.
- Implements `GET /api/entries/query` supporting `offset: int = 0`, `limit: int = 40` and all query filters, returning formatted JSON entries with `has_more` and `next_offset`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_entries_query.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tests/test_entries_query.py app/routes/entry_routes.py
git commit -m "feat(api): add chunked entries query endpoint and fast sql aggregates"
```

---

### Task 2: Responsive Mobile Layout & CSS Styling

**Files:**
- Modify: `templates/entries.html`

**Interfaces:**
- Consumes: `entries` from initial template context
- Produces: 
  - Desktop table visible only on $\ge 768\text{px}$ (`.desktop-table-container`)
  - Mobile card list visible only on $< 768\text{px}$ (`.mobile-cards-container`)
  - Collapsible filter panel on mobile with toggle button
  - Responsive 2x2 KPI grid on mobile

- [ ] **Step 1: Write responsive CSS rules in `templates/entries.html`**

Add CSS rules in `<style>`:
- `@media (max-width: 767.98px)`:
  - `.desktop-table-container { display: none !important; }`
  - `.mobile-cards-container { display: flex; flex-direction: column; gap: 12px; }`
  - `.stat-card` compact styling, 2 columns on mobile.
  - `.mobile-filter-toggle` visible on mobile to expand/collapse filter grid.
  - `.entry-card` with sleek border, rounded corners, shadow-sm, hover elevation.
- `@media (min-width: 768px)`:
  - `.mobile-cards-container { display: none !important; }`
  - `.desktop-table-container { display: block; }`
  - `.mobile-filter-toggle { display: none; }`

- [ ] **Step 2: Render initial entries for both Desktop Table and Mobile Cards in `templates/entries.html`**

- In desktop table `#entriesMasterTable tbody#tableBody`, render `<tr>` items.
- In mobile `#mobileCardsContainer`, render `.entry-card` items for the initial batch.
- Each `.entry-card` includes:
  - Top header: formatted date, challan badge, ERP sync pill.
  - Customer name with link to ledger.
  - Brick type & Payment badge.
  - Revenue total (৳) and volume.
  - Edit & Delete buttons.

- [ ] **Step 3: Verify visual structure via browser / HTTP response test**

Run a verification script checking that both `.desktop-table-container` and `.mobile-cards-container` are present in the rendered HTML of `GET /entries`.

- [ ] **Step 4: Commit**

```bash
git add templates/entries.html
git commit -m "feat(ui): add mobile card layout and responsive view breakpoints"
```

---

### Task 3: Hybrid Infinite Scroll Engine & Event Handlers

**Files:**
- Modify: `templates/entries.html`

**Interfaces:**
- Consumes: `/api/entries/query`
- Produces:
  - Automatic loading when sentinel is intersected
  - Manual button `#loadMoreBtn` with loading spinner
  - Helper functions to dynamically generate both desktop `<tr>` and mobile `.entry-card` DOM nodes
  - Rebinds Lucide icons via `lucide.createIcons()` and attaches sync/edit/delete events

- [ ] **Step 1: Add Sentinel, Load More Button, and End Notice in `templates/entries.html`**

```html
<div id="scrollSentinel" style="height: 20px; margin-top: 10px;"></div>
<div id="loadMoreSection" style="text-align: center; padding: 16px 0;">
    <button type="button" id="loadMoreBtn" class="btn btn-outline btn-sm" onclick="loadNextChunk()">
        <i data-lucide="arrow-down-circle" class="icon-sm"></i>
        <span>Load More Entries</span>
    </button>
    <div id="loadSpinner" style="display: none; align-items: center; justify-content: center; gap: 8px; color: var(--text-muted); font-size: 13px;">
        <i data-lucide="loader-2" class="spin icon-sm"></i>
        <span>Loading next entries...</span>
    </div>
    <div id="endNotice" style="display: none; color: var(--text-muted); font-size: 12px; font-weight: 500;">
        You've reached the end - all entries loaded.

    </div>
</div>
```

- [ ] **Step 2: Implement Client-Side Infinite Scroll Script**

Implement:
- `currentOffset = 40`
- `hasMore = total_count > 40`
- `isLoading = false`
- `loadNextChunk()`:
  - Collects current URL query parameters.
  - Sets `offset = currentOffset`, `limit = 40`.
  - Shows spinner, disables button.
  - Calls `fetch(/api/entries/query?... )`.
  - Appends rows to `#tableBody` and cards to `#mobileCardsContainer`.
  - Updates `currentOffset += data.count`.
  - If `!data.has_more`, hides button & sentinel, displays `#endNotice`.
  - Calls `lucide.createIcons()`.
- Set up `IntersectionObserver`:
  ```javascript
  const observer = new IntersectionObserver((entries) => {
      if (entries[0].isIntersecting && hasMore && !isLoading) {
          loadNextChunk();
      }
  }, { rootMargin: '300px' });
  observer.observe(document.getElementById('scrollSentinel'));
  ```

- [ ] **Step 3: Verify Infinite Scroll & Data Loading End-to-End**

Run automated check to simulate pagination and verify seamless item appending.

- [ ] **Step 4: Commit**

```bash
git add templates/entries.html
git commit -m "feat(scroll): integrate hybrid infinite scroll and dynamic chunk loading"
```
