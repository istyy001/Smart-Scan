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
    assert matched[0]["product_code"] == "146002"  # 1st Class mapped to 146002


def test_all_brick_product_code_mappings():
    from app.routes.api_routes import get_product_code
    expected_mappings = {
        "picket": "146001",
        "Picket": "146001",
        "1st class": "146002",
        "1st Class": "146002",
        "2nd class": "146003",
        "2nd Class": "146003",
        "bolder": "146004",
        "Bolder": "146004",
        "siptin": "146005",
        "Siptin": "146005",
        "Macadam": "146006",
        "macadam": "146006",
        "adhla": "146007",
        "Adhla": "146007",
        "Rabish": "146008",
        "rabish": "146008",
    }
    for brick_name, expected_code in expected_mappings.items():
        assert get_product_code(brick_name) == expected_code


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


def test_transport_payable_account_mappings():
    from app.routes.api_routes import get_transport_payable_account
    
    # "M" cases -> Abdul Mannan- Truck Fare Payable
    assert get_transport_payable_account("M") == "Abdul Mannan- Truck Fare Payable"
    assert get_transport_payable_account("m") == "Abdul Mannan- Truck Fare Payable"
    assert get_transport_payable_account("Mannan") == "Abdul Mannan- Truck Fare Payable"
    assert get_transport_payable_account("Abdul Mannan") == "Abdul Mannan- Truck Fare Payable"
    assert get_transport_payable_account("M-01") == "Abdul Mannan- Truck Fare Payable"
    assert get_transport_payable_account("এম") == "Abdul Mannan- Truck Fare Payable"

    # "R" cases -> Md. Rajib-Truck Fare
    assert get_transport_payable_account("R") == "Md. Rajib-Truck Fare"
    assert get_transport_payable_account("r") == "Md. Rajib-Truck Fare"
    assert get_transport_payable_account("Rajib") == "Md. Rajib-Truck Fare"
    assert get_transport_payable_account("Md. Rajib") == "Md. Rajib-Truck Fare"
    assert get_transport_payable_account("R-02") == "Md. Rajib-Truck Fare"
    assert get_transport_payable_account("আর") == "Md. Rajib-Truck Fare"

    # "own" / self delivery cases -> Empty string (nothing in extension filler)
    assert get_transport_payable_account("own") == ""
    assert get_transport_payable_account("Own") == ""
    assert get_transport_payable_account("uom") == ""
    assert get_transport_payable_account("won") == ""
    assert get_transport_payable_account("nij") == ""
    assert get_transport_payable_account("নিজ") == ""

    # Blank / None cases -> Empty string
    assert get_transport_payable_account("") == ""
    assert get_transport_payable_account(None) == ""


def test_ext_get_entries_includes_ledger_and_transport(api_test_setup):
    headers = {"X-API-Key": api_test_setup["api_key"]}
    res = client.get(f"/api/ext/entries?date={api_test_setup['date']}&include_synced=true", headers=headers)
    assert res.status_code == 200
    data = res.json()
    matched = [e for e in data["entries"] if e["id"] == api_test_setup["entry_id"]]
    assert len(matched) == 1
    # Check that ledger_page, transport_payable, and unit_price fields exist in output
    assert "ledger_page" in matched[0]
    assert "transport_payable" in matched[0]
    assert "unit_price" in matched[0]
    assert matched[0]["unit_price"] == 11.7

