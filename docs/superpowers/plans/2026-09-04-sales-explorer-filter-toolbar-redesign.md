# Sales Explorer Filter Toolbar Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign the Sales Explorer filter toolbar into a balanced 4×2 SaaS grid layout with micro-icons, active filter highlights, modern segmented range pills, and zero dead whitespace.

**Architecture:** Refactor CSS rules and HTML markup in `templates/entries.html` to establish a 4-column × 2-row desktop grid, seamless responsive wrapping, active state styling for non-default filters, and a unified footer with active count indicators.

**Tech Stack:** HTML5, Vanilla CSS (CSS Grid & Flexbox), Jinja2 Templating, Lucide Icons, Vanilla JavaScript.

---

### Task 1: Refactor Filter Toolbar CSS in `templates/entries.html`

**Files:**
- Modify: `templates/entries.html:20-150` and `templates/entries.html:270-328`

**Interfaces:**
- Produces: CSS classes `.filter-grid-4x2`, `.filter-field`, `.filter-label-icon`, `.filter-input-active`, `.segmented-range-bar`, `.range-pill-seg`, `.search-wrapper-saas`, `.filter-footer-row`.

- [ ] **Step 1: Define CSS Grid, segmented pill bar, and active state styles**

```css
/* 4x2 Balanced SaaS Filter Grid */
.filter-grid-4x2 {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 14px 16px;
    margin-top: 16px;
}
.filter-field {
    display: flex;
    flex-direction: column;
    gap: 5px;
}
.filter-label-icon {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    font-weight: 600;
    color: #475569;
    text-transform: capitalize;
    letter-spacing: 0.2px;
}
.filter-control-active {
    border-color: #3b82f6 !important;
    background-color: #eff6ff !important;
    font-weight: 600;
    color: #1e40af;
}
.segmented-range-bar {
    display: inline-flex;
    align-items: center;
    background: #f1f5f9;
    padding: 3px;
    border-radius: 8px;
    border: 1px solid #e2e8f0;
    gap: 2px;
}
.range-pill-seg {
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 500;
    border-radius: 6px;
    color: #64748b;
    text-decoration: none;
    transition: all 0.15s ease;
    white-space: nowrap;
}
.range-pill-seg:hover {
    color: #0f172a;
}
.range-pill-seg.active {
    background: #ffffff;
    color: #2563eb;
    font-weight: 600;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}
```

- [ ] **Step 2: Define Responsive Breakpoints for Tablet & Mobile**

```css
@media (max-width: 1023.98px) and (min-width: 768px) {
    .filter-grid-4x2 {
        grid-template-columns: repeat(2, 1fr) !important;
    }
}
@media (max-width: 767.98px) {
    .filter-grid-4x2 {
        grid-template-columns: 1fr !important;
    }
}
```

- [ ] **Step 3: Verify CSS syntax and styles**

Run: `python -m pytest tests/test_entries_query.py`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add templates/entries.html
git commit -m "style(ui): add 4x2 balanced grid and segmented pill styles for filter toolbar"
```

---

### Task 2: Reorganize Toolbar Markup in `templates/entries.html`

**Files:**
- Modify: `templates/entries.html:383-520`

**Interfaces:**
- Consumes: Query state variables (`search`, `start_date`, `end_date`, `customer`, `brick_type`, `payment_type`, `dispatch_point`, `synced_to_erp`, `sort_by`, `sort_order`, `customers`, `brick_types`, `payment_types`, `dispatch_points`).
- Produces: Clean 4×2 markup structure, micro-icons for all 8 labels, active filter highlighting, and unified footer.

- [ ] **Step 1: Implement Header Bar (Search & Segmented Presets)**
Replace top row with unified search (featuring search icon, clear button, `[/]` hint) and `.segmented-range-bar`.

- [ ] **Step 2: Implement Balanced 4×2 Filter Grid**
Arrange the 8 controls into the 4 columns:
- Col 1 (Timeline): From Date, To Date
- Col 2 (Entity): Party / Customer, Dispatch Point
- Col 3 (Product & Pay): Brick Type, Payment Mode
- Col 4 (System & Sort): AutoBiz ERP Sync, Sort Order (field + asc/desc)
Add `filter-control-active` CSS class to any control with an active non-empty/non-default selection.

- [ ] **Step 3: Implement Footer Bar**
Add active filter count badge on the left, clear link if active count > 0, and Reset/Apply buttons on the right.

- [ ] **Step 4: Run Tests to Verify Rendering**

Run: `python -m pytest tests/test_entries_query.py`
Expected: PASS (Status 200, contains "Sales Entries Registry")

- [ ] **Step 5: Commit**

```bash
git add templates/entries.html
git commit -m "feat(ui): implement balanced 4x2 grid layout and micro-icons in filter toolbar"
```

---

### Task 3: Client-side Keyboard Shortcut & Dynamic Enhancements

**Files:**
- Modify: `templates/entries.html` (inside `<script>`)

- [ ] **Step 1: Ensure keyboard shortcut `/` focuses the search bar**
- [ ] **Step 2: Add quick-clear functionality for active filters**
- [ ] **Step 3: Verify all test cases pass**

Run: `python -m pytest tests/test_entries_query.py`
Expected: 4 passed

- [ ] **Step 4: Commit and Push**

```bash
git add templates/entries.html
git commit -m "feat(ui): complete sales explorer filter toolbar redesign"
git push origin main
```
