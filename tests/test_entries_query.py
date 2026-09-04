import pytest
from fastapi.testclient import TestClient
from main import app
from app.auth import create_session_token, SESSION_COOKIE_NAME
from app.models import User

client = TestClient(app)
token = create_session_token(1)
client.cookies.set(SESSION_COOKIE_NAME, token)


def test_api_entries_query_pagination():
    response = client.get("/api/entries/query?limit=5&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "entries" in data
    assert "count" in data
    assert "total_count" in data
    assert "has_more" in data
    assert "next_offset" in data
    assert len(data["entries"]) <= 5
    if data["entries"]:
        entry = data["entries"][0]
        assert "customer_name" in entry
        assert "date_formatted" in entry
        assert "total_amount" in entry
        assert "synced_to_erp" in entry

def test_api_entries_query_filtering():
    response = client.get("/api/entries/query?brick_type=1st+Class&limit=10")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    for e in data["entries"]:
        assert e["brick_type"] == "1st Class"

def test_entries_html_initial_render():
    response = client.get("/entries")
    assert response.status_code == 200
    assert "Sales Entries Registry" in response.text
    assert "Matching Entries" in response.text


def test_entries_html_redesigned_toolbar():
    # 1. Default render (no active filters)
    response = client.get("/entries")
    assert response.status_code == 200
    assert "filter-grid-4x2" in response.text
    assert "search-wrapper-saas" in response.text
    assert "segmented-range-bar" in response.text
    assert "All records shown (No filters applied)" in response.text

    # 2. Filtered render (with active filters)
    response_filtered = client.get("/entries?brick_type=1st+Class&payment_type=CASH")
    assert response_filtered.status_code == 200
    assert "filter-control-active" in response_filtered.text
    assert "2 Filters Active" in response_filtered.text
    assert "Clear all" in response_filtered.text


def test_postgres_aggregate_compatibility():
    from sqlalchemy.dialects import postgresql
    from sqlalchemy import func, case
    from app.database import SessionLocal
    from app.models import SalesEntry
    from app.routes.entry_routes import build_filtered_query

    db = SessionLocal()
    query, _, _ = build_filtered_query(db, search="test")
    stats_query = query.with_entities(
        func.count(SalesEntry.id).label("total_count"),
        func.coalesce(func.sum(SalesEntry.quantity), 0).label("tot_qty"),
        func.coalesce(func.sum(SalesEntry.total_amount), 0).label("tot_amt"),
        func.coalesce(func.sum(case((SalesEntry.synced_to_erp == True, 1), else_=0)), 0).label("tot_synced")
    )
    compiled_sql = str(stats_query.statement.compile(dialect=postgresql.dialect()))
    assert "ORDER BY" not in compiled_sql, "PostgreSQL aggregate queries must not contain ORDER BY without GROUP BY"
    assert "sales_entries.date" not in compiled_sql
    db.close()


def test_entries_html_selection_elements():
    response = client.get("/entries")
    assert response.status_code == 200
    assert "selectAllCheckbox" in response.text
    assert "bulkActionBar" in response.text
    assert "bulkDeleteBtn" in response.text
    assert "entry-checkbox" in response.text
    assert "toggleSelectAllBtn" in response.text


def test_bulk_delete_unauthorized():
    unauth_client = TestClient(app)
    response = unauth_client.post("/api/entries/bulk-delete", json={"entry_ids": [1, 2]})
    assert response.status_code == 401
    assert response.json().get("error") == "Unauthorized"


def test_bulk_delete_invalid_payload():
    # Empty entry_ids
    response = client.post("/api/entries/bulk-delete", json={"entry_ids": []})
    assert response.status_code == 400

    # Non-list entry_ids
    response = client.post("/api/entries/bulk-delete", json={"entry_ids": "invalid"})
    assert response.status_code == 400

    # Non-integer entries
    response = client.post("/api/entries/bulk-delete", json={"entry_ids": ["abc", "def"]})
    assert response.status_code == 400


def test_bulk_delete_success():
    from datetime import date
    from app.database import SessionLocal
    from app.models import SalesEntry

    db = SessionLocal()
    # Create test entries
    e1 = SalesEntry(
        date=date.today(),
        serial_no=99001,
        customer_name="Bulk Delete Test 1",
        brick_type="1st Class",
        quantity=1000,
        rate_without_fare=10.0,
        total_amount=10000.0,
        payment_type="CASH",
        dispatch_point="FACTORY",
        synced_to_erp=False
    )
    e2 = SalesEntry(
        date=date.today(),
        serial_no=99002,
        customer_name="Bulk Delete Test 2",
        brick_type="Picket",
        quantity=500,
        rate_without_fare=9.5,
        total_amount=4750.0,
        payment_type="ADVANCE",
        dispatch_point="FACTORY",
        synced_to_erp=False
    )
    db.add_all([e1, e2])
    db.commit()
    db.refresh(e1)
    db.refresh(e2)
    id1, id2 = e1.id, e2.id
    db.close()

    # Perform bulk delete
    response = client.post("/api/entries/bulk-delete", json={"entry_ids": [id1, id2]})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["deleted_count"] == 2

    # Verify records no longer exist in DB
    verify_db = SessionLocal()
    remaining = verify_db.query(SalesEntry).filter(SalesEntry.id.in_([id1, id2])).all()
    assert len(remaining) == 0
    verify_db.close()


