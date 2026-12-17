import os
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Banco do compose.yaml, só para desenvolvimento.
DEV_DATABASE_URL = "postgresql+psycopg://menuflow:menuflow@127.0.0.1:5433/menuflow"


def database_url() -> str:
    return os.environ.get("MENU_FLOW_DATABASE_URL", DEV_DATABASE_URL)


def prepare_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def connect(connection, _):
        connection.isolation_level = None  # quem abre as transações é o begin abaixo
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 30000")

    @event.listens_for(engine, "begin")
    def begin(connection):
        write = connection.get_execution_options().get("write_lock")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")


def session_factory(url: str | None = None) -> sessionmaker[Session]:
    # Não conecta aqui: o teste de localização funciona sem banco.
    engine = create_engine(url or database_url(), pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        prepare_sqlite(engine)
    return sessionmaker(engine)


def lock_sqlite(db: Session) -> None:
    """O SQLite não trava linhas (FOR UPDATE): trava o banco até o fim da transação."""
    if db.get_bind().dialect.name == "sqlite":
        db.connection(execution_options={"write_lock": True})


def create_tables(sessions: sessionmaker[Session]) -> None:
    """Cria um banco SQLite vazio. As migrações são só do PostgreSQL."""
    from .models import Base, Restaurant

    Base.metadata.create_all(sessions.kw["bind"])
    with sessions.begin() as db:
        db.add(Restaurant(id=1))


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as db:
        lock_sqlite(db)
        yield db
