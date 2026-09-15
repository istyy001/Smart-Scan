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
    """Verify that only admin users can delete entries; client users are rejected with 403."""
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

    # Ensure test admin user exists
    admin_user = db_session.query(User).filter(User.username == "test_admin_role").first()
    if not admin_user:
        admin_user = User(
            username="test_admin_role",
            password_hash=hash_password("pass123"),
            role="admin",
            credits=999999,
        )
        db_session.add(admin_user)
        db_session.commit()

    # Create a test entry to delete
    entry = SalesEntry(
        date=date.today(),
        customer_name="DeleteTestCustomer",
        brick_type="1st Class",
        quantity=500,
        total_amount=6000,
    )
    db_session.add(entry)
    db_session.commit()
    entry_id = entry.id

    client = TestClient(app)

    # 1. Unauthenticated request -> 401
    resp_anon = client.delete(f"/api/entries/{entry_id}")
    assert resp_anon.status_code == 401

    # 2. Client role user -> 403 Forbidden
    client_token = create_session_token(client_user.id)
    client.cookies.set(SESSION_COOKIE_NAME, client_token)
    resp_client = client.delete(f"/api/entries/{entry_id}")
    assert resp_client.status_code == 403
    assert "Admin access required" in resp_client.json()["error"]

    # Client bulk delete -> 403 Forbidden
    resp_bulk_client = client.post("/api/entries/bulk-delete", json={"entry_ids": [entry_id]})
    assert resp_bulk_client.status_code == 403

    # 3. Admin role user -> 200 OK
    admin_token = create_session_token(admin_user.id)
    client.cookies.set(SESSION_COOKIE_NAME, admin_token)
    resp_admin = client.delete(f"/api/entries/{entry_id}")
    assert resp_admin.status_code == 200
    assert resp_admin.json()["success"] is True

    # Verify deleted from DB
    deleted = db_session.query(SalesEntry).filter(SalesEntry.id == entry_id).first()
    assert deleted is None


def test_env_path_calculation():
    """Verify that api_routes resolves the true project root for .env."""
    import app.routes.api_routes as api_routes
    module_dir = os.path.dirname(os.path.abspath(api_routes.__file__))
    project_root = os.path.dirname(os.path.dirname(module_dir))

    # Project root must contain requirements.txt and main.py
    assert os.path.exists(os.path.join(project_root, "main.py"))
    assert os.path.exists(os.path.join(project_root, "requirements.txt"))
