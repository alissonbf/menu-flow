"""Pedidos no painel, para dono e atendente."""

from datetime import UTC, datetime, timedelta

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .. import orders
from ..common import CurrentUser, Db, Id, require_owner, text
from ..models import DELIVERED, PAID, PREPARING, READY, Order, Refund, User

RECENT = timedelta(hours=12)

router = APIRouter()

Owner = Annotated[User, Depends(require_owner)]


class Refusal(BaseModel):
    note: text(200) = ""


class Reason(BaseModel):
    reason: text(200, min_length=1)


class RefundIn(Reason):
    amount_cents: Annotated[int, Field(strict=True, ge=1)]
    # O que o dono via na tela como já estornado.
    refunded_cents: int


def panel_view(order: Order) -> dict:
    common = orders.order_out(order)
    return common | {
        "id": order.id,
        "customer_phone": order.customer_phone,
        "answered_by": order.answered_by.name if order.answered_by else None,
        "refunds": [
            data | {"by": refund.user.name if refund.user else None}
            for data, refund in zip(common["refunds"], order.refunds, strict=True)
        ],
    }


@router.get("/orders")
def list_orders(_: CurrentUser, db: Db):
    """Pedidos em andamento, do mais antigo ao mais novo, e os encerrados há pouco."""
    orders.cancel_overdue(db)
    query = select(Order).options(
        selectinload(Order.lines),
        selectinload(Order.answered_by),
        selectinload(Order.refunds).selectinload(Refund.user),
    )
    active = db.scalars(
        query.where(Order.status.in_([PAID, PREPARING, READY])).order_by(Order.paid_at, Order.id)
    )
    ended_at = func.coalesce(Order.delivered_at, Order.canceled_at)
    # Pedidos que nunca foram pagos não interessam ao restaurante.
    finished = db.scalars(
        query.where(
            ended_at > datetime.now(UTC) - RECENT,
            Order.paid_at.is_not(None),
        )
        .order_by(ended_at.desc(), Order.id.desc())
        .limit(50)
    )
    return {"active": list(map(panel_view, active)), "finished": list(map(panel_view, finished))}


@router.post("/orders/{id}/accept")
def accept(id: Id, user: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PAID,), orders.accept(user)))


@router.post("/orders/{id}/refuse")
def refuse(id: Id, body: Refusal, user: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PAID,), orders.refuse(user, body.note)))


@router.post("/orders/{id}/ready")
def ready(id: Id, _: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PREPARING,), orders.mark_ready))


@router.post("/orders/{id}/deliver")
def deliver(id: Id, _: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (READY,), orders.mark_delivered))


@router.post("/orders/{id}/cancel")
def cancel(id: Id, body: Reason, user: Owner, db: Db):
    apply = orders.cancel_accepted(user, body.reason)
    return panel_view(orders.change(db, Order.id == id, orders.ACCEPTED, apply))


@router.post("/orders/{id}/refund")
def refund(id: Id, body: RefundIn, user: Owner, db: Db):
    apply = orders.refund(user, body.amount_cents, body.refunded_cents, body.reason)
    return panel_view(orders.change(db, Order.id == id, (*orders.ACCEPTED, DELIVERED), apply))
