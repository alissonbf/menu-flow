"""Pedidos no painel, para dono e atendente."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .. import orders
from ..common import BodyId, CurrentUser, Db, Id, require_owner, text
from ..models import COURIER, DELIVERED, OUT, PAID, PREPARING, READY, Order, Refund, User

RECENT = timedelta(hours=12)

router = APIRouter()

Owner = Annotated[User, Depends(require_owner)]


class Refusal(BaseModel):
    note: text(200) = ""


class Assignment(BaseModel):
    courier_id: BodyId | None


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
        "courier": {"id": order.courier.id, "name": order.courier.name} if order.courier else None,
        "out_at": order.out_at,
        "delivery_problem": order.delivery_problem,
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
        selectinload(Order.courier),
        selectinload(Order.refunds).selectinload(Refund.user),
    )
    active = db.scalars(
        query.where(Order.status.in_([PAID, *orders.ACCEPTED])).order_by(Order.paid_at, Order.id)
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
    couriers = db.execute(
        select(User.id, User.name, func.count(Order.id).label("out"))
        .outerjoin(Order, (Order.courier_id == User.id) & (Order.status == OUT))
        .where(User.role == COURIER, User.active)
        .group_by(User.id)
        .order_by(User.name, User.id)
    )
    return {
        "active": list(map(panel_view, active)),
        "finished": list(map(panel_view, finished)),
        "couriers": [{"id": c.id, "name": c.name, "out": c.out} for c in couriers],
    }


@router.post("/orders/{id}/accept")
def accept(id: Id, user: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PAID,), orders.accept(user)))


@router.post("/orders/{id}/refuse")
def refuse(id: Id, body: Refusal, user: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PAID,), orders.refuse(user, body.note)))


@router.post("/orders/{id}/ready")
def ready(id: Id, _: CurrentUser, db: Db):
    return panel_view(orders.change(db, Order.id == id, (PREPARING,), orders.mark_ready))


@router.post("/orders/{id}/assign")
def assign(id: Id, body: Assignment, _: CurrentUser, db: Db):
    courier = None
    if body.courier_id:
        # A trava impede que o dono desative o entregador neste instante.
        courier = db.get(User, body.courier_id, with_for_update={"read": True})
        if courier is None or courier.role != COURIER or not courier.active:
            raise HTTPException(409, "Esse entregador não está mais na equipe.")
    return panel_view(orders.change(db, Order.id == id, orders.ACCEPTED, orders.assign(courier)))


@router.post("/orders/{id}/deliver")
def deliver(id: Id, _: CurrentUser, db: Db):
    """Para quando o entregador não consegue marcar no aplicativo."""
    return panel_view(orders.change(db, Order.id == id, (READY, OUT), orders.mark_delivered))


@router.post("/orders/{id}/cancel")
def cancel(id: Id, body: Reason, user: Owner, db: Db):
    apply = orders.cancel_accepted(user, body.reason)
    return panel_view(orders.change(db, Order.id == id, orders.ACCEPTED, apply))


@router.post("/orders/{id}/refund")
def refund(id: Id, body: RefundIn, user: Owner, db: Db):
    apply = orders.refund(user, body.amount_cents, body.refunded_cents, body.reason)
    return panel_view(orders.change(db, Order.id == id, (*orders.ACCEPTED, DELIVERED), apply))
