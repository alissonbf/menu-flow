"""Configurações do restaurante: dados, taxa, horário, pausa e bairros."""

import unicodedata
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError

from ..common import Cents, CurrentUser, Db, Id, Name, OwnerOnly, get_or_404
from ..hours import has_overlap
from ..models import Neighborhood, OpeningHours, Restaurant
from ..restaurant import PaymentAvailable, Phone, restaurant_out

router = APIRouter()


class RestaurantChange(BaseModel):
    name: Name
    phone: Phone
    timezone: Literal[
        "America/Sao_Paulo",
        "America/Manaus",
        "America/Cuiaba",
        "America/Rio_Branco",
        "America/Noronha",
    ]
    delivery_fee_cents: Cents | None
    minimum_order_cents: Cents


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


@router.get("/settings")
def get_settings(_: CurrentUser, db: Db, has_payment: PaymentAvailable):
    return restaurant_out(db, has_payment)


@router.put("/settings", dependencies=[OwnerOnly])
def change_restaurant(body: RestaurantChange, db: Db, has_payment: PaymentAvailable):
    restaurant = db.get_one(Restaurant, 1)
    for field, value in body.model_dump().items():
        setattr(restaurant, field, value)
    db.commit()
    return restaurant_out(db, has_payment)


@router.put("/settings/paused")
def change_pause(body: Pause, _: CurrentUser, db: Db, has_payment: PaymentAvailable):
    db.get_one(Restaurant, 1).paused = body.paused
    db.commit()
    return restaurant_out(db, has_payment)


@router.put("/settings/hours", dependencies=[OwnerOnly])
def change_hours(
    body: Annotated[list[HoursIn], Field(max_length=28)], db: Db, has_payment: PaymentAvailable
):
    if has_overlap(body):
        raise HTTPException(422, "Há horários que se sobrepõem. Confira os períodos.")
    # Trava a linha do restaurante: duas gravações juntas somariam os horários.
    db.get_one(Restaurant, 1, with_for_update=True)
    db.execute(delete(OpeningHours))
    db.add_all(OpeningHours(**period.model_dump()) for period in body)
    db.commit()
    return restaurant_out(db, has_payment)


@router.post("/settings/neighborhoods", status_code=201, dependencies=[OwnerOnly])
def add_neighborhood(body: NewNeighborhood, db: Db, has_payment: PaymentAvailable):
    db.add(Neighborhood(name=body.name, name_key=name_key(body.name)))
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Esse bairro já está na lista.")
    return restaurant_out(db, has_payment)


@router.delete("/settings/neighborhoods/{id}", status_code=204, dependencies=[OwnerOnly])
def remove_neighborhood(id: Id, db: Db):
    db.delete(get_or_404(db, Neighborhood, id))
    db.commit()
    return Response(status_code=204)
