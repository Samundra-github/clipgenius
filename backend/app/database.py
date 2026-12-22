from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine():
    settings = get_settings()
    url = settings.DATABASE_URL
    connect_args = {}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 30}
    eng = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)

    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

    return eng


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    import app.models.entities  # noqa: F401
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    if "projects" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("projects")}
        if "user_id" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE projects ADD COLUMN user_id VARCHAR(64)"))
    if "users" in inspector.get_table_names():
        ucols = {c["name"] for c in inspector.get_columns("users")}
        with engine.begin() as conn:
            if "plan" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN plan VARCHAR(32) DEFAULT 'free'"))
            if "paid_credits" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN paid_credits INTEGER DEFAULT 0"))
            if "daily_free_used_date" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN daily_free_used_date VARCHAR(16)"))
            if "daily_free_used_count" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN daily_free_used_count INTEGER DEFAULT 0"))
            if "google_sub" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR(128)"))
            if "email_verified" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN DEFAULT 0"))
            if "auth_provider" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(32) DEFAULT 'google'"))
            if "free_exports_used" not in ucols:
                conn.execute(text("ALTER TABLE users ADD COLUMN free_exports_used INTEGER DEFAULT 0"))
