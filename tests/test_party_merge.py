import pytest
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from main import app
from app.database import SessionLocal
from app.auth import create_session_token, SESSION_COOKIE_NAME
from app.models import Customer, CustomerAlias, SalesEntry, User
from app.services.party_service import normalize_customer_name, merge_customers

client = TestClient(app)
token = create_session_token(1)
client.cookies.set(SESSION_COOKIE_NAME, token)


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_merge_customers_service_and_api(db_session: Session):
    # Setup test customers and entries
    src_name = "TestBoromolla-12"
    tgt_name = "TestBoromola-12"

    # Clean previous if any
    db_session.query(SalesEntry).filter(SalesEntry.customer_name.in_([src_name, tgt_name])).delete(synchronize_session=False)
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name.in_([src_name, tgt_name])).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name.in_([src_name, tgt_name])).delete(synchronize_session=False)
    db_session.commit()

    cust_src = Customer(name=src_name, address="Comilla Road", ledger_page="12")
    cust_tgt = Customer(name=tgt_name, address="Comilla Bypass", ledger_page="12")
    db_session.add_all([cust_src, cust_tgt])
    db_session.commit()

    entry1 = SalesEntry(
        date=date.today(),
        customer_name=src_name,
        customer_id=cust_src.id,
        brick_type="1st Class",
        quantity=2000,
        total_amount=24000,
    )
    entry2 = SalesEntry(
        date=date.today(),
        customer_name=src_name,
        customer_id=cust_src.id,
        brick_type="1st Class",
        quantity=3000,
        total_amount=36000,
    )
    entry3 = SalesEntry(
        date=date.today(),
        customer_name=tgt_name,
        customer_id=cust_tgt.id,
        brick_type="1st Class",
        quantity=1000,
        total_amount=12000,
    )
    db_session.add_all([entry1, entry2, entry3])
    db_session.commit()

    # Call merge API
    response = client.post(
        "/api/customers/merge",
        json={"source_name": src_name, "target_name": tgt_name}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["updated_count"] == 2
    assert data["target_name"] == tgt_name

    # Verify SalesEntry records
    db_session.expire_all()
    entries = db_session.query(SalesEntry).filter(SalesEntry.customer_name == tgt_name).all()
    assert len(entries) == 3
    for e in entries:
        assert e.customer_id == cust_tgt.id

    # Verify duplicate Customer deleted
    src_check = db_session.query(Customer).filter(Customer.name == src_name).first()
    assert src_check is None

    # Verify CustomerAlias record created
    alias = db_session.query(CustomerAlias).filter(CustomerAlias.alias_name == src_name).first()
    assert alias is not None
    assert alias.canonical_name == tgt_name
    assert alias.customer_id == cust_tgt.id

    # Test normalization function
    assert normalize_customer_name(src_name, db_session) == tgt_name
    assert normalize_customer_name(src_name.lower(), db_session) == tgt_name

    # Cleanup
    db_session.query(SalesEntry).filter(SalesEntry.customer_name == tgt_name).delete(synchronize_session=False)
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name == src_name).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name == tgt_name).delete(synchronize_session=False)
    db_session.commit()


def test_merge_validation_errors():
    # Same name
    res = client.post("/api/customers/merge", json={"source_name": "Rahim", "target_name": "rahim"})
    assert res.status_code == 400
    assert "cannot be identical" in res.json()["error"]

    # Missing name
    res = client.post("/api/customers/merge", json={"source_name": "", "target_name": "Rahim"})
    assert res.status_code == 400

    # Unauthenticated
    unauthed = TestClient(app)
    res = unauthed.post("/api/customers/merge", json={"source_name": "A", "target_name": "B"})
    assert res.status_code == 401


def test_customers_list_api():
    res = client.get("/api/customers/list")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert "customers" in data
    assert "aliases" in data
    assert isinstance(data["customers"], list)


def test_alias_cascade_merge(db_session: Session):
    a = "TestPartyA"
    b = "TestPartyB"
    c = "TestPartyC"

    # Clean
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name.in_([a, b, c])).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name.in_([a, b, c])).delete(synchronize_session=False)
    db_session.commit()

    cust_a = Customer(name=a)
    cust_b = Customer(name=b)
    cust_c = Customer(name=c)
    db_session.add_all([cust_a, cust_b, cust_c])
    db_session.commit()

    # Merge A into B
    merge_customers(db_session, a, b)
    assert normalize_customer_name(a, db_session) == b

    # Merge B into C (should cascade A -> C as well)
    merge_customers(db_session, b, c)
    assert normalize_customer_name(b, db_session) == c
    assert normalize_customer_name(a, db_session) == c

    # Cleanup
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name.in_([a, b, c])).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name.in_([a, b, c])).delete(synchronize_session=False)
    db_session.commit()


def test_upload_commit_normalizes_aliases(db_session: Session):
    canonical = "StandardCustomer"
    alias = "StandardCustomerSpellingVariant"

    # Cleanup
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name == alias).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name.in_([canonical, alias])).delete(synchronize_session=False)
    db_session.commit()

    cust = Customer(name=canonical, address="Dhaka")
    db_session.add(cust)
    db_session.flush()

    calias = CustomerAlias(alias_name=alias, canonical_name=canonical, customer_id=cust.id)
    db_session.add(calias)
    db_session.commit()

    # Commit entry with the alias spelling
    commit_payload = {
        "date": "2026-09-05",
        "entries": [
            {
                "serial_no": 1,
                "customer_name": alias,
                "brick_type": "1st Class",
                "quantity": 2500,
                "rate_without_fare": 10.0,
                "total_amount": 25000,
                "payment_type": "CASH"
            }
        ]
    }
    res = client.post("/upload/commit", json=commit_payload)
    assert res.status_code == 200
    assert res.json()["success"] is True

    # Verify that the entry was saved under the canonical customer name
    db_session.expire_all()
    saved_entry = db_session.query(SalesEntry).filter(SalesEntry.customer_name == canonical).first()
    assert saved_entry is not None
    assert saved_entry.customer_id == cust.id

    # Verify no customer with alias was created
    alias_cust = db_session.query(Customer).filter(Customer.name == alias).first()
    assert alias_cust is None

    # Cleanup
    db_session.query(SalesEntry).filter(SalesEntry.id == saved_entry.id).delete(synchronize_session=False)
    db_session.query(CustomerAlias).filter(CustomerAlias.alias_name == alias).delete(synchronize_session=False)
    db_session.query(Customer).filter(Customer.name == canonical).delete(synchronize_session=False)
    db_session.commit()


def test_delete_customer_api(db_session: Session):
    # Create a temporary customer with an alias
    temp_cust = Customer(name="Temporary Dummy Customer", address="Old Warehouse", ledger_page="M")
    db_session.add(temp_cust)
    db_session.flush()

    temp_alias = CustomerAlias(alias_name="temp dummy", canonical_name=temp_cust.name, customer_id=temp_cust.id)
    db_session.add(temp_alias)
    db_session.commit()

    cust_id = temp_cust.id

    # Delete via API
    res = client.delete(f"/api/customers/{cust_id}")
    assert res.status_code == 200
    assert res.json()["success"] is True

    # Confirm deleted
    db_session.expire_all()
    assert db_session.query(Customer).filter(Customer.id == cust_id).first() is None
    assert db_session.query(CustomerAlias).filter(CustomerAlias.alias_name == "temp dummy").first() is None


def test_seed_canonical_parties(db_session):
    from app.services.party_service import seed_canonical_parties
    # Seed without overwrite
    seed_canonical_parties(db_session, overwrite=False)

    # Verify Cash Sale (Factory) and R.M Green Flare exist
    cash_sale = db_session.query(Customer).filter(Customer.name == "Cash Sale (Factory)").first()
    assert cash_sale is not None

    rm_green = db_session.query(Customer).filter(Customer.name == "R.M Green Flare").first()
    assert rm_green is not None


