import threading
from datetime import UTC, datetime, timedelta
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.main import run_job
from app.models import Order
from app.orders import cancel_overdue

keys = count(1)


@pytest.fixture
def shop(owner):
    """Restaurante aberto, com pizza (tamanho obrigatório e adicionais) e refrigerante."""
    settings = {
        "name": "Cantina",
        "phone": "(11) 3333-4444",
        "timezone": "America/Sao_Paulo",
        "delivery_fee_cents": 700,
        "minimum_order_cents": 2000,
    }
    hours = [{"weekday": day, "opens": 0, "closes": 0} for day in range(7)]

    def post(path, body):
        response = owner.post(f"/api/panel{path}", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def option(name, price):
        return {"name": name, "price_cents": price}

    assert owner.put("/api/panel/settings", json=settings).is_success
    assert owner.put("/api/panel/settings/hours", json=hours).is_success
    neighborhood = post("/settings/neighborhoods", {"name": "Centro"})["neighborhoods"][0]["id"]
    sizes = [option("Média", 0), option("Grande", 1500)]
    size = {"name": "Tamanho", "min_choices": 1, "max_choices": 1, "options": sizes}
    extras = [option("Bacon", 400), option("Milho", 200)]
    extra = {"name": "Adicionais", "min_choices": 0, "max_choices": 2, "options": extras}
    groups = [post("/menu/groups", size)["id"], post("/menu/groups", extra)["id"]]
    item = {"category_id": post("/menu/categories", {"name": "Tudo"})["id"], "visible": True}
    pizza = item | {"name": "Pizza", "price_cents": 4000, "group_ids": groups}
    soda = item | {"name": "Refrigerante", "price_cents": 600, "group_ids": []}
    ids = {
        o["name"]: o["id"]
        for group in owner.get("/api/panel/menu").json()["groups"]
        for o in group["options"]
    }
    return ids | {
        "pizza": post("/menu/items", pizza)["id"],
        "soda": post("/menu/items", soda)["id"],
        "neighborhood": neighborhood,
    }


@pytest.fixture
def customer(app, shop):
    return TestClient(app)


def order_body(shop, **changes):
    lines = [
        {
            "item_id": shop["pizza"],
            "quantity": 2,
            "option_ids": [shop["Bacon"], shop["Grande"]],
            "note": "Sem cebola",
        },
        {"item_id": shop["soda"], "quantity": 1, "option_ids": []},
    ]
    return {
        "request_key": f"{next(keys):032x}",
        "customer_name": "Bia",
        "customer_phone": "(11) 98888-7777",
        "neighborhood_id": shop["neighborhood"],
        "street": "Rua das Flores",
        "street_number": "10",
        "lines": lines,
        "expected_total_cents": 2 * 5900 + 600 + 700,
    } | changes


def create(client, shop, **changes):
    response = client.post("/api/orders", json=order_body(shop, **changes))
    assert response.status_code == 201, response.text
    return f"/api/orders/{response.json()['token']}"


def create_paid(client, shop):
    url = create(client, shop)
    assert client.post(f"{url}/simulated-payment").json()["status"] == "paid"
    return url


def line(shop, *options, item="pizza", quantity=1):
    return {
        "item_id": shop[item],
        "quantity": quantity,
        "option_ids": [shop[name] for name in options],
    }


def panel_orders(client):
    return client.get("/api/panel/orders").json()


def age(db, **minutes):
    changes = {
        field: datetime.now(UTC) - timedelta(minutes=value) for field, value in minutes.items()
    }
    db.execute(update(Order).values(**changes))
    db.commit()


def test_whole_path(customer, shop, attendant):
    url = create(customer, shop)
    assert panel_orders(attendant)["active"] == []  # sem pagamento, não aparece

    paid = customer.post(f"{url}/simulated-payment").json()
    assert 590 <= paid["seconds_left"] <= 600
    order = panel_orders(attendant)["active"][0]
    assert order["customer_phone"] == "(11) 98888-7777"
    assert order["lines"][0] == {
        "name": "Pizza",
        "quantity": 2,
        "unit_price_cents": 5900,
        "options": [
            {"group": "Tamanho", "name": "Grande", "price_cents": 1500},
            {"group": "Adicionais", "name": "Bacon", "price_cents": 400},
        ],
        "note": "Sem cebola",
    }
    for action, status in [("accept", "preparing"), ("ready", "ready"), ("deliver", "delivered")]:
        answer = attendant.post(f"/api/panel/orders/{order['id']}/{action}")
        assert answer.json()["status"] == status
        assert customer.get(url).json()["status"] == status
    orders = panel_orders(attendant)
    assert orders["active"] == []
    assert orders["finished"][0]["answered_by"] == "Ana"
    assert orders["finished"][0]["refunded_cents"] == 0


def test_customer_does_not_see_panel_data(customer, shop):
    order = customer.get(create(customer, shop)).json()
    assert not {"id", "customer_phone", "answered_by"} & set(order)


def test_resending_does_not_duplicate(customer, shop, db):
    body = order_body(shop)
    answers = [customer.post("/api/orders", json=body).json() for _ in range(2)]
    assert answers[0] == answers[1]
    assert db.scalar(select(func.count()).select_from(Order)) == 1


def test_simultaneous_resend_does_not_duplicate(app, customer, shop, db):
    body = order_body(shop)
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.append(TestClient(app).post("/api/orders", json=body)))
        for _ in range(6)
    ]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert {answer.status_code for answer in answers} == {201}
    assert len({answer.text for answer in answers}) == 1
    assert db.scalar(select(func.count()).select_from(Order)) == 1


@pytest.mark.parametrize(
    "options",
    [
        [],  # falta o tamanho
        ["Média", "Grande"],  # mais de um tamanho
        ["Média", "Bacon", "Bacon"],
    ],
)
def test_wrong_options_are_refused(customer, shop, options):
    body = order_body(shop, lines=[line(shop, *options)], expected_total_cents=4700)
    assert customer.post("/api/orders", json=body).status_code == 409


def test_option_of_another_item_is_refused(customer, shop):
    lines = [line(shop, "Bacon", item="soda", quantity=5)]
    body = order_body(shop, lines=lines, expected_total_cents=3700)
    assert customer.post("/api/orders", json=body).status_code == 409


def test_price_comes_from_the_server(customer, shop):
    body = order_body(shop, expected_total_cents=100)
    response = customer.post("/api/orders", json=body)
    assert response.status_code == 409
    assert "preços mudaram" in response.json()["detail"]


def test_minimum_ignores_the_delivery_fee(customer, shop):
    body = order_body(
        shop, lines=[line(shop, item="soda", quantity=3)], expected_total_cents=1800 + 700
    )
    assert "mínimo" in customer.post("/api/orders", json=body).json()["detail"]


def test_huge_order_is_refused(customer, shop):
    lines = [line(shop, "Grande", quantity=50)] * 50
    body = order_body(shop, lines=lines, expected_total_cents=2500 * 5500 + 700)
    assert customer.post("/api/orders", json=body).status_code == 409


def test_sold_out_blocks_the_order(customer, shop, attendant):
    def mark(kind, id, sold_out):
        url = f"/api/panel/menu/{kind}/{id}/sold-out"
        assert attendant.put(url, json={"sold_out": sold_out}).status_code == 204

    def pizza_available():
        items = customer.get("/api/menu").json()["categories"][0]["items"]
        return next(item["available"] for item in items if item["name"] == "Pizza")

    mark("options", shop["Bacon"], True)
    assert customer.post("/api/orders", json=order_body(shop)).status_code == 409
    assert pizza_available()
    mark("options", shop["Bacon"], False)

    # Sem nenhum tamanho, não dá para pedir a pizza.
    mark("options", shop["Média"], True)
    mark("options", shop["Grande"], True)
    assert not pizza_available()
    mark("options", shop["Média"], False)
    mark("options", shop["Grande"], False)

    mark("items", shop["pizza"], True)
    assert customer.post("/api/orders", json=order_body(shop)).status_code == 409


def test_hidden_item_is_not_public(customer, shop, owner):
    menu = owner.get("/api/panel/menu").json()
    soda = next(i for i in menu["categories"][0]["items"] if i["name"] == "Refrigerante")
    owner.put(f"/api/panel/menu/items/{soda['id']}", json=soda | {"visible": False})
    assert "Refrigerante" not in customer.get("/api/menu").text
    assert customer.post("/api/orders", json=order_body(shop)).status_code == 409


def test_paused_restaurant_refuses_new_orders_but_keeps_paid_ones(customer, shop, attendant):
    create_paid(customer, shop)
    attendant.put("/api/panel/settings/paused", json={"paused": True})
    assert customer.post("/api/orders", json=order_body(shop)).status_code == 409
    order = panel_orders(attendant)["active"][0]
    assert attendant.post(f"/api/panel/orders/{order['id']}/accept").status_code == 200


def test_menu_change_keeps_old_orders(customer, shop, owner):
    url = create_paid(customer, shop)
    owner.delete(f"/api/panel/menu/items/{shop['pizza']}")
    order = customer.get(url).json()
    assert (order["lines"][0]["name"], order["total_cents"]) == ("Pizza", 13100)


def test_customer_cancels_until_accepted(customer, shop, attendant):
    unpaid = customer.post(f"{create(customer, shop)}/cancel").json()
    assert (unpaid["status"], unpaid["refunded_cents"]) == ("canceled", 0)

    paid = customer.post(f"{create_paid(customer, shop)}/cancel").json()
    assert (paid["cancel_reason"], paid["refunded_cents"]) == ("customer", 13100)

    url = create_paid(customer, shop)
    order = panel_orders(attendant)["active"][0]
    attendant.post(f"/api/panel/orders/{order['id']}/accept")
    assert customer.post(f"{url}/cancel").status_code == 409
    assert customer.get(url).json()["status"] == "preparing"


def test_accept_and_cancel_at_the_same_time_have_one_winner(app, customer, shop, attendant):
    for _ in range(5):
        url = create_paid(customer, shop)
        id = panel_orders(attendant)["active"][-1]["id"]
        codes = []
        barrier = threading.Barrier(2)

        def send(client, path):
            barrier.wait()
            codes.append(client.post(path).status_code)

        threads = [
            threading.Thread(target=send, args=(customer, f"{url}/cancel")),
            threading.Thread(target=send, args=(attendant, f"/api/panel/orders/{id}/accept")),
        ]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        assert sorted(codes) == [200, 409]


def test_refusal_refunds_and_tells_the_reason(customer, shop, attendant):
    url = create_paid(customer, shop)
    id = panel_orders(attendant)["active"][0]["id"]
    attendant.post(f"/api/panel/orders/{id}/refuse", json={"note": "Acabou o gás"})
    order = customer.get(url).json()
    assert (order["status"], order["cancel_reason"]) == ("canceled", "refused")
    assert (order["refusal_note"], order["refunded_cents"]) == ("Acabou o gás", 13100)


def test_steps_cannot_be_skipped(customer, shop, attendant):
    create_paid(customer, shop)
    id = panel_orders(attendant)["active"][0]["id"]
    for action in ("ready", "deliver"):
        assert attendant.post(f"/api/panel/orders/{id}/{action}").status_code == 409


def test_unanswered_order_is_canceled_without_any_screen(customer, shop, sessions, db):
    url = create_paid(customer, shop)
    age(db, paid_at=9.9)
    run_job(sessions, cancel_overdue)
    assert customer.get(url).json()["status"] == "paid"
    age(db, paid_at=10)
    run_job(sessions, cancel_overdue)
    db.expire_all()
    order = db.scalar(select(Order))
    assert (order.cancel_reason, order.refunded_cents) == ("no_answer", order.total_cents)


def test_late_accept_is_refused(customer, shop, attendant, db):
    url = create_paid(customer, shop)
    id = panel_orders(attendant)["active"][0]["id"]
    age(db, paid_at=11)
    assert attendant.post(f"/api/panel/orders/{id}/accept").status_code == 409
    assert customer.get(url).json()["cancel_reason"] == "no_answer"


def test_unpaid_order_expires(customer, shop, attendant, db):
    url = create(customer, shop)
    age(db, created_at=16)
    assert customer.post(f"{url}/simulated-payment").status_code == 409
    order = customer.get(url).json()
    assert (order["cancel_reason"], order["refunded_cents"]) == ("not_paid", 0)
    assert panel_orders(attendant)["finished"] == []


def test_accepted_order_does_not_expire(customer, shop, attendant, sessions, db):
    url = create_paid(customer, shop)
    attendant.post(f"/api/panel/orders/{panel_orders(attendant)['active'][0]['id']}/accept")
    age(db, paid_at=60, created_at=61)
    run_job(sessions, cancel_overdue)
    assert customer.get(url).json()["status"] == "preparing"


def test_link_expires_a_day_after_the_end(customer, shop, db):
    url = create(customer, shop)
    customer.post(f"{url}/cancel")
    age(db, canceled_at=23 * 60)
    assert customer.get(url).status_code == 200
    age(db, canceled_at=25 * 60)
    assert customer.get(url).status_code == 404


def test_payment_cannot_be_simulated_when_turned_off(app, customer, shop):
    url = create(customer, shop)
    app.state.simulated_payment = False
    assert customer.post(f"{url}/simulated-payment").status_code == 404
    assert customer.get(url).json()["can_simulate_payment"] is False
    assert customer.post("/api/orders", json=order_body(shop)).status_code == 409


def test_too_many_orders_from_one_address(customer, shop):
    body = [order_body(shop) for _ in range(21)]
    codes = [customer.post("/api/orders", json=data).status_code for data in body]
    assert codes == [201] * 20 + [429]
