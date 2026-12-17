"""Pedidos no painel, para dono e atendente."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .. import orders
from ..common import CurrentUser, Db, Id, text
from ..models import PAID, PREPARING, READY, Order

RECENT = timedelta(hours=12)

router = APIRouter()


class Refusal(BaseModel):
    note: text(200) = ""


def panel_view(order: Order) -> dict:
    return orders.order_out(order) | {
        "id": order.id,
        "customer_phone": order.customer_phone,
        "answered_by": order.answered_by.name if order.answered_by else None,
    }


@router.get("/orders")
def list_orders(_: CurrentUser, db: Db):
    """Pedidos em andamento, do mais antigo ao mais novo, e os encerrados há pouco."""
    orders.cancel_overdue(db)
    query = select(Order).options(selectinload(Order.lines), selectinload(Order.answered_by))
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
    return panel_view(orders.change(db, Order.id == id, PAID, orders.accept(user)))


@router.post("/orders/{id}/refuse")
def refuse(id: Id, body: Refusal, user: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, PAID, orders.refuse(user, body.note)))


@router.post("/orders/{id}/ready")
def ready(id: Id, _: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, PREPARING, orders.mark_ready))


@router.post("/orders/{id}/deliver")
def deliver(id: Id, _: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, READY, orders.mark_delivered))
