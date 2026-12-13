from collections.abc import Generator
from pathlib import Path

from fastapi import Request
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from aster_backend.config import get_settings


class Base(DeclarativeBase):
    pass


def create_database_engine(url: str | None = None):
    database_url = url or get_settings().database_url
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite:") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


engine = create_database_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(request: Request) -> Generator[Session, None, None]:
    session = request.app.state.session_factory()
    actor_id = getattr(request.state, "actor_id", None)
    if actor_id:
        session.info["actor_id"] = actor_id
    try:
        yield session
    finally:
        session.close()


@event.listens_for(Session, "after_begin")
def _set_postgres_user_context(session: Session, transaction, connection) -> None:
    actor_id = session.info.get("actor_id")
    if connection.dialect.name == "postgresql":
        connection.execute(text("SET LOCAL ROLE aster_app"))
        if actor_id:
            connection.execute(
                text("SELECT set_config('app.user_id', :actor_id, true)"),
                {"actor_id": actor_id},
            )
        if session.info.get("is_admin"):
            connection.execute(text("SELECT set_config('app.is_admin', 'true', true)"))


def run_migrations(engine) -> None:
    from alembic import command
    from alembic.config import Config

    config_path = Path(__file__).resolve().parents[2] / "alembic.ini"
    config = Config(str(config_path))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
