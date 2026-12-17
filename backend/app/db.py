import os
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Banco do compose.yaml, só para desenvolvimento.
DEV_DATABASE_URL = "postgresql+psycopg://menuflow:menuflow@127.0.0.1:5433/menuflow"


def database_url() -> str:
    return os.environ.get("MENU_FLOW_DATABASE_URL", DEV_DATABASE_URL)


def session_factory(url: str | None = None) -> sessionmaker[Session]:
    # Não conecta aqui: o teste de localização funciona sem banco.
    return sessionmaker(create_engine(url or database_url(), pool_pre_ping=True))


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as db:
        yield db
