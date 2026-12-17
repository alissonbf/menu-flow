import threading
import time

import pytest
from conftest import PASSWORD, sign_in
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Trip
from test_orders import create_paid, customer, panel_orders, shop  # noqa: F401

HERE = {"lat": -23.55, "lng": -46.63, "accuracy": 8}


def add_courier(app, owner, name, login):
    body = {"name": name, "login": login, "role": "courier", "password": PASSWORD}
    id = owner.post("/api/panel/team", json=body).json()["id"]
    client = TestClient(app)
    answer = client.post("/api/delivery/session", json={"login": login, "password": PASSWORD})
    client.headers["Authorization"] = f"Bearer {answer.json()['token']}"
    client.courier_id = id
    return client


@pytest.fixture
def courier(app, owner):
    return add_courier(app, owner, "Caio Lima", "caio")


@pytest.fixture
def ready(customer, shop, attendant):  # noqa: F811
    """Cria pedidos prontos; devolve (link do cliente, id) de cada um."""

    def make(count=1, status="ready"):
        made = []
        for _ in range(count):
            url = create_paid(customer, shop)
            id = panel_orders(attendant)["active"][-1]["id"]
            for action in ("accept", "ready")[: 2 if status == "ready" else 1]:
                assert attendant.post(f"/api/panel/orders/{id}/{action}").is_success
            made.append((url, id))
        return made

    return make


def assign(client, id, courier_id):
    return client.post(f"/api/panel/orders/{id}/assign", json={"courier_id": courier_id})


def start(courier, *ids):
    return courier.post("/api/delivery/trip", json={"order_ids": list(ids)})


def locate(courier, age=0, **changes):
    now = int(time.time() * 1000) + 3_600_000  # celular uma hora adiantado
    body = HERE | {"sent_at": now, "fix_at": now - age * 1000} | changes
    return courier.post("/api/delivery/position", json=body)


@pytest.fixture
def trip(ready, courier, attendant):
    """Dois pedidos na rua, o segundo como primeira parada."""
    (first, a), (second, b) = ready(2)
    for id in (a, b):
        assert assign(attendant, id, courier.courier_id).is_success
    assert start(courier, b, a).is_success
    return (first, a), (second, b)


def test_every_route_requires_a_courier(app, attendant):
    paths = attendant.get("/openapi.json").json()["paths"]
    token = attendant.cookies["menu_flow_session"]
    checked = 0
    for path, methods in paths.items():
        if not path.startswith("/api/delivery"):
            continue
        for method in methods:
            if (method, path) == ("post", "/api/delivery/session"):
                continue
            for headers in ({}, {"Authorization": f"Bearer {token}"}):
                url = path.replace("{id}", "1")
                answer = TestClient(app).request(method, url, json={}, headers=headers)
                assert answer.status_code == 401, (method, path)
                checked += 1
    assert checked >= 14


def test_panel_and_app_accesses_do_not_mix(app, courier, attendant):
    body = {"login": "caio", "password": PASSWORD}
    assert TestClient(app).post("/api/panel/session", json=body).status_code == 403
    body = {"login": "ana", "password": PASSWORD}
    assert TestClient(app).post("/api/delivery/session", json=body).status_code == 403
    token = courier.headers["Authorization"].split()[1]
    cookie = {"Cookie": f"menu_flow_session={token}"}
    assert TestClient(app).get("/api/panel/orders", headers=cookie).status_code == 401


def test_sign_out(courier):
    assert courier.delete("/api/delivery/session").status_code == 204
    assert courier.get("/api/delivery").status_code == 401


def test_courier_sees_only_assigned_orders(ready, courier, attendant, app, owner):
    other = add_courier(app, owner, "Bruna", "bruna")
    (_, a), (_, b) = ready(2)
    assign(attendant, a, courier.courier_id)
    assign(attendant, b, other.courier_id)
    state = courier.get("/api/delivery").json()
    assert [order["id"] for order in state["ready"]] == [a]
    assert state["ready"][0]["street"] == "Rua das Flores"
    assert start(courier, b).status_code == 409


def test_assignment_can_come_before_ready(ready, courier, attendant):
    [(_, id)] = ready(1, "preparing")
    assert assign(attendant, id, courier.courier_id).json()["courier"]["name"] == "Caio Lima"
    assert [o["id"] for o in courier.get("/api/delivery").json()["preparing"]] == [id]
    assert start(courier, id).status_code == 409
    attendant.post(f"/api/panel/orders/{id}/ready")
    assert start(courier, id).status_code == 200


def test_only_active_couriers_receive_orders(ready, courier, attendant, owner):
    [(_, id)] = ready()
    me = owner.get("/api/panel/session").json()["id"]
    for wrong in (me, 999):
        assert assign(attendant, id, wrong).status_code == 409
    body = {"name": "Caio", "role": "courier", "active": False}
    owner.put(f"/api/panel/team/{courier.courier_id}", json=body)
    assert assign(attendant, id, courier.courier_id).status_code == 409


def test_order_before_accepting_cannot_be_assigned(customer, shop, courier, attendant):  # noqa: F811
    create_paid(customer, shop)
    id = panel_orders(attendant)["active"][0]["id"]
    assert assign(attendant, id, courier.courier_id).status_code == 409


def test_trip_from_start_to_end(trip, courier, customer, attendant, db):  # noqa: F811
    (first, a), (second, b) = trip
    assert [o["id"] for o in courier.get("/api/delivery").json()["stops"]] == [b, a]
    assert panel_orders(attendant)["couriers"][0]["out"] == 2
    assert customer.get(first).json()["delivery"]["stops_before"] == 1
    assert customer.get(second).json()["delivery"] == {
        "courier": "Caio",
        "stops_before": 0,
        "position": None,
    }

    assert locate(courier).json() == {"active": True}
    assert customer.get(first).json()["delivery"]["position"] == HERE | {"age_seconds": 0}

    state = courier.post(f"/api/delivery/orders/{b}/deliver").json()
    assert [o["id"] for o in state["stops"]] == [a]
    delivered = customer.get(second).json()
    assert (delivered["status"], delivered["delivery"]) == ("delivered", None)
    assert customer.get(first).json()["delivery"]["stops_before"] == 0

    assert locate(courier).json() == {"active": True}
    courier.post(f"/api/delivery/orders/{a}/deliver")
    assert locate(courier).json() == {"active": False}
    ended = db.scalars(select(Trip)).one()
    assert ended.ended_at and (ended.lat, ended.lng, ended.accuracy, ended.fix_at) == (None,) * 4


def test_other_customers_never_show(trip, customer, courier):  # noqa: F811
    (first, _), _ = trip
    assert set(customer.get(first).json()["delivery"]) == {"courier", "stops_before", "position"}


def test_reorder(trip, courier, customer):  # noqa: F811
    (first, a), (_, b) = trip
    state = courier.put("/api/delivery/trip/stops", json={"order_ids": [a, b]}).json()
    assert [o["id"] for o in state["stops"]] == [a, b]
    assert customer.get(first).json()["delivery"]["stops_before"] == 0
    for wrong in ([a], [a, a], [a, b, 999]):
        answer = courier.put("/api/delivery/trip/stops", json={"order_ids": wrong})
        assert answer.status_code == 409


def test_repeated_delivery_is_harmless(trip, courier):
    (_, a), _ = trip
    answers = [courier.post(f"/api/delivery/orders/{a}/deliver") for _ in range(2)]
    assert [answer.status_code for answer in answers] == [200, 200]


def test_one_trip_at_a_time(trip, ready, courier, attendant):
    [(_, id)] = ready()
    assign(attendant, id, courier.courier_id)
    assert start(courier, id).status_code == 409
    for _, stop in trip:
        courier.post(f"/api/delivery/orders/{stop}/deliver")
    assert start(courier, id).status_code == 200


def test_failed_delivery_returns_to_the_restaurant(trip, courier, customer, attendant):  # noqa: F811
    (first, a), (_, b) = trip
    courier.post(f"/api/delivery/orders/{a}/fail", json={"reason": "Cliente ausente"})
    assert [o["id"] for o in courier.get("/api/delivery").json()["stops"]] == [b]
    order = next(o for o in panel_orders(attendant)["active"] if o["id"] == a)
    assert (order["status"], order["courier"]) == ("ready", None)
    assert order["delivery_problem"] == "Cliente ausente"
    seen = customer.get(first)
    assert seen.json()["delivery_failed"] and "Cliente ausente" not in seen.text

    courier.post(f"/api/delivery/orders/{b}/deliver")
    assign(attendant, a, courier.courier_id)
    assert start(courier, a).is_success
    assert not customer.get(first).json()["delivery_failed"]


def test_failure_requires_a_reason(trip, courier):
    (_, a), _ = trip
    answer = courier.post(f"/api/delivery/orders/{a}/fail", json={"reason": " "})
    assert answer.status_code == 422


def test_restaurant_takes_orders_back(trip, courier, attendant, owner):
    (_, a), (_, b) = trip
    answer = assign(attendant, a, None).json()
    assert (answer["status"], answer["courier"]) == ("ready", None)
    owner.post(f"/api/panel/orders/{b}/cancel", json={"reason": "Cliente desistiu"})
    assert courier.get("/api/delivery").json()["stops"] == []
    assert locate(courier).json() == {"active": False}


def test_staff_can_close_a_delivery(trip, attendant, courier):
    (_, a), _ = trip
    assert attendant.post(f"/api/panel/orders/{a}/deliver").json()["status"] == "delivered"


def test_simultaneous_last_stops_end_the_trip(trip, courier, attendant):
    (_, a), (_, b) = trip
    calls = [
        lambda: courier.post(f"/api/delivery/orders/{a}/deliver"),
        lambda: attendant.post(f"/api/panel/orders/{b}/deliver"),
    ]
    threads = [threading.Thread(target=call) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert locate(courier).json() == {"active": False}


def test_old_position_does_not_replace_a_newer_one(trip, courier, customer):  # noqa: F811
    (first, _), _ = trip
    locate(courier, age=30)
    assert 29 <= customer.get(first).json()["delivery"]["position"]["age_seconds"] <= 32
    locate(courier, age=5)
    locate(courier, age=60, lat=0)
    assert customer.get(first).json()["delivery"]["position"]["lat"] == HERE["lat"]


@pytest.mark.parametrize("changes", [{"lat": 91}, {"accuracy": -1}, {"lng": None}])
def test_invalid_position(trip, courier, changes):
    assert locate(courier, **changes).status_code == 422


def test_courier_with_orders_cannot_leave(trip, courier, owner):
    body = {"name": "Caio", "role": "courier", "active": False}
    path = f"/api/panel/team/{courier.courier_id}"
    assert owner.put(path, json=body).status_code == 409
    for _, id in trip:
        courier.post(f"/api/delivery/orders/{id}/deliver")
    assert owner.put(path, json=body).is_success
    assert courier.get("/api/delivery").status_code == 401
