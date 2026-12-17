import pytest
from sqlalchemy import select

from app.models import Refund
from test_orders import age, create, create_paid, customer, panel_orders, shop  # noqa: F401

TOTAL = 13100


@pytest.fixture
def accepted(customer, shop, attendant):  # noqa: F811
    url = create_paid(customer, shop)
    id = panel_orders(attendant)["active"][0]["id"]
    panel = f"/api/panel/orders/{id}"
    assert attendant.post(f"{panel}/accept").status_code == 200
    return url, panel


def refund(client, panel, cents, seen=0, reason="Faltou o refrigerante"):
    body = {"amount_cents": cents, "refunded_cents": seen, "reason": reason}
    return client.post(f"{panel}/refund", json=body)


def test_receipt_exists_only_after_payment(customer, shop):  # noqa: F811
    url = create(customer, shop)
    assert customer.get(url).json()["pix_id"] is None
    receipt = customer.post(f"{url}/simulated-payment").json()["pix_id"]
    assert len(receipt) == 32
    assert customer.get(url).json()["pix_id"] == receipt


def test_partial_refund_keeps_the_order_going(customer, accepted, owner):  # noqa: F811
    url, panel = accepted
    answer = refund(owner, panel, 600).json()
    assert (answer["status"], answer["refunded_cents"]) == ("preparing", 600)
    assert answer["refunds"][0]["by"] == "Dono"
    seen = customer.get(url).json()["refunds"][0]
    assert (seen["amount_cents"], seen["reason"]) == (600, "Faltou o refrigerante")
    assert "by" not in seen


def test_refund_after_delivery(accepted, owner):
    _, panel = accepted
    for action in ("ready", "deliver"):
        owner.post(f"{panel}/{action}")
    answer = refund(owner, panel, TOTAL).json()
    assert (answer["status"], answer["refunded_cents"]) == ("delivered", TOTAL)
    assert panel_orders(owner)["finished"][0]["refunds"][0]["amount_cents"] == TOTAL


def test_repeated_refund_is_refused(accepted, owner, db):
    _, panel = accepted
    assert [refund(owner, panel, 600).status_code for _ in range(2)] == [200, 409]
    assert len(db.scalars(select(Refund)).all()) == 1


def test_refund_never_passes_the_total(accepted, owner):
    _, panel = accepted
    assert refund(owner, panel, TOTAL + 1).status_code == 409
    assert refund(owner, panel, 13000).status_code == 200
    assert refund(owner, panel, 101, seen=13000).status_code == 409
    assert refund(owner, panel, 100, seen=13000).json()["refunded_cents"] == TOTAL


@pytest.mark.parametrize("changes", [{"cents": 0}, {"cents": -1}, {"cents": 100, "reason": " "}])
def test_invalid_refund(accepted, owner, changes):
    assert refund(owner, accepted[1], **changes).status_code == 422


def test_owner_cancels_after_accepting(customer, accepted, owner):  # noqa: F811
    url, panel = accepted
    refund(owner, panel, 600)
    answer = owner.post(f"{panel}/cancel", json={"reason": "Forno quebrou"}).json()
    assert (answer["cancel_reason"], answer["refunded_cents"]) == ("restaurant", TOTAL)
    assert [entry["amount_cents"] for entry in answer["refunds"]] == [600, TOTAL - 600]
    order = customer.get(url).json()
    assert (order["status"], order["refusal_note"]) == ("canceled", "Forno quebrou")
    assert refund(owner, panel, 1, seen=TOTAL).status_code == 409


def test_attendant_cannot_refund_or_cancel(accepted, attendant):
    _, panel = accepted
    assert refund(attendant, panel, 600).status_code == 403
    assert attendant.post(f"{panel}/cancel", json={"reason": "Teste"}).status_code == 403


def test_before_accepting_only_refusal_returns_the_money(customer, shop, owner):  # noqa: F811
    create_paid(customer, shop)
    panel = f"/api/panel/orders/{panel_orders(owner)['active'][0]['id']}"
    assert refund(owner, panel, 600).status_code == 409
    assert owner.post(f"{panel}/cancel", json={"reason": "Teste"}).status_code == 409
    answer = owner.post(f"{panel}/refuse", json={"note": ""}).json()
    assert [(entry["amount_cents"], entry["by"]) for entry in answer["refunds"]] == [(TOTAL, "Dono")]


def test_automatic_refund_has_no_author(customer, shop, owner, db):  # noqa: F811
    create_paid(customer, shop)
    age(db, paid_at=11)
    entry = panel_orders(owner)["finished"][0]["refunds"][0]
    assert (entry["amount_cents"], entry["by"]) == (TOTAL, None)


def test_unpaid_cancellation_has_no_refund(customer, shop, db):  # noqa: F811
    customer.post(f"{create(customer, shop)}/cancel")
    assert db.scalars(select(Refund)).all() == []
