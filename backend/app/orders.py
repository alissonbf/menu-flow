"""Regras do pedido. Toda mudança de situação passa por aqui."""

from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .models import (
    AWAITING_PAYMENT,
    CANCELED,
    DELIVERED,
    PAID,
    PREPARING,
    READY,
    Order,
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


def cancel(order: Order, reason: str, now: datetime) -> None:
    if order.status == PAID:
        # Pagamento simulado: aqui entrará o estorno do Pix.
        order.refunded_cents = order.total_cents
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


def change(db: Session, where, expected: str, apply) -> Order:
    """Trava o pedido, confere a situação e aplica a mudança.

    Se o cliente cancelar no instante em que o restaurante aceita, vale quem
    travar primeiro; o outro recebe o erro.
    """
    order = db.scalar(select(Order).where(where).with_for_update())
    if order is None:
        raise HTTPException(404, "Pedido não encontrado.")
    now = datetime.now(UTC)
    settle(order, now)
    if order.status != expected:
        db.commit()
        raise HTTPException(409, "O pedido mudou de situação. Confira como ele está agora.")
    apply(order, now)
    db.commit()
    return order


def pay(order: Order, now: datetime) -> None:
    order.status, order.paid_at = PAID, now


def accept(user: User):
    def apply(order: Order, now: datetime) -> None:
        order.status, order.accepted_at, order.answered_by_id = PREPARING, now, user.id

    return apply


def refuse(user: User, note: str):
    def apply(order: Order, now: datetime) -> None:
        cancel(order, REFUSED, now)
        order.refusal_note, order.answered_by_id = note, user.id

    return apply


def mark_ready(order: Order, now: datetime) -> None:
    order.status, order.ready_at = READY, now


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
        "created_at": order.created_at,
        "paid_at": order.paid_at,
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
