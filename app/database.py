from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import settings

# Handle SQLite vs PostgreSQL connection args & pool resiliency
connect_args = {}
engine_kwargs = {"pool_pre_ping": True}

if settings.is_sqlite:
    connect_args = {"check_same_thread": False}
else:
    # Serverless cloud Postgres (Neon/Supabase) recycle idle connections
    engine_kwargs["pool_recycle"] = 300

engine = create_engine(settings.DATABASE_URL, connect_args=connect_args, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency that provides a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables and run safe column migrations for existing databases."""
    import app.models  # Ensure all models are registered with Base.metadata
    Base.metadata.create_all(bind=engine)

    try:
        with engine.connect() as conn:
            inspector = inspect(engine)
            if "users" in inspector.get_table_names():
                columns = [col["name"] for col in inspector.get_columns("users")]
                if "role" not in columns:
                    conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'client'"))
                    conn.commit()
                if "credits" not in columns:
                    conn.execute(text("ALTER TABLE users ADD COLUMN credits INTEGER DEFAULT 0"))
                    conn.commit()
    except Exception as e:
        print(f"[SetuSync Migration Note] {e}")

