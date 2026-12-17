import asyncio
import csv
import io
import logging
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session, sessionmaker

from . import customer, delivery, demo
from .db import lock_sqlite, session_factory
from .orders import cancel_overdue
from .panel import access, menu, orders, settings, summary
from .report import summarize
from .security import AttemptLimiter
from .simulation import STEP_SECONDS, Simulation
from .store import LimitReached, LocationTest, Store
from .streets import MAP_DIR, load_streets, unpack_center

BACKEND_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"
COURIER_DIST = BACKEND_DIR.parent / "courier-app" / "dist"
DEADLINE_CHECK_SECONDS = 5

logger = logging.getLogger("uvicorn.error")

EventType = Literal[
    "start",
    "resume",
    "stop",
    "position",
    "visible",
    "hidden",
    "wake_lock_on",
    "wake_lock_off",
    "geo_error",
    "battery",
]


class Event(BaseModel):
    id: str = Field(min_length=8, max_length=64)
    type: EventType
    at: int  # relógio do celular, em ms
    fix_at: int | None = None  # quando o GPS entregou a posição
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    accuracy: float | None = Field(None, ge=0)
    value: float | None = None  # carga da bateria (0 a 1) ou código do erro

    @model_validator(mode="after")
    def check_required_fields(self):
        if self.type == "position" and None in (self.fix_at, self.lat, self.lng, self.accuracy):
            raise ValueError("position exige fix_at, lat, lng e accuracy")
        if self.type == "battery" and self.value is None:
            raise ValueError("battery exige value")
        return self


class EventBatch(BaseModel):
    sent_at: int
    events: list[Event] = Field(max_length=200)


def now_ms() -> int:
    return int(time.time() * 1000)


def run_job(sessions: sessionmaker[Session], job: Callable[[Session], object]) -> None:
    with sessions() as db:
        lock_sqlite(db)
        job(db)


async def repeat(seconds: int, job: Callable[[Session], object], app: FastAPI, failure: str) -> None:
    failing = False
    while True:
        try:
            await asyncio.to_thread(run_job, app.state.sessions, job)
            failing = False
        except Exception:
            # Sem banco, o teste de localização continua; avisa uma vez por queda.
            if not failing:
                logger.exception(failure)
            failing = True
        await asyncio.sleep(seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cancela os pedidos vencidos e move o entregador simulado, mesmo sem nenhuma tela aberta."""
    tasks = [
        asyncio.create_task(
            repeat(DEADLINE_CHECK_SECONDS, cancel_overdue, app, "Falha ao conferir os prazos dos pedidos")
        )
    ]
    if app.state.simulated_location:
        simulation = Simulation(app.state.simulated_location)
        tasks.append(
            asyncio.create_task(
                repeat(STEP_SECONDS, simulation.step, app, "Falha ao simular o entregador")
            )
        )
    yield
    for task in tasks:
        task.cancel()


def create_app(
    data_dir: Path,
    sessions: sessionmaker[Session] | None = None,
    simulated_payment: bool = False,
    simulated_location: bool = False,
    local_map: bool = False,
) -> FastAPI:
    app = FastAPI(title="menu-flow", lifespan=lifespan)
    app.state.simulated_payment = simulated_payment
    # As ruas por onde o entregador simulado anda, ou nada com o GPS de verdade.
    app.state.simulated_location = load_streets() if simulated_location else None
    if simulated_location and app.state.simulated_location is None:
        logger.warning("Sem o mapa, a localização não é simulada. Rode: python -m app.download_map")
    app.state.sessions = sessions or session_factory()
    app.state.attempts = AttemptLimiter()
    for module in (access, settings, menu, orders, summary):
        app.include_router(module.router, prefix="/api/panel")
    app.include_router(menu.public_router)
    app.include_router(customer.router)
    app.include_router(delivery.router)

    @app.get("/api/features")
    def features():
        return {"local_map": local_map}

    store = Store(data_dir)

    def viewer_test(token: str) -> LocationTest:
        test = store.for_viewer(token)
        if test is None:
            raise HTTPException(404, "Teste não encontrado")
        return test

    @app.post("/api/tests", status_code=201)
    def create_test():
        try:
            test = store.create()
        except LimitReached:
            raise HTTPException(429, "Limite de testes atingido")
        return {"courier_token": test.courier_token, "viewer_token": test.viewer_token}

    @app.get("/api/courier/{token}")
    def courier_info(token: str):
        test = store.for_courier(token)
        if test is None:
            raise HTTPException(404, "Teste não encontrado")
        return {"viewer_token": test.viewer_token}

    @app.post("/api/courier/{token}/events", status_code=204)
    def receive_events(token: str, batch: EventBatch):
        test = store.for_courier(token)
        if test is None:
            raise HTTPException(404, "Teste não encontrado")
        received_at = now_ms()
        # O relógio do celular pode estar errado: alinha tudo ao do servidor.
        offset = received_at - batch.sent_at
        events = []
        for event in batch.events:
            data = event.model_dump(exclude_none=True)
            data["at"] += offset
            if "fix_at" in data:
                data["fix_at"] += offset
            data["received_at"] = received_at
            events.append(data)
        try:
            store.append(test, events)
        except LimitReached:
            raise HTTPException(429, "Limite de eventos atingido")
        return Response(status_code=204)

    @app.get("/api/viewer/{token}")
    def view(token: str):
        events = store.snapshot(viewer_test(token))
        last = next((e for e in reversed(events) if e["type"] == "position"), None)
        position = None
        if last:
            position = {
                "lat": last["lat"],
                "lng": last["lng"],
                "accuracy": last["accuracy"],
                "age_seconds": max(0, round((now_ms() - last["fix_at"]) / 1000)),
            }
        return {"position": position, "summary": summarize(events)}

    @app.get("/api/viewer/{token}/events.csv")
    def export(token: str):
        events = store.snapshot(viewer_test(token))
        output = io.StringIO()
        fields = ["at", "received_at", "type", "fix_at", "lat", "lng", "accuracy", "value"]
        writer = csv.DictWriter(output, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(events)
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="teste-localizacao.csv"'},
        )

    if local_map:
        app.mount("/map", StaticFiles(directory=MAP_DIR, check_dir=False))
    if COURIER_DIST.is_dir():
        app.mount("/entregador", StaticFiles(directory=COURIER_DIST, html=True))
    if FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))
    return app


def flag(name: str) -> bool:
    return os.environ.get(name) == "1"


def app_from_environment() -> FastAPI:
    """MENU_FLOW_OFFLINE escolhe a versão: com ela, nada depende da internet nem do PostgreSQL."""
    offline = flag("MENU_FLOW_OFFLINE")
    if offline:
        unpack_center()
    return create_app(
        Path(os.environ.get("MENU_FLOW_DATA_DIR", BACKEND_DIR / "data")),
        demo.prepare(demo.DATABASE) if offline else None,
        # Só para desenvolvimento: qualquer pessoa marca o próprio pedido como pago.
        simulated_payment=offline or flag("MENU_FLOW_SIMULATED_PAYMENT"),
        simulated_location=offline or flag("MENU_FLOW_SIMULATED_LOCATION"),
        local_map=offline,
    )


app = app_from_environment()
