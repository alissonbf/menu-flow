"""Regras do pedido. Toda mudança de situação passa por aqui.

O Pix é sempre simulado: nenhum valor é cobrado nem devolvido de verdade.
"""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .models import (
    AWAITING_PAYMENT,
    CANCELED,
    DELIVERED,
    OUT,
    PAID,
    PREPARING,
    READY,
    Order,
    Refund,
    Trip,
    User,
)

ANSWER_LIMIT = timedelta(minutes=10)
PAYMENT_LIMIT = timedelta(minutes=15)
# Depois disso, o link do cliente deixa de funcionar.
LINK_LIFETIME = timedelta(hours=24)

BY_CUSTOMER = "customer"
REFUSED = "refused"
NO_ANSWER = "no_answer"
NOT_PAID = "not_paid"
BY_RESTAURANT = "restaurant"

ACCEPTED = (PREPARING, READY, OUT)


def add_refund(
    order: Order, cents: int, now: datetime, user: User | None = None, reason: str = ""
) -> None:
    order.refunded_cents += cents
    order.refunds.append(Refund(amount_cents=cents, reason=reason, created_at=now, user=user))


def cancel(
    order: Order, reason: str, now: datetime, user: User | None = None, note: str = ""
) -> None:
    """Cancela e devolve o que ainda não foi estornado."""
    left = order.total_cents - order.refunded_cents
    if order.paid_at and left:
        add_refund(order, left, now, user, note)
    order.status, order.cancel_reason, order.canceled_at = CANCELED, reason, now


def settle(order: Order, now: datetime) -> None:
    """Aplica os prazos vencidos. Exige a linha travada."""
    if order.status == PAID and order.paid_at + ANSWER_LIMIT <= now:
        cancel(order, NO_ANSWER, now)
    elif order.status == AWAITING_PAYMENT and order.created_at + PAYMENT_LIMIT <= now:
        cancel(order, NOT_PAID, now)


def cancel_overdue(db: Session) -> int:
    now = datetime.now(UTC)
    overdue = db.scalars(
        select(Order)
        .where(
            or_(
                and_(Order.status == PAID, Order.paid_at <= now - ANSWER_LIMIT),
                and_(Order.status == AWAITING_PAYMENT, Order.created_at <= now - PAYMENT_LIMIT),
            )
        )
        .with_for_update(skip_locked=True)
    ).all()
    for order in overdue:
        settle(order, now)
    db.commit()
    return len(overdue)


def change(db: Session, where, expected: tuple[str, ...], apply) -> Order:
    """Trava o pedido, confere a situação e aplica a mudança.

    Se o cliente cancelar no instante em que o restaurante aceita, vale quem
    travar primeiro; o outro recebe o erro.
    """
    order = db.scalar(select(Order).where(where).with_for_update())
    if order is None:
        raise HTTPException(404, "Pedido não encontrado.")
    now = datetime.now(UTC)
    settle(order, now)
    if order.status not in expected:
        db.commit()
        raise HTTPException(409, "O pedido mudou de situação. Confira como ele está agora.")
    trip_id = order.trip_id if order.status == OUT else None
    apply(order, now)
    if trip_id and order.status != OUT:
        end_trip_if_done(db, trip_id, now)
    db.commit()
    return order


def end_trip_if_done(db: Session, trip_id: int, now: datetime) -> None:
    # A trava faz a segunda de duas paradas simultâneas enxergar o fim da primeira.
    trip = db.get_one(Trip, trip_id, with_for_update=True)
    db.flush()
    left = select(Order.id).where(Order.trip_id == trip_id, Order.status == OUT).limit(1)
    if db.scalar(left) is None:
        trip.ended_at = now
        trip.lat = trip.lng = trip.accuracy = trip.fix_at = None


def pay(order: Order, now: datetime) -> None:
    order.status, order.paid_at = PAID, now


def accept(user: User):
    def apply(order: Order, now: datetime) -> None:
        order.status, order.accepted_at, order.answered_by_id = PREPARING, now, user.id

    return apply


def refuse(user: User, note: str):
    def apply(order: Order, now: datetime) -> None:
        cancel(order, REFUSED, now, user, note)
        order.refusal_note, order.answered_by_id = note, user.id

    return apply


def cancel_accepted(user: User, note: str):
    def apply(order: Order, now: datetime) -> None:
        cancel(order, BY_RESTAURANT, now, user, note)
        order.refusal_note = note

    return apply


def refund(user: User, cents: int, already_refunded: int, reason: str):
    def apply(order: Order, now: datetime) -> None:
        # Um segundo clique ou outro dono não pode repetir a devolução.
        if order.refunded_cents != already_refunded:
            raise HTTPException(409, "Este pedido acabou de receber um estorno. Confira o valor.")
        if cents > order.total_cents - order.refunded_cents:
            raise HTTPException(409, "O estorno passa do valor que o cliente pagou.")
        add_refund(order, cents, now, user, reason)

    return apply


def mark_ready(order: Order, now: datetime) -> None:
    order.status, order.ready_at = READY, now


def assign(courier: User | None):
    """Define ou troca o entregador. Um pedido que já saiu volta para os prontos."""

    def apply(order: Order, now: datetime) -> None:
        if order.status == OUT:
            take_back(order)
        order.courier_id = courier.id if courier else None

    return apply


def take_back(order: Order) -> None:
    order.status = READY
    order.out_at = order.trip_id = order.stop = order.courier_id = None


def fail_delivery(reason: str):
    """O pedido volta ao restaurante, que decide entregar de novo ou cancelar."""

    def apply(order: Order, now: datetime) -> None:
        take_back(order)
        order.delivery_problem = reason

    return apply


def mark_delivered(order: Order, now: datetime) -> None:
    order.status, order.delivered_at = DELIVERED, now


def seconds_left(order: Order) -> int | None:
    """Tempo até o cancelamento automático."""
    if order.status == PAID:
        deadline = order.paid_at + ANSWER_LIMIT
    elif order.status == AWAITING_PAYMENT:
        deadline = order.created_at + PAYMENT_LIMIT
    else:
        return None
    return max(0, round((deadline - datetime.now(UTC)).total_seconds()))


def pix_id(order: Order) -> str | None:
    """Identificador fictício, no formato dos comprovantes de Pix."""
    if order.paid_at is None:
        return None
    return f"E99999999{order.paid_at.astimezone(UTC):%Y%m%d%H%M}{order.id:011d}"


def order_out(order: Order) -> dict:
    """Parte do pedido comum ao cliente e ao painel."""
    return {
        "number": order.id,
        "status": order.status,
        "seconds_left": seconds_left(order),
        "cancel_reason": order.cancel_reason,
        "refusal_note": order.refusal_note,
        "customer_name": order.customer_name,
        "neighborhood": order.neighborhood,
        "street": order.street,
        "street_number": order.street_number,
        "complement": order.complement,
        "subtotal_cents": order.subtotal_cents,
        "delivery_fee_cents": order.delivery_fee_cents,
        "total_cents": order.total_cents,
        "refunded_cents": order.refunded_cents,
        "refunds": [
            {
                "amount_cents": refund.amount_cents,
                "reason": refund.reason,
                "created_at": refund.created_at,
            }
            for refund in order.refunds
        ],
        "created_at": order.created_at,
        "paid_at": order.paid_at,
        "pix_id": pix_id(order),
        "lines": [
            {
                "name": line.name,
                "quantity": line.quantity,
                "unit_price_cents": line.unit_price_cents,
                "options": line.options,
                "note": line.note,
            }
            for line in order.lines
        ],
    }
