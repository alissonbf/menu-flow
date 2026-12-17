"""Resumo do dia, só para o dono.

Conta o dinheiro na data em que ele se move, como no extrato do banco: o
pedido entra no dia em que foi pago, e o estorno, no dia em que foi feito.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..common import Db, OwnerOnly
from ..models import CANCELED, Order, Refund, Restaurant
from .orders import panel_view

router = APIRouter()

Day = Annotated[date | None, Query(ge=date(2020, 1, 1), le=date(2100, 1, 1))]


@router.get("/summary", dependencies=[OwnerOnly])
def get_summary(db: Db, day: Day = None):
    zone = ZoneInfo(db.get_one(Restaurant, 1).timezone)
    today = datetime.now(UTC).astimezone(zone).date()
    day = day or today
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)

    orders = db.scalars(
        select(Order)
        .where(Order.paid_at >= start, Order.paid_at < end)
        .options(
            selectinload(Order.lines),
            selectinload(Order.answered_by),
            selectinload(Order.courier),
            selectinload(Order.refunds).selectinload(Refund.user),
        )
        .order_by(Order.paid_at, Order.id)
    ).all()
    refunds = db.execute(
        select(Refund, Order.paid_at)
        .join(Order, Order.id == Refund.order_id)
        .where(Refund.created_at >= start, Refund.created_at < end)
        .options(selectinload(Refund.user))
        .order_by(Refund.id)
    ).all()

    received = sum(order.total_cents for order in orders)
    refunded = sum(refund.amount_cents for refund, _ in refunds)
    return {
        "day": day,
        "today": today,
        "order_count": len(orders),
        "canceled_count": sum(order.status == CANCELED for order in orders),
        "items_cents": sum(order.subtotal_cents for order in orders),
        "delivery_fees_cents": sum(order.delivery_fee_cents for order in orders),
        "received_cents": received,
        "refunded_cents": refunded,
        "net_cents": received - refunded,
        "orders": [panel_view(order) for order in orders],
        # Sem esta lista, o estorno de um pedido de outro dia não teria explicação.
        "refunds_of_other_days": [
            {
                "order_number": refund.order_id,
                "paid_at": paid_at,
                "amount_cents": refund.amount_cents,
                "reason": refund.reason,
                "by": refund.user.name if refund.user else None,
            }
            for refund, paid_at in refunds
            if not start <= paid_at < end
        ],
    }
