# Design Spec: Sales Explorer Infinite Scroll & Responsive Mobile Experience

**Date:** 2026-09-04  
**Topic:** Sales Explorer Infinite Scroll, Lazy Loading, and Mobile-First Responsive Design  
**Status:** In Review  

---

## 1. Overview & Objectives
The All Sales Data Explorer (`/entries`) needs to handle large volumes of sales transactions smoothly without freezing the browser or requiring manual page hops. 
Additionally, the desktop table layout (14 columns) needs a first-class mobile alternative that provides an intuitive, touch-friendly card experience on smartphones and tablets.

### Key Goals:
1. **Seamless Hybrid Infinite Scroll:** Load the first 40 entries instantly on page render, and automatically load subsequent 40-record chunks as the user scrolls near the bottom of the page, with a clear "Load More" fallback button.
2. **Server-Side Efficient Aggregates:** Compute all KPI metrics (total volume, total revenue, matching records count, ERP sync ratio) using SQL aggregate queries (`func.count`, `func.sum`) rather than iterating through all records in Python memory.
3. **Responsive Hybrid Layout:**
   - On screens $\ge 768\text{px}$: High-density, professional master data table.
   - On screens $< 768\text{px}$: Sleek transaction cards with key financial figures, status badges, and 1-tap action buttons.
4. **Mobile Toolbar & Filter Collapsibility:** Clean collapsible filter drawer on mobile with horizontal-scrolling date preset pills and touch-friendly controls.

---

## 2. Architecture & Data Flow

```
+-------------------------------------------------------------+
| Browser / Client                                            |
|                                                             |
|  [Desktop Table View]        [Mobile Card View]             |
|  (visible on >=768px)        (visible on <768px)            |
|            ^                          ^                     |
|            +-----------+--------------+                     |
|                        |                                    |
|              [IntersectionObserver]                         |
|              or "Load More" button click                    |
|                        |                                    |
|                        v                                    |
|         GET /api/entries/query?offset=40&limit=40&...       |
+------------------------|------------------------------------+
                         |
                         v
+-------------------------------------------------------------+
| FastAPI Backend (`app/routes/entry_routes.py`)              |
|                                                             |
|  1. Filter query with existing multi-criteria builder       |
|  2. Execute SQL COUNT / SUM for fast KPIs                   |
|  3. Slice query with `.offset(offset).limit(limit)`         |
|  4. Return JSON with entries, next_offset, and has_more     |
+-------------------------------------------------------------+
```

---

## 3. Detailed Component Specifications

### 3.1 Backend API Endpoints

#### 1. Updated `GET /entries` (HTML Page Load)
- Takes all existing filter parameters (`search`, `start_date`, `end_date`, `brick_type`, `payment_type`, `dispatch_point`, `synced_to_erp`, `customer`, `sort_by`, `sort_order`).
- Executes aggregate queries:
  ```python
  total_count = query.count()
  total_quantity = db.query(func.coalesce(func.sum(SalesEntry.quantity), 0)).filter(...).scalar()
  total_amount = db.query(func.coalesce(func.sum(SalesEntry.total_amount), 0)).filter(...).scalar()
  total_synced = db.query(func.count(SalesEntry.id)).filter(..., SalesEntry.synced_to_erp == True).scalar()
  ```
- Fetches initial batch: `initial_entries = query.limit(40).all()`.
- Passes `entries`, `total_count`, `has_more = (total_count > 40)`, `next_offset = 40` into `templates.TemplateResponse("entries.html", ...)`.

#### 2. New `GET /api/entries/query` (JSON Async Chunk Fetcher)
- Takes same filter parameters plus `offset: int = 0`, `limit: int = 40`.
- Builds filtered query, applies `offset(offset).limit(limit)`.
- Returns:
  ```json
  {
    "success": true,
    "entries": [
      {
        "id": 123,
        "date": "2026-09-04",
        "date_formatted": "04.09.2026",
        "customer_name": "Rahim Enterprise",
        "address": "Dhaka",
        "challan_no": "CH-1092",
        "vehicle_no": "DHK-11-2034",
        "brick_type": "1st Class",
        "quantity": 3000,
        "rate_without_fare": 12.50,
        "truck_fare": 0.0,
        "total_amount": 37500.0,
        "payment_type": "CASH",
        "dispatch_point": "FACTORY",
        "synced_to_erp": true,
        "remarks": ""
      }
    ],
    "count": 40,
    "total_count": 1250,
    "has_more": true,
    "next_offset": 80
  }
  ```

---

### 3.2 Frontend UI & Responsive Design

#### 1. Desktop vs Mobile Views
- **Desktop Table (`#entriesMasterTable`):**
  - Active at `@media (min-width: 768px)`.
  - Dense 14-column layout with hover highlights, formatted currency cells, and sort headers.
- **Mobile Card List (`#mobileCardsContainer`):**
  - Active at `@media (max-width: 767px)`.
  - Card layout:
    ```
    +-------------------------------------------------------+
    | [ 04.09.2026 ]  CH: #1092           [ Synced Badge ]  |
    |                                                       |
    | Party: Rahim Enterprise                               |
    | Location: Factory | Address: Keraniganj               |
    | [ 1st Class ] [ Cash ]                                |
    |                                                       |
    | Qty: 3,000 PIS           Total: ৳37,500               |
    | Rate: ৳12.50/unit        Vehicle: DHK-11-2034         |
    |                                                       |
    | [ Edit Entry ]                      [ Delete ]        |
    +-------------------------------------------------------+
    ```

#### 2. Hybrid Infinite Scroll Engine
- `IntersectionObserver` observing `#scrollSentinel` element:
  - If sentinel enters viewport within `rootMargin: "300px"`:
    - Checks `if (!isLoading && hasMore) loadMoreEntries();`
- `#loadMoreBtn`:
  - Always rendered below the table/cards.
  - Automatically hidden when `hasMore === false`.
  - Shows spinner icon when active: `<i data-lucide="loader-2" class="spin"></i> Loading...`.
- `#endOfDataMessage`:
  - Displays when all records have loaded: *"All X sales records loaded"*.

#### 3. Mobile Filter Drawer
- On mobile devices, the filter grid can be collapsed/expanded via a toggle button:
  `[ Filters (3 Active) | Toggle ]`.
- Keeps search bar and range pills always accessible.

---

## 4. Verification & Testing Plan
1. **Desktop Test:**
   - Load `/entries` and confirm top KPIs display correct totals.
   - Scroll down to trigger infinite scroll batch append.
   - Verify table row indices increment correctly (`1..40`, `41..80`, etc.).
   - Verify ERP sync toggle and Edit modal work on newly loaded rows.
2. **Mobile Viewport Test (via responsive emulator & dev tools):**
   - Resize viewport to 375px (mobile).
   - Ensure table is hidden and sleek cards are displayed.
   - Verify infinite scroll appends cards seamlessly on scroll.
   - Test "Load More" manual button click.
3. **Filter Continuity:**
   - Apply filters (e.g. `brick_type=1st Class`, `date_preset=this_month`).
   - Confirm pagination preserves all active filter query parameters.
4. **Excel Export Check:**
   - Confirm `/entries/export` still downloads full filtered set.
