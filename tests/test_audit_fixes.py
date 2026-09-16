import os
import pytest
from datetime import date
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from main import app
from app.database import SessionLocal
from app.auth import create_session_token, SESSION_COOKIE_NAME, hash_password
from app.models import SalesEntry, User


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_cors_policy_trusted_origins():
    """Verify CORS headers for trusted origins and Chrome extension regex."""
    client = TestClient(app)

    # 1. Localhost should be allowed
    resp = client.get("/health", headers={"Origin": "http://localhost:8000"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:8000"
    assert resp.headers.get("access-control-allow-credentials") == "true"

    # 2. Chrome extension scheme should be allowed by regex
    resp_ext = client.get("/health", headers={"Origin": "chrome-extension://abcdefghijklmnop123456"})
    assert resp_ext.status_code == 200
    assert resp_ext.headers.get("access-control-allow-origin") == "chrome-extension://abcdefghijklmnop123456"

    # 3. Untrusted origin should NOT be reflected with credentials
    resp_bad = client.get("/health", headers={"Origin": "https://malicious-evil-site.com"})
    assert resp_bad.status_code == 200
    assert resp_bad.headers.get("access-control-allow-origin") != "https://malicious-evil-site.com"


def test_entry_deletion_access_control(db_session: Session):
    """Verify that any authenticated user (client or admin) can delete entries; unauthenticated is rejected with 401."""
    # Ensure test client user exists
    client_user = db_session.query(User).filter(User.username == "test_client_role").first()
    if not client_user:
        client_user = User(
            username="test_client_role",
            password_hash=hash_password("pass123"),
            role="client",
            credits=5,
        )
        db_session.add(client_user)
        db_session.commit()

    # Create test entries to delete
    entry1 = SalesEntry(
        date=date.today(),
        customer_name="DeleteTestCustomer1",
        brick_type="1st Class",
        quantity=500,
        total_amount=6000,
    )
    entry2 = SalesEntry(
        date=date.today(),
        customer_name="DeleteTestCustomer2",
        brick_type="2nd Class",
        quantity=300,
        total_amount=3300,
    )
    db_session.add_all([entry1, entry2])
    db_session.commit()
    eid1, eid2 = entry1.id, entry2.id

    client = TestClient(app)

    # 1. Unauthenticated request -> 401
    resp_anon = client.delete(f"/api/entries/{eid1}")
    assert resp_anon.status_code == 401

    # 2. Client role user can delete single entry -> 200 OK
    client_token = create_session_token(client_user.id)
    client.cookies.set(SESSION_COOKIE_NAME, client_token)
    resp_client = client.delete(f"/api/entries/{eid1}")
    assert resp_client.status_code == 200
    assert resp_client.json()["success"] is True

    # 3. Client role user can bulk delete entries -> 200 OK
    resp_bulk_client = client.post("/api/entries/bulk-delete", json={"entry_ids": [eid2]})
    assert resp_bulk_client.status_code == 200
    assert resp_bulk_client.json()["success"] is True

    # Verify both deleted from DB
    assert db_session.query(SalesEntry).filter(SalesEntry.id.in_([eid1, eid2])).count() == 0


def test_env_path_calculation():
    """Verify that api_routes resolves the true project root for .env."""
    import app.routes.api_routes as api_routes
    module_dir = os.path.dirname(os.path.abspath(api_routes.__file__))
    project_root = os.path.dirname(os.path.dirname(module_dir))

    # Project root must contain requirements.txt and main.py
    assert os.path.exists(os.path.join(project_root, "main.py"))
    assert os.path.exists(os.path.join(project_root, "requirements.txt"))
