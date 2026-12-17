"""Situação do restaurante, vista pelo painel e pelo cliente."""

import re
from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Request
from pydantic import AfterValidator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .common import text
from .hours import is_open, next_opening
from .models import Item, Neighborhood, OpeningHours, Restaurant


def _check_phone(value: str) -> str:
    if not re.fullmatch(r"[0-9 ()+-]*", value) or not 10 <= len(re.sub(r"\D", "", value)) <= 13:
        raise ValueError("Informe o telefone com DDD.")
    return value


Phone = Annotated[text(20), AfterValidator(_check_phone)]


def payment_available(request: Request) -> bool:
    return request.app.state.simulated_payment


PaymentAvailable = Annotated[bool, Depends(payment_available)]


def restaurant_out(db: Session, has_payment: bool) -> dict:
    restaurant = db.get_one(Restaurant, 1)
    hours = db.scalars(select(OpeningHours).order_by(OpeningHours.weekday, OpeningHours.opens)).all()
    neighborhoods = db.scalars(select(Neighborhood).order_by(Neighborhood.name_key)).all()
    has_item = db.scalar(select(Item.id).where(Item.visible).limit(1)) is not None
    local_now = datetime.now(UTC).astimezone(ZoneInfo(restaurant.timezone))

    checks = {
        "restaurant": bool(restaurant.name and restaurant.phone),
        "delivery_fee": restaurant.delivery_fee_cents is not None,
        "hours": bool(hours),
        "neighborhoods": bool(neighborhoods),
        "menu": has_item,
        "payment": has_payment,
    }
    missing = [name for name, done in checks.items() if not done]
    opening = None
    if missing:
        status = "incomplete"
    elif restaurant.paused:
        status = "paused"
    elif is_open(hours, local_now):
        status = "open"
    else:
        status = "closed"
        weekday, opens = next_opening(hours, local_now)
        opening = {"weekday": weekday, "opens": opens, "today": weekday == local_now.weekday()}

    return {
        "name": restaurant.name,
        "phone": restaurant.phone,
        "timezone": restaurant.timezone,
        "delivery_fee_cents": restaurant.delivery_fee_cents,
        "minimum_order_cents": restaurant.minimum_order_cents,
        "paused": restaurant.paused,
        "status": status,
        "next_opening": opening,
        "missing": missing,
        "hours": [{"weekday": h.weekday, "opens": h.opens, "closes": h.closes} for h in hours],
        "neighborhoods": [{"id": n.id, "name": n.name} for n in neighborhoods],
    }
