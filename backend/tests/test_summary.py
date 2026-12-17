from datetime import UTC, datetime

from sqlalchemy import update

from app.models import Order, Refund
from test_delivery import courier, ready, trip  # noqa: F401
from test_orders import create, create_paid, customer, panel_orders, shop  # noqa: F401

TOTAL, FEE = 13100, 700


def summary(client, day=None):
    response = client.get("/api/panel/summary", params={"day": day} if day else {})
    assert response.status_code == 200, response.text
    return response.json()


def move(db, model, id, **moments):
    db.execute(update(model).where(model.id == id).values(**moments))
    db.commit()


def test_empty_day(owner):
    data = summary(owner, "2026-01-10")
    assert (data["day"], data["order_count"], data["net_cents"]) == ("2026-01-10", 0, 0)
    assert data["orders"] == data["refunds_of_other_days"] == []


def test_totals_of_today(customer, shop, owner):  # noqa: F811
    create(customer, shop)  # sem pagamento, não conta
    create_paid(customer, shop)
    customer.post(f"{create_paid(customer, shop)}/cancel")
    id = panel_orders(owner)["active"][0]["id"]
    owner.post(f"/api/panel/orders/{id}/accept")
    body = {"amount_cents": 600, "refunded_cents": 0, "reason": "Faltou o refrigerante"}
    assert owner.post(f"/api/panel/orders/{id}/refund", json=body).status_code == 200

    data = summary(owner)
    assert data["day"] == data["today"]
    assert (data["order_count"], data["canceled_count"]) == (2, 1)
    assert (data["items_cents"], data["delivery_fees_cents"]) == (2 * (TOTAL - FEE), 2 * FEE)
    assert (data["received_cents"], data["refunded_cents"]) == (2 * TOTAL, TOTAL + 600)
    assert data["net_cents"] == TOTAL - 600
    assert len(data["orders"]) == 2
    assert data["refunds_of_other_days"] == []


def test_day_follows_the_restaurant_clock(customer, shop, owner, db):  # noqa: F811
    for _ in range(2):
        create_paid(customer, shop)
    first, second = (order["id"] for order in panel_orders(owner)["active"])
    # Em São Paulo, 23:59 do dia 10 e 00:00 do dia 11.
    move(db, Order, first, paid_at=datetime(2026, 1, 11, 2, 59, tzinfo=UTC))
    move(db, Order, second, paid_at=datetime(2026, 1, 11, 3, 0, tzinfo=UTC))
    assert [order["id"] for order in summary(owner, "2026-01-10")["orders"]] == [first]
    assert [order["id"] for order in summary(owner, "2026-01-11")["orders"]] == [second]


def test_refund_counts_on_the_day_it_was_made(customer, shop, owner, db):  # noqa: F811
    customer.post(f"{create_paid(customer, shop)}/cancel")
    move(db, Order, 1, paid_at=datetime(2026, 1, 10, 15, tzinfo=UTC))
    move(db, Refund, 1, created_at=datetime(2026, 1, 12, 15, tzinfo=UTC))
    paid_day, refund_day = summary(owner, "2026-01-10"), summary(owner, "2026-01-12")
    assert (paid_day["net_cents"], paid_day["refunds_of_other_days"]) == (TOTAL, [])
    assert (refund_day["order_count"], refund_day["net_cents"]) == (0, -TOTAL)
    entry = refund_day["refunds_of_other_days"][0]
    assert (entry["order_number"], entry["amount_cents"], entry["by"]) == (1, TOTAL, None)


def test_old_order_can_still_be_refunded(customer, shop, owner, db):  # noqa: F811
    create_paid(customer, shop)
    for action in ("accept", "ready", "deliver"):
        owner.post(f"/api/panel/orders/1/{action}")
    old = datetime(2026, 1, 10, 15, tzinfo=UTC)
    move(db, Order, 1, paid_at=old, delivered_at=old)
    assert panel_orders(owner)["finished"] == []
    assert summary(owner, "2026-01-10")["orders"][0]["status"] == "delivered"
    body = {"amount_cents": 600, "refunded_cents": 0, "reason": "Item errado"}
    assert owner.post("/api/panel/orders/1/refund", json=body).status_code == 200
    today = summary(owner)
    assert (today["refunded_cents"], len(today["refunds_of_other_days"])) == (600, 1)


def test_order_out_for_delivery(trip, owner):  # noqa: F811
    orders = summary(owner)["orders"]
    out = [order for order in orders if order["status"] == "out"]
    assert out and all(order["courier"] for order in out)
    body = {"amount_cents": 600, "refunded_cents": 0, "reason": "Faltou um item"}
    assert owner.post(f"/api/panel/orders/{out[0]['id']}/refund", json=body).status_code == 200
    data = summary(owner)
    assert (data["order_count"], data["refunded_cents"]) == (len(orders), 600)


def test_only_the_owner_sees_the_summary(customer, attendant):  # noqa: F811
    assert attendant.get("/api/panel/summary").status_code == 403
    assert customer.get("/api/panel/summary").status_code == 401


def test_invalid_day(owner):
    for day in ("ontem", "0001-01-01", "9999-12-31"):
        assert owner.get("/api/panel/summary", params={"day": day}).status_code == 422
