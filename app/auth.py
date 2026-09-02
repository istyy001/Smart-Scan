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

SESSION_COOKIE_NAME = "setusync_session"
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


def ensure_admin_exists(db: Session):
    """Create the admin user if it doesn't exist."""
    existing = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
    if not existing:
        admin = User(
            username=settings.ADMIN_USERNAME,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            api_key=generate_api_key(),
        )
        db.add(admin)
        db.commit()
        print(f"[SetuSync] Admin user created: {settings.ADMIN_USERNAME}")
