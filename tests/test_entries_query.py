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

