"""Ruas de São Paulo guardadas no computador: endereço e caminho sem internet."""

import gzip
import heapq
import json
import math
import shutil
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

MAP_DIR = Path(__file__).resolve().parent.parent / "data" / "map"
MAP_FILE = MAP_DIR / "sao-paulo.pmtiles"
STREETS_FILE = MAP_DIR / "streets.json.gz"
# Só a região central, para a versão offline funcionar logo depois do clone.
CENTER_MAP = Path(__file__).parent / "map_center.zip"

Point = tuple[float, float]  # latitude e longitude

SHORT = {"r": "rua", "av": "avenida", "al": "alameda", "pca": "praca", "dr": "doutor"}


def simplify(name: str) -> str:
    """Sem acentos, maiúsculas, pontos nem abreviações comuns."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = "".join(char if char.isalnum() else " " for char in plain).split()
    return " ".join(SHORT.get(word, word) for word in words)


def meters(a: Point, b: Point) -> float:
    """Distância em linha reta; a aproximação serve dentro de uma cidade."""
    x = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    return math.hypot(x, b[0] - a[0]) * 111_320


class Streets:
    def __init__(self, data: dict):
        self.points: list[Point] = [tuple(point) for point in data["points"]]
        self.places = {simplify(name): tuple(point) for name, point in data["places"].items()}
        self.near = defaultdict(list)
        self.by_name = defaultdict(set)
        names = [simplify(name) for name in data["names"]]
        for a, b, name in data["links"]:
            length = meters(self.points[a], self.points[b])
            self.near[a].append((b, length))
            self.near[b].append((a, length))
            if names[name]:
                self.by_name[names[name]].update((a, b))

    def closest(self, target: Point, among=None) -> int:
        ids = among if among is not None else range(len(self.points))
        return min(ids, key=lambda id: meters(self.points[id], target))

    def find(self, street: str, neighborhood: str) -> Point | None:
        """Um ponto da rua no bairro. O mapa não tem a numeração completa, então o número não conta."""
        center = self.places.get(simplify(neighborhood))
        ids = self.by_name.get(simplify(street))
        if ids:
            ids = sorted(ids)
            return self.points[self.closest(center, ids) if center else ids[len(ids) // 2]]
        return center

    def route(self, start: Point, end: Point) -> list[Point]:
        """Caminho mais curto pelas ruas. Ignora a mão de direção: serve só à simulação."""
        first, last = self.closest(start), self.closest(end)
        best, previous, queue = {first: 0.0}, {}, [(0.0, first)]
        while queue:
            distance, id = heapq.heappop(queue)
            if id == last:
                break
            if distance > best[id]:
                continue
            for other, length in self.near[id]:
                if distance + length < best.get(other, math.inf):
                    best[other], previous[other] = distance + length, id
                    heapq.heappush(queue, (distance + length, other))
        path = [last]
        while path[-1] in previous:
            path.append(previous[path[-1]])
        return [self.points[id] for id in reversed(path)]


def unpack_center() -> None:
    """Sem um mapa baixado, usa o da região central, que vem no repositório."""
    if MAP_FILE.is_file() and STREETS_FILE.is_file():
        return
    MAP_DIR.mkdir(parents=True, exist_ok=True)
    with ZipFile(CENTER_MAP) as center:
        for file in (MAP_FILE, STREETS_FILE):
            partial = file.with_suffix(".part")
            with center.open(file.name) as source, partial.open("wb") as target:
                shutil.copyfileobj(source, target)
            partial.replace(file)


@lru_cache(maxsize=1)
def load_streets() -> Streets | None:
    if not STREETS_FILE.is_file():
        return None
    return Streets(json.loads(gzip.decompress(STREETS_FILE.read_bytes())))
