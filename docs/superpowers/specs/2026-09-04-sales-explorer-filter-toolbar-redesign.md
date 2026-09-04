# Sales Explorer Filter Toolbar Redesign Spec

## Problem Statement
The current filter toolbar in the Sales Explorer (`templates/entries.html`) has an unbalanced layout:
1. **Uneven Grid & Dead Space**: Row 1 contains 6 columns crammed together, while Row 2 contains only 2 columns (`AutoBiz ERP Sync` and `Sort Order`), leaving 66% of the row as dead, empty space.
2. **Disconnected Controls**: The search bar and range presets ("All Time", "Today", "This Week", "This Month") sit at the top without visual cohesion, and the "Sort Order" dropdowns are squeezed awkwardly.
3. **Lack of Active State Feedback**: Users cannot immediately see which filters are actively narrowing the data without inspecting every dropdown individually.
4. **Action Button Placement**: The "Reset" and "Apply" buttons sit in an isolated bottom row with no contextual feedback about active filters.

## Goals & Success Criteria
- **Balanced 4×2 Grid**: Exactly 4 equal columns and 2 rows on desktop (≥1024px), transitioning smoothly to 2 columns on tablet (768px-1023px) and 1 column on mobile (<768px). Zero awkward empty void.
- **Micro-Icon Typography**: Each filter label features a subtle micro-icon (Calendar, User, Layers, Credit Card, Map Pin, Refresh, Arrow Up/Down) for effortless scanning.
- **Active State Highlights**: Any select or input with a non-default active value receives an accent highlight (`#eff6ff` background tint and `#3b82f6` border) and active filter counter in the footer.
- **Modern Segmented Range Control**: Clean iOS/macOS-style segmented pill container with active depth styling.
- **Search Bar Polish**: Clean search bar with embedded Lucide search icon, clear `[×]` button, and `[/]` keyboard focus hint.

## Detailed Layout & Field Mapping

### 1. Header Row
- **Search Bar (Left, flex-grow)**:
  - Input field with `search` icon on left, `[×]` clear button on right when text is present, and a subtle keyboard hint badge `[/]`.
- **Segmented Range Control (Right)**:
  - Container with `#f1f5f9` background, `3px` padding, `border-radius: 8px`.
  - Pills: `All Time`, `Today`, `This Week`, `This Month`.
  - Active pill: Pure white background, bold weight, `box-shadow: 0 1px 2px rgba(0,0,0,0.08)`.

### 2. 4×2 Balanced Filter Grid
```
+-----------------------------------------------------------------------------------------------+
| Col 1: Timeline         | Col 2: Entity           | Col 3: Product & Pay   | Col 4: System & Sort     |
+-------------------------+-------------------------+------------------------+--------------------------+
| From Date               | Party / Customer        | Brick Type             | AutoBiz ERP Sync         |
| [<input type="date">]   | [<select customer>]     | [<select brick_type>]  | [<select synced_to_erp>] |
+-------------------------+-------------------------+------------------------+--------------------------+
| To Date                 | Dispatch Point          | Payment Mode           | Sort Order               |
| [<input type="date">]   | [<select dispatch_pt>]  | [<select payment_type>]| [<select> + <asc/desc>]  |
+-----------------------------------------------------------------------------------------------+
```

- **Col 1 (Timeline)**:
  - `start_date` (`From Date` with `<i data-lucide="calendar">`)
  - `end_date` (`To Date` with `<i data-lucide="calendar">`)
- **Col 2 (Entity & Logistics)**:
  - `customer` (`Party / Customer` with `<i data-lucide="building-2">`)
  - `dispatch_point` (`Dispatch Point` with `<i data-lucide="map-pin">`)
- **Col 3 (Product & Payment)**:
  - `brick_type` (`Brick Type` with `<i data-lucide="layers">`)
  - `payment_type` (`Payment Mode` with `<i data-lucide="credit-card">`)
- **Col 4 (System & Sorting)**:
  - `synced_to_erp` (`AutoBiz ERP Sync` with `<i data-lucide="refresh-cw">`)
  - `sort_by` + `sort_order` (`Sort Order` with `<i data-lucide="arrow-up-down">`)

### 3. Footer Bar
- **Left**:
  - Live Active Filter Indicator:
    - If any filters active: `<span class="badge badge-blue"><i data-lucide="filter"></i> X Filters Active</span> <a href="/entries">Clear all</a>`
    - If no filters active: `<span class="text-xs text-muted">Showing all records</span>`
- **Right**:
  - `<a href="/entries" class="btn btn-ghost btn-sm">Reset Filters</a>`
  - `<button type="submit" class="btn btn-primary btn-sm">Apply Filters</button>`

### 4. Responsive Rules
- `≥1024px`: 4 columns.
- `768px - 1023px`: 2 columns.
- `<768px`: Collapsible behind "More Filters" toggle button with 1 column grid.
