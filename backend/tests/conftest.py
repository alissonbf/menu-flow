import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app.db import create_tables, database_url, session_factory
from app.main import BACKEND_DIR, create_app
from app.models import OWNER, Base, User
from app.security import hash_password

PASSWORD = "senha-de-teste"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def sessions(tmp_path_factory):
    """Banco próprio dos testes, recriado a cada execução."""
    base = make_url(os.environ.get("MENU_FLOW_TEST_DATABASE_URL") or database_url())
    if base.get_backend_name() == "sqlite":
        path = tmp_path_factory.mktemp("banco") / "teste.sqlite3"
        factory = session_factory(f"sqlite:///{path}")
        create_tables(factory)
        yield factory
        factory.kw["bind"].dispose()
        return
    name = base.database if base.database.endswith("_test") else f"{base.database}_test"
    url = base.set(database=name).render_as_string(hide_password=False)
    admin = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["url"] = url
    command.upgrade(config, "head")
    factory = session_factory(url)
    yield factory
    factory.kw["bind"].dispose()


@pytest.fixture
def db(sessions):
    with sessions() as db:
        if db.get_bind().dialect.name == "sqlite":
            for table in reversed(Base.metadata.sorted_tables):
                if table.name != "restaurant":
                    db.execute(table.delete())
        else:
            db.execute(
                text(
                    "TRUNCATE users, login_sessions, categories, items, photos, option_groups,"
                    " options, item_option_groups, opening_hours, neighborhoods, orders, trips,"
                    " order_lines, refunds RESTART IDENTITY"
                )
            )
        db.execute(
            text(
                "UPDATE restaurant SET name = '', phone = '', timezone = 'America/Sao_Paulo',"
                " delivery_fee_cents = NULL, minimum_order_cents = 0, paused = false"
            )
        )
        db.add(
            User(name="Dono", login="dono", role=OWNER, password_hash=PASSWORD_HASH, active=True)
        )
        db.commit()
        yield db


@pytest.fixture
def app(tmp_path, sessions, db):
    return create_app(tmp_path, sessions, simulated_payment=True)


def sign_in(app, login, password=PASSWORD):
    client = TestClient(app)
    response = client.post("/api/panel/session", json={"login": login, "password": password})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def owner(app):
    return sign_in(app, "dono")


@pytest.fixture
def attendant(app, owner):
    body = {"name": "Ana", "login": "ana", "role": "attendant", "password": PASSWORD}
    assert owner.post("/api/panel/team", json=body).status_code == 201
    return sign_in(app, "ana")
