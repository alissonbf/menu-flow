"""Configurações do restaurante: dados, taxa, horário, pausa e bairros."""

import re
import unicodedata
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..hours import has_overlap, is_open
from ..models import Item, Neighborhood, OpeningHours, Restaurant
from .common import Cents, CurrentUser, Db, Id, Name, OwnerOnly, get_or_404, text

router = APIRouter()


class RestaurantChange(BaseModel):
    name: Name
    phone: text(20)
    timezone: Literal[
        "America/Sao_Paulo",
        "America/Manaus",
        "America/Cuiaba",
        "America/Rio_Branco",
        "America/Noronha",
    ]
    delivery_fee_cents: Cents | None
    minimum_order_cents: Cents

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        if not re.fullmatch(r"[0-9 ()+-]*", value) or not 10 <= len(re.sub(r"\D", "", value)) <= 13:
            raise ValueError("Informe o telefone com DDD.")
        return value


class HoursIn(BaseModel):
    weekday: Annotated[int, Field(ge=0, le=6)]
    opens: Annotated[int, Field(ge=0, le=1439)]
    closes: Annotated[int, Field(ge=0, le=1439)]


class Pause(BaseModel):
    paused: bool


class NewNeighborhood(BaseModel):
    name: Name


def name_key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def settings_out(db: Session) -> dict:
    restaurant = db.get_one(Restaurant, 1)
    hours = db.scalars(select(OpeningHours).order_by(OpeningHours.weekday, OpeningHours.opens)).all()
    neighborhoods = db.scalars(select(Neighborhood).order_by(Neighborhood.name_key)).all()
    has_item = db.scalar(select(Item.id).where(Item.visible).limit(1)) is not None

    checks = {
        "restaurant": bool(restaurant.name and restaurant.phone),
        "delivery_fee": restaurant.delivery_fee_cents is not None,
        "hours": bool(hours),
        "neighborhoods": bool(neighborhoods),
        "menu": has_item,
    }
    missing = [name for name, done in checks.items() if not done]
    if missing:
        status = "incomplete"
    elif restaurant.paused:
        status = "paused"
    elif is_open(hours, datetime.now(UTC).astimezone(ZoneInfo(restaurant.timezone))):
        status = "open"
    else:
        status = "closed"

    return {
        "name": restaurant.name,
        "phone": restaurant.phone,
        "timezone": restaurant.timezone,
        "delivery_fee_cents": restaurant.delivery_fee_cents,
        "minimum_order_cents": restaurant.minimum_order_cents,
        "paused": restaurant.paused,
        "status": status,
        "missing": missing,
        "hours": [{"weekday": h.weekday, "opens": h.opens, "closes": h.closes} for h in hours],
        "neighborhoods": [{"id": n.id, "name": n.name} for n in neighborhoods],
    }


@router.get("/settings")
def get_settings(_: CurrentUser, db: Db):
    return settings_out(db)


@router.put("/settings", dependencies=[OwnerOnly])
def change_restaurant(body: RestaurantChange, db: Db):
    restaurant = db.get_one(Restaurant, 1)
    for field, value in body.model_dump().items():
        setattr(restaurant, field, value)
    db.commit()
    return settings_out(db)


@router.put("/settings/paused")
def change_pause(body: Pause, _: CurrentUser, db: Db):
    db.get_one(Restaurant, 1).paused = body.paused
    db.commit()
    return settings_out(db)


@router.put("/settings/hours", dependencies=[OwnerOnly])
def change_hours(body: Annotated[list[HoursIn], Field(max_length=28)], db: Db):
    if has_overlap(body):
        raise HTTPException(422, "Há horários que se sobrepõem. Confira os períodos.")
    # Trava a linha do restaurante: duas gravações juntas somariam os horários.
    db.get_one(Restaurant, 1, with_for_update=True)
    db.execute(delete(OpeningHours))
    db.add_all(OpeningHours(**period.model_dump()) for period in body)
    db.commit()
    return settings_out(db)


@router.post("/settings/neighborhoods", status_code=201, dependencies=[OwnerOnly])
def add_neighborhood(body: NewNeighborhood, db: Db):
    db.add(Neighborhood(name=body.name, name_key=name_key(body.name)))
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Esse bairro já está na lista.")
    return settings_out(db)


@router.delete("/settings/neighborhoods/{id}", status_code=204, dependencies=[OwnerOnly])
def remove_neighborhood(id: Id, db: Db):
    db.delete(get_or_404(db, Neighborhood, id))
    db.commit()
    return Response(status_code=204)
