from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
)

SessionFactory = sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


def get_database_session() -> Iterator[Session]:
    """Provide a database session to a FastAPI request and close it afterward."""
    with SessionFactory() as session:
        yield session