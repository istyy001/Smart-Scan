import pytest
from app.database import init_db, SessionLocal
from app.auth import ensure_admin_exists, ensure_client_exists


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Ensure database schema is initialized and migrated before tests run."""
    init_db()
    db = SessionLocal()
    try:
        ensure_admin_exists(db)
        ensure_client_exists(db)
    finally:
        db.close()
