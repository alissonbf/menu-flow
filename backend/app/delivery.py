"""API do aplicativo do entregador: pedidos atribuídos, saída e localização."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from . import orders
from .common import BodyId, Db, Id, find_user, text
from .models import COURIER, DELIVERED, OUT, PREPARING, READY, LoginSession, Order, Trip, User
from .panel.access import Credentials, start_session
from .security import hash_token
from .streets import Streets

router = APIRouter(prefix="/api/delivery")

Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def current_courier(db: Db, bearer: Bearer) -> User:
    user = find_user(db, bearer and bearer.credentials)
    if user is None or user.role != COURIER:
        raise HTTPException(401, "Entre de novo para continuar.")
    return user


Courier = Annotated[User, Depends(current_courier)]


def simulated_streets(request: Request) -> Streets | None:
    return request.app.state.simulated_location


SimulatedStreets = Annotated[Streets | None, Depends(simulated_streets)]


class Stops(BaseModel):
    """Pedidos na ordem das paradas."""

    order_ids: list[BodyId] = Field(min_length=1, max_length=50)


class Problem(BaseModel):
    reason: text(200, min_length=1)


class Position(BaseModel):
    sent_at: int  # relógio do celular, em ms
    fix_at: int  # quando o GPS entregou a posição
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy: float = Field(ge=0, le=100_000)


def position_out(trip: Trip) -> dict | None:
    if trip.fix_at is None:
        return None
    age = (datetime.now(UTC) - trip.fix_at).total_seconds()
    return {
        "lat": trip.lat,
        "lng": trip.lng,
        "accuracy": trip.accuracy,
        "age_seconds": max(0, round(age)),
    }


def stop_out(order: Order, streets: Streets | None) -> dict:
    # Sem valores: o pedido já está pago.
    return {
        "id": order.id,
        "number": order.id,
        "status": order.status,
        "customer_name": order.customer_name,
        "customer_phone": order.customer_phone,
        "neighborhood": order.neighborhood,
        "street": order.street,
        "street_number": order.street_number,
        "complement": order.complement,
        "waiting_seconds": max(0, round((datetime.now(UTC) - order.paid_at).total_seconds())),
        # Com a localização simulada, o aplicativo abre o mapa do próprio servidor.
        "map_point": streets and streets.find(order.street, order.neighborhood),
        "lines": [
            {"name": line.name, "quantity": line.quantity, "note": line.note}
            for line in order.lines
        ],
    }


def state_out(db: Session, courier: User, streets: Streets | None) -> dict:
    mine = db.scalars(
        select(Order)
        .where(Order.courier_id == courier.id, Order.status.in_(orders.ACCEPTED))
        .options(selectinload(Order.lines))
        .order_by(Order.stop, Order.paid_at, Order.id)
    ).all()
    return {
        "name": courier.name,
        "simulated_location": streets is not None,
        "stops": [stop_out(order, streets) for order in mine if order.status == OUT],
        "ready": [stop_out(order, streets) for order in mine if order.status == READY],
        "preparing": [stop_out(order, streets) for order in mine if order.status == PREPARING],
    }


@router.post("/session")
def sign_in(body: Credentials, request: Request, db: Db):
    user, token = start_session(body, request, db)
    if user.role != COURIER:
        db.rollback()
        raise HTTPException(403, "Este acesso é do painel do restaurante.")
    db.commit()
    return {"token": token}


@router.delete("/session", status_code=204)
def sign_out(_: Courier, bearer: Bearer, db: Db):
    db.execute(
        delete(LoginSession).where(LoginSession.token_hash == hash_token(bearer.credentials))
    )
    db.commit()
    return Response(status_code=204)


@router.get("")
def get_state(courier: Courier, db: Db, streets: SimulatedStreets):
    return state_out(db, courier, streets)


def lock_orders(db: Session, courier: User, *where) -> dict[int, Order]:
    # Sempre na mesma ordem, para duas travas não esperarem uma pela outra.
    rows = db.scalars(
        select(Order).where(Order.courier_id == courier.id, *where).order_by(Order.id).with_for_update()
    )
    return {order.id: order for order in rows}


def set_stops(found: dict[int, Order], ids: list[int]) -> None:
    if len(ids) != len(found) or set(ids) != set(found):
        raise HTTPException(409, "Os pedidos mudaram. Confira a lista e tente de novo.")
    for stop, id in enumerate(ids):
        found[id].stop = stop


@router.post("/trip")
def start_trip(body: Stops, courier: Courier, db: Db, streets: SimulatedStreets):
    found = lock_orders(db, courier, Order.id.in_(body.order_ids), Order.status == READY)
    set_stops(found, body.order_ids)
    if db.scalar(select(Trip.id).where(Trip.courier_id == courier.id, Trip.ended_at.is_(None))):
        raise HTTPException(409, "Termine a saída atual antes de começar outra.")
    now = datetime.now(UTC)
    trip = Trip(courier_id=courier.id, started_at=now)
    db.add(trip)
    db.flush()
    for order in found.values():
        order.status, order.out_at, order.trip_id, order.delivery_problem = OUT, now, trip.id, ""
    db.commit()
    return state_out(db, courier, streets)


@router.put("/trip/stops")
def reorder(body: Stops, courier: Courier, db: Db, streets: SimulatedStreets):
    set_stops(lock_orders(db, courier, Order.status == OUT), body.order_ids)
    db.commit()
    return state_out(db, courier, streets)


def finish_stop(db: Session, courier: User, id: int, apply, streets: Streets | None) -> dict:
    orders.change(db, (Order.id == id) & (Order.courier_id == courier.id), (OUT,), apply)
    return state_out(db, courier, streets)


@router.post("/orders/{id}/deliver")
def deliver(id: Id, courier: Courier, db: Db, streets: SimulatedStreets):
    # Sem sinal, o aplicativo pode repetir um envio que já tinha chegado.
    done = select(Order.id).where(
        Order.id == id, Order.courier_id == courier.id, Order.status == DELIVERED
    )
    if db.scalar(done):
        return state_out(db, courier, streets)
    return finish_stop(db, courier, id, orders.mark_delivered, streets)


@router.post("/orders/{id}/fail")
def fail(id: Id, body: Problem, courier: Courier, db: Db, streets: SimulatedStreets):
    return finish_stop(db, courier, id, orders.fail_delivery(body.reason), streets)


@router.post("/position")
def receive_position(body: Position, courier: Courier, db: Db, streets: SimulatedStreets):
    """Guarda a posição da saída aberta. Sem saída, o aplicativo deve parar de enviar."""
    now = datetime.now(UTC)
    # O relógio do celular pode estar errado: vale a idade da posição, não a hora.
    age = min(max(0, body.sent_at - body.fix_at), 86_400_000)
    fix_at = now - timedelta(milliseconds=age)
    open_trip = (Trip.courier_id == courier.id) & Trip.ended_at.is_(None)
    if streets is None:
        db.execute(
            update(Trip)
            .where(open_trip, Trip.fix_at.is_(None) | (Trip.fix_at <= fix_at))
            .values(lat=body.lat, lng=body.lng, accuracy=body.accuracy, fix_at=fix_at)
        )
        db.commit()
    return {"active": db.scalar(select(Trip.id).where(open_trip)) is not None}
