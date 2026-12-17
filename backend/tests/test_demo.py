import pytest
from conftest import sign_in
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.demo import PASSWORD, prepare
from app.main import create_app
from app.models import Restaurant, User


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo")
    sessions = prepare(folder / "demo.sqlite3", reset=False)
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

    sessions = prepare(path, reset=False)
    with sessions.begin() as db:
        db.execute(update(Restaurant).values(name="Outro nome"))
    sessions.kw["bind"].dispose()
    sessions = prepare(path, reset=False)
    assert name() == "Outro nome"
    sessions.kw["bind"].dispose()
    sessions = prepare(path, reset=True)
    assert name() != "Outro nome"
    sessions.kw["bind"].dispose()
