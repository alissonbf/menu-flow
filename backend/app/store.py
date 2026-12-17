"""Armazenamento do protótipo: um arquivo JSONL por teste.

Sobrevive a reinícios do servidor sem exigir banco de dados. Será trocado por
PostgreSQL quando o protótipo virar produto.
"""

import json
import secrets
import threading
from dataclasses import dataclass, field
from pathlib import Path

MAX_TESTS = 200
MAX_EVENTS_PER_TEST = 50_000


class LimitReached(Exception):
    pass


@dataclass
class LocationTest:
    courier_token: str
    viewer_token: str
    path: Path
    events: list[dict] = field(default_factory=list)
    seen_ids: set[str] = field(default_factory=set)


class Store:
    def __init__(self, data_dir: Path):
        self._dir = data_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._by_courier: dict[str, LocationTest] = {}
        self._by_viewer: dict[str, LocationTest] = {}
        for path in sorted(self._dir.glob("*.jsonl")):
            self._load(path)

    def _load(self, path: Path) -> None:
        test = None
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue  # linha cortada por uma queda do servidor
            if test is None:
                test = LocationTest(record["courier_token"], record["viewer_token"], path)
            else:
                test.events.append(record)
                test.seen_ids.add(record["id"])
        if test:
            self._register(test)

    def _register(self, test: LocationTest) -> None:
        self._by_courier[test.courier_token] = test
        self._by_viewer[test.viewer_token] = test

    def create(self) -> LocationTest:
        with self._lock:
            if len(self._by_courier) >= MAX_TESTS:
                raise LimitReached
            path = self._dir / f"{secrets.token_hex(8)}.jsonl"
            test = LocationTest(secrets.token_urlsafe(24), secrets.token_urlsafe(24), path)
            header = {"courier_token": test.courier_token, "viewer_token": test.viewer_token}
            path.write_text(json.dumps(header) + "\n", encoding="utf-8")
            self._register(test)
            return test

    def for_courier(self, token: str) -> LocationTest | None:
        return self._by_courier.get(token)

    def for_viewer(self, token: str) -> LocationTest | None:
        return self._by_viewer.get(token)

    def append(self, test: LocationTest, events: list[dict]) -> None:
        """Grava os eventos, ignorando os já recebidos (reenvio após falha de rede)."""
        with self._lock:
            new = []
            for event in events:
                if event["id"] not in test.seen_ids:
                    test.seen_ids.add(event["id"])
                    new.append(event)
            if len(test.events) + len(new) > MAX_EVENTS_PER_TEST:
                test.seen_ids.difference_update(e["id"] for e in new)
                raise LimitReached
            if new:
                with test.path.open("a", encoding="utf-8") as file:
                    file.writelines(json.dumps(event) + "\n" for event in new)
                test.events.extend(new)

    def snapshot(self, test: LocationTest) -> list[dict]:
        with self._lock:
            return sorted(test.events, key=lambda event: event["at"])
