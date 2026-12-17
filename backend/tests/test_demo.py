import pytest
from conftest import sign_in
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app import demo as demo_data
from app.demo import PASSWORD, prepare
from app.main import app_from_environment, create_app
from app.models import Restaurant, User


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo")
    sessions = prepare(folder / "demo.sqlite3")
    yield create_app(folder, sessions, simulated_payment=True)
    sessions.kw["bind"].dispose()


def test_restaurant_is_open_with_illustrated_menu(demo):
    client = TestClient(demo)
    menu = client.get("/api/menu").json()
    assert menu["restaurant"]["status"] == "open"
    photo = client.get(menu["categories"][0]["items"][0]["photo_url"])
    assert photo.headers["content-type"].startswith("image/svg+xml")


def test_every_status_appears_in_the_panel(demo):
    owner = sign_in(demo, "helena", PASSWORD)
    active = owner.get("/api/panel/orders").json()["active"]
    assert {order["status"] for order in active} == {"paid", "preparing", "ready", "out"}
    assert owner.get("/api/panel/summary").json()["order_count"] >= 1


def test_courier_is_on_the_road(demo):
    client = TestClient(demo)
    body = {"login": "marcos", "password": PASSWORD}
    token = client.post("/api/delivery/session", json=body).json()["token"]
    state = client.get("/api/delivery", headers={"Authorization": f"Bearer {token}"}).json()
    assert len(state["stops"]) == 2


def test_data_stays_until_a_reset(tmp_path):
    path = tmp_path / "demo.sqlite3"

    def name():
        with sessions() as db:
            assert db.scalar(select(func.count()).select_from(User)) == 4
            return db.get_one(Restaurant, 1).name

    sessions = prepare(path)
    with sessions.begin() as db:
        db.execute(update(Restaurant).values(name="Outro nome"))
    sessions.kw["bind"].dispose()
    sessions = prepare(path)
    assert name() == "Outro nome"
    sessions.kw["bind"].dispose()
    sessions = prepare(path, reset=True)
    assert name() != "Outro nome"
    sessions.kw["bind"].dispose()


FLAGS = ("MENU_FLOW_OFFLINE", "MENU_FLOW_SIMULATED_PAYMENT", "MENU_FLOW_SIMULATED_LOCATION")


@pytest.fixture
def environment(monkeypatch, tmp_path):
    for name in FLAGS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MENU_FLOW_DATABASE_URL", "postgresql+psycopg://ninguem@127.0.0.1:1/nada")
    monkeypatch.setattr(demo_data, "DATABASE", tmp_path / "demo.sqlite3")
    return monkeypatch


def engine_of(app):
    return app.state.sessions.kw["bind"]


def test_flag_off_is_the_online_version(environment, tmp_path):
    app = app_from_environment()
    assert engine_of(app).dialect.name == "postgresql"
    assert not app.state.simulated_payment and app.state.simulated_location is None
    client = TestClient(app)
    assert client.get("/api/features").json() == {"local_map": False}
    assert client.get("/map/sao-paulo.pmtiles").status_code == 404
    assert not (tmp_path / "demo.sqlite3").exists()


def test_flag_on_is_the_offline_version(environment, tmp_path):
    environment.setenv("MENU_FLOW_OFFLINE", "1")
    # O conteúdo das ruas depende do mapa baixado, que não está no repositório.
    environment.setattr("app.main.load_streets", lambda: "ruas")
    app = app_from_environment()
    assert engine_of(app).dialect.name == "sqlite"
    assert app.state.simulated_payment and app.state.simulated_location == "ruas"
    client = TestClient(app)
    assert client.get("/api/features").json() == {"local_map": True}
    assert client.get("/api/menu").json()["restaurant"]["status"] == "open"
    engine_of(app).dispose()
