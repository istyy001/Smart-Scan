import secrets
from datetime import datetime, timedelta

from passlib.context import CryptContext
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from fastapi import Request, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.models import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
serializer = URLSafeTimedSerializer(settings.SECRET_KEY)

SESSION_COOKIE_NAME = "smart_scanner_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_session_token(user_id: int) -> str:
    """Create a signed session token."""
    return serializer.dumps({"user_id": user_id})


def verify_session_token(token: str) -> dict | None:
    """Verify and decode a session token. Returns None if invalid."""
    try:
        return serializer.loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def generate_api_key() -> str:
    """Generate a random API key for the Chrome extension."""
    return secrets.token_hex(32)


def get_current_user(request: Request, db: Session) -> User | None:
    """Extract the current user from the session cookie."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    data = verify_session_token(token)
    if not data:
        return None
    user = db.query(User).filter(User.id == data["user_id"]).first()
    return user


def require_login(request: Request, db: Session) -> User:
    """Require a logged-in user, redirect to login if not authenticated."""
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def verify_api_key(api_key: str, db: Session) -> User | None:
    """Verify an API key for the Chrome extension."""
    if not api_key:
        return None
    return db.query(User).filter(User.api_key == api_key).first()


def require_admin(request: Request, db: Session) -> User:
    """Require an admin user; raise 403 or redirect."""
    user = require_login(request, db)
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def ensure_admin_exists(db: Session):
    """Create the admin user if it doesn't exist, or ensure admin role & unlimited credits."""
    existing = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if not existing:
        admin = User(
            username=settings.ADMIN_USERNAME,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            api_key=generate_api_key(),
            role="admin",
            credits=999999,
        )
        db.add(admin)
        db.commit()
        print(f"[Smart Scan] Admin user created: {settings.ADMIN_USERNAME}")
    else:
        if existing.role != "admin" or existing.credits < 1000:
            existing.role = "admin"
            existing.credits = 999999
            db.commit()


def ensure_client_exists(db: Session):
    """Create the default client user if it doesn't exist."""
    existing = db.query(User).filter(User.username == "client").first()
    if not existing:
        client = User(
            username="client",
            password_hash=hash_password("client123"),
            api_key=generate_api_key(),
            role="client",
            credits=5,  # 5 complimentary trial credits
        )
        db.add(client)
        db.commit()
        print("[Smart Scan] Client user created: client")

