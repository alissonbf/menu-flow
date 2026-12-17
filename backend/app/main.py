import csv
import io
import os
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session, sessionmaker

from .db import session_factory
from .panel import access, menu, settings
from .report import summarize
from .security import AttemptLimiter
from .store import LimitReached, LocationTest, Store

BACKEND_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"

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


def create_app(data_dir: Path, sessions: sessionmaker[Session] | None = None) -> FastAPI:
    app = FastAPI(title="menu-flow")
    app.state.sessions = sessions or session_factory()
    app.state.attempts = AttemptLimiter()
    for module in (access, settings, menu):
        app.include_router(module.router, prefix="/api/panel")
    app.include_router(menu.public_router)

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

    if FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True))
    return app


app = create_app(Path(os.environ.get("MENU_FLOW_DATA_DIR", BACKEND_DIR / "data")))
