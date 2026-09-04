import pytest
from fastapi.testclient import TestClient
from main import app
from app.database import get_db
from app.models import User, SalesEntry
from app.auth import hash_password
from datetime import date

client = TestClient(app)


@pytest.fixture
def api_test_setup():
    db = next(get_db())
    # Find or create a client user with an API key
    user = db.query(User).filter(User.username == "client").first()
    if not user:
        user = User(
            username="client",
            password_hash=hash_password("client123"),
            role="client",
            credits=50,
            api_key="test_client_key_123",
        )
        db.add(user)
        db.commit()
    else:
        user.api_key = "test_client_key_123"
        db.commit()

    # Create a test sales entry for today
    today = date.today()
    entry = SalesEntry(
        customer_name="Test Party",
        brick_type="1st Class",
        quantity=5000,
        rate_without_fare=10.5,
        truck_fare=0.75,
        loading_unloading=0.25,
        sales_commission=0.20,
        total_amount=58500,
        payment_type="DUE",
        date=today,
        synced_to_erp=False,
    )
    db.add(entry)
    db.commit()

    yield {"api_key": "test_client_key_123", "entry_id": entry.id, "date": today.isoformat()}

    # Clean up entry
    db.delete(entry)
    db.commit()


def test_ext_get_entries(api_test_setup):
    headers = {"X-API-Key": api_test_setup["api_key"]}
    res = client.get(f"/api/ext/entries?date={api_test_setup['date']}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "entries" in data
    assert "user" in data
    assert data["user"]["role"] == "client"
    matched = [e for e in data["entries"] if e["id"] == api_test_setup["entry_id"]]
    assert len(matched) == 1
    assert matched[0]["loading_unloading"] == 0.25
    assert matched[0]["sales_commission"] == 0.20
    assert matched[0]["payment_type"] == "DUE"


def test_ext_mark_synced_and_include_synced(api_test_setup):
    headers = {"X-API-Key": api_test_setup["api_key"]}
    entry_id = api_test_setup["entry_id"]

    # Mark as synced
    sync_res = client.post(f"/api/ext/entries/{entry_id}/synced", headers=headers)
    assert sync_res.status_code == 200
    assert sync_res.json()["success"] is True

    # When include_synced=False (default), entry should not appear
    res_unsynced = client.get(f"/api/ext/entries?date={api_test_setup['date']}&include_synced=false", headers=headers)
    assert not any(e["id"] == entry_id for e in res_unsynced.json()["entries"])

    # When include_synced=True, entry appears with synced_to_erp=True
    res_synced = client.get(f"/api/ext/entries?date={api_test_setup['date']}&include_synced=true", headers=headers)
    matched = [e for e in res_synced.json()["entries"] if e["id"] == entry_id]
    assert len(matched) == 1
    assert matched[0]["synced_to_erp"] is True
