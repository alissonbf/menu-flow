"""Entregador simulado: anda pelas ruas até cada parada, sem GPS nem internet."""

import time
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import OUT, Order, Trip
from .streets import Point, Streets, meters

STEP_SECONDS = 2
SPEED = 12  # metros por segundo; mais rápido que na rua, para não cansar quem testa
START = ("Rua Treze de Maio", "Bela Vista")  # de onde sai o entregador


def advance(path: list[Point], distance: float) -> list[Point]:
    """Anda no caminho; o primeiro ponto do resultado é a nova posição."""
    while len(path) > 1:
        here, following = path[0], path[1]
        length = meters(here, following)
        if distance < length:
            share = distance / length
            moved = tuple(a + (b - a) * share for a, b in zip(here, following))
            return [moved, *path[1:]]
        distance -= length
        path = path[1:]
    return path


class Simulation:
    def __init__(self, streets: Streets):
        self.streets = streets
        self.start = streets.find(*START) or streets.points[0]
        # Saída -> pedido da parada atual e caminho que falta até ela.
        self.trips: dict[int, tuple[int, list[Point]]] = {}
        self.last_step = time.monotonic()

    def step(self, db: Session) -> None:
        elapsed, self.last_step = time.monotonic() - self.last_step, time.monotonic()
        moved = {}
        for trip in db.scalars(select(Trip).where(Trip.ended_at.is_(None))):
            stop = db.scalar(
                select(Order)
                .where(Order.trip_id == trip.id, Order.status == OUT)
                .order_by(Order.stop)
                .limit(1)
            )
            if stop is None:
                continue
            target, path = self.trips.get(trip.id, (None, []))
            if target == stop.id:
                path = advance(path, SPEED * elapsed)
            else:
                here = self.start if trip.lat is None else (trip.lat, trip.lng)
                end = self.streets.find(stop.street, stop.neighborhood)
                path = [here, *self.streets.route(here, end)] if end else [here]
            moved[trip.id] = (stop.id, path)
            trip.lat, trip.lng = path[0]
            trip.accuracy, trip.fix_at = 8, datetime.now(UTC)
        self.trips = moved
        db.commit()
