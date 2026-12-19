from collections.abc import Generator
from datetime import datetime, timezone
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.config import get_settings

class Base(DeclarativeBase):
    pass

def utcnow() -> datetime:
    # Stored as naive UTC consistently in PostgreSQL and the SQLite test backend.
    return datetime.now(timezone.utc).replace(tzinfo=None)

def iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec='seconds') + 'Z' if value else None

def normalize_url(url: str) -> str:
    for prefix in ('postgres://', 'postgresql://'):
        if url.startswith(prefix):
            return 'postgresql+psycopg://' + url[len(prefix):]
    return url

url = normalize_url(get_settings().database_url)
kwargs = {'pool_pre_ping': True}
if url.startswith('sqlite'):
    kwargs['connect_args'] = {'check_same_thread': False, 'timeout': 30}
else:
    # PgBouncer-safe: do not depend on connection-level prepared statement state.
    kwargs.update(pool_size=5, max_overflow=5,
                  connect_args={'prepare_threshold': None, 'connect_timeout': 15})
engine = create_engine(url, **kwargs)
if url.startswith('sqlite'):
    @event.listens_for(engine, 'connect')
    def sqlite_pragmas(conn, record):
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=True)

def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise
