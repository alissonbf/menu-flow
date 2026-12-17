"""Baixa o mapa de São Paulo inteira para usar sem internet: python -m app.download_map

Os dados são do OpenStreetMap (licença ODbL), no formato do Protomaps. Eles ficam
em data/map, fora do repositório. Rode de novo para atualizar. O repositório só traz
a região central, refeita a partir do mapa baixado com --save-center.
"""

import argparse
import gzip
import json
import math
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import httpx
import mapbox_vector_tile
from pmtiles.reader import MmapSource, Reader
from pmtiles.tile import deserialize_directory, deserialize_header, find_tile, zxy_to_tileid
from pmtiles.writer import Writer

from .streets import CENTER_MAP, MAP_DIR, MAP_FILE, STREETS_FILE

SOURCE = "https://build.protomaps.com/{day:%Y%m%d}.pmtiles"
# Oeste, sul, leste, norte.
MAP_AREA = (-46.83, -23.80, -46.36, -23.40)
# Região central: só aqui o entregador simulado sabe andar, e só ela vem no repositório.
STREETS_AREA = (-46.72, -23.63, -46.61, -23.52)
MAX_ZOOM = 15
EXTENT = 4096  # divisões de cada lado de um quadrado do mapa
WORLD = EXTENT * 2**MAX_ZOOM
CENTER_NOTICE = """Mapa da regiao central de Sao Paulo, usado na versao offline do menu-flow.

Contem dados do OpenStreetMap, (c) colaboradores do OpenStreetMap, disponiveis sob a
Open Database License (ODbL) 1.0:
https://www.openstreetmap.org/copyright
https://opendatacommons.org/licenses/odbl/1-0/

- sao-paulo.pmtiles: recorte, sem outras mudancas, do mapa montado pelo Protomaps
  (https://protomaps.com) com dados do OpenStreetMap e do Natural Earth (dominio
  publico).
- streets.json.gz: pontos, ligacoes e nomes das ruas, extraidos desse mapa.

Os dois arquivos continuam sob a ODbL, e nao sob a licenca MIT do codigo. Quem usar
o mapa deve mostrar o credito ao OpenStreetMap; quem distribuir os dados deve manter
este aviso e a mesma licenca.
"""


def tile_at(lng: float, lat: float, zoom: int) -> tuple[int, int]:
    side = 2**zoom
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
    return int((lng + 180) / 360 * side), int(y * side)


def tiles_in(area: tuple, zoom: int) -> list[tuple[int, int, int]]:
    west, south, east, north = area
    left, top = tile_at(west, north, zoom)
    right, bottom = tile_at(east, south, zoom)
    return [(zoom, x, y) for x in range(left, right + 1) for y in range(top, bottom + 1)]


def to_degrees(x: int, y: int) -> tuple[float, float]:
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / WORLD))))
    return round(lat, 6), round(x / WORLD * 360 - 180, 6)


class Source:
    """Lê só as partes pedidas do arquivo mundial, que passa de 100 GB."""

    def __init__(self, client: httpx.Client):
        self.client = client
        today = datetime.now(UTC)
        for days in range(8):
            self.url = SOURCE.format(day=today - timedelta(days=days))
            if client.head(self.url).is_success:
                break
        else:
            sys.exit("Nenhuma versão recente do mapa foi encontrada. Tente mais tarde.")
        self.header = deserialize_header(self.read(0, 127))
        self.metadata = json.loads(
            gzip.decompress(self.read(self.header["metadata_offset"], self.header["metadata_length"]))
        )
        self.directory = lru_cache(maxsize=256)(
            lambda offset, length: deserialize_directory(self.read(offset, length))
        )

    def read(self, offset: int, length: int) -> bytes:
        headers = {"Range": f"bytes={offset}-{offset + length - 1}"}
        for attempt in range(4):
            try:
                answer = self.client.get(self.url, headers=headers).raise_for_status()
                return answer.content
            except httpx.HTTPError:
                if attempt == 3:
                    raise
        raise AssertionError

    def tile(self, zoom: int, x: int, y: int) -> bytes | None:
        id = zxy_to_tileid(zoom, x, y)
        offset, length = self.header["root_offset"], self.header["root_length"]
        while entry := find_tile(self.directory(offset, length), id):
            if entry.run_length:
                return self.read(self.header["tile_data_offset"] + entry.offset, entry.length)
            offset, length = self.header["leaf_directory_offset"] + entry.offset, entry.length
        return None


def save_map(target: Path, area: tuple, header: dict, metadata: dict, tiles: dict[tuple, bytes]) -> None:
    west, south, east, north = (round(value * 1e7) for value in area)
    header = header | {
        "max_zoom": MAX_ZOOM,
        "min_lon_e7": west,
        "min_lat_e7": south,
        "max_lon_e7": east,
        "max_lat_e7": north,
        "center_zoom": 12,
        "center_lon_e7": (west + east) // 2,
        "center_lat_e7": (south + north) // 2,
    }
    partial = target.with_suffix(".part")
    with partial.open("wb") as file:
        writer = Writer(file)
        for tile in sorted(tiles, key=lambda tile: zxy_to_tileid(*tile)):
            writer.write_tile(zxy_to_tileid(*tile), tiles[tile])
        writer.finalize(header, metadata)
    partial.replace(target)


def save_center() -> None:
    """Refaz o arquivo do repositório com a parte central do mapa já baixado."""
    with MAP_FILE.open("rb") as file, TemporaryDirectory() as folder:
        reader = Reader(MmapSource(file))
        wanted = [tile for zoom in range(MAX_ZOOM + 1) for tile in tiles_in(STREETS_AREA, zoom)]
        tiles = {tile: data for tile in wanted if (data := reader.get(*tile))}
        center = Path(folder) / MAP_FILE.name
        metadata = reader.metadata() | {"name": "menu-flow: centro de São Paulo"}
        save_map(center, STREETS_AREA, reader.header(), metadata, tiles)
        with ZipFile(CENTER_MAP, "w", ZIP_DEFLATED) as output:
            output.writestr("LICENCA.txt", CENTER_NOTICE)
            output.write(center, MAP_FILE.name)
            output.write(STREETS_FILE, STREETS_FILE.name)
    print(f"Região central salva em {CENTER_MAP} ({CENTER_MAP.stat().st_size / 1e6:.0f} MB).")


def clip(a: tuple, b: tuple) -> tuple | None:
    """Corta o trecho no limite do quadrado, para emendar com o do vizinho."""
    start, end = 0.0, 1.0
    for axis in (0, 1):
        delta = b[axis] - a[axis]
        if delta == 0:
            if not 0 <= a[axis] <= EXTENT:
                return None
            continue
        near, far = sorted((-a[axis] / delta, (EXTENT - a[axis]) / delta))
        start, end = max(start, near), min(end, far)
    if start >= end:
        return None
    return tuple(
        tuple(round(a[axis] + (b[axis] - a[axis]) * at) for axis in (0, 1)) for at in (start, end)
    )


def save_streets(tiles: dict[tuple, bytes]) -> None:
    """Extrai a malha de ruas: pontos, ligações entre eles e o nome de cada ligação."""
    names: dict[str, int] = {}
    links: dict[tuple, int] = {}
    places: dict[str, tuple] = {}
    for zoom, left, top in tiles_in(STREETS_AREA, MAX_ZOOM):
        data = mapbox_vector_tile.decode(
            gzip.decompress(tiles[zoom, left, top]), default_options={"y_coord_down": True}
        )

        def place(point: tuple) -> tuple[int, int]:
            return left * EXTENT + point[0], top * EXTENT + point[1]

        for feature in data.get("places", {}).get("features", []):
            places[feature["properties"].get("name", "")] = to_degrees(
                *place(feature["geometry"]["coordinates"])
            )
        for feature in data.get("roads", {}).get("features", []):
            properties, shape = feature["properties"], feature["geometry"]
            if properties["kind"] not in ("major_road", "minor_road"):
                continue
            name = names.setdefault(properties.get("name", ""), len(names))
            lines = shape["coordinates"]
            for line in [lines] if shape["type"] == "LineString" else lines:
                for a, b in zip(line, line[1:]):
                    if (cut := clip(a, b)) and cut[0] != cut[1]:
                        links[tuple(sorted(map(place, cut)))] = name

    links = join_crossings(join_borders(links))
    near = defaultdict(set)
    for a, b in links:
        near[a].add(b)
        near[b].add(a)
    reached = largest_group(near)
    points = {point: index for index, point in enumerate(sorted(reached))}
    content = {
        "points": [to_degrees(*point) for point in points],
        "links": [[points[a], points[b], name] for (a, b), name in links.items() if a in points],
        "names": list(names),
        "places": places,
    }
    partial = STREETS_FILE.with_suffix(".part")
    partial.write_bytes(gzip.compress(json.dumps(content, ensure_ascii=False).encode()))
    partial.replace(STREETS_FILE)
    print(f"Ruas: {len(points)} pontos ligados, de {len(near)}; {len(places)} bairros.")


def join_borders(links: dict[tuple, int]) -> dict[tuple, int]:
    """No limite entre dois quadrados, o arredondamento separa por pouco o mesmo ponto."""
    same: dict[tuple, tuple] = {}

    def find(point: tuple) -> tuple:
        if point[0] % EXTENT and point[1] % EXTENT:
            return point
        for dx in (0, -1, 1, -2, 2):
            for dy in (0, -1, 1, -2, 2):
                if known := same.get((point[0] + dx, point[1] + dy)):
                    return known
        return same.setdefault(point, point)

    joined = {}
    for (a, b), name in links.items():
        a, b = find(a), find(b)
        if a != b:
            joined[a, b] = name
    return joined


def join_crossings(links: dict[tuple, int]) -> dict[tuple, int]:
    """O mapa simplifica as retas, e a esquina some da rua maior: divide a reta nela."""
    size, slack = 64, 2
    cells = defaultdict(set)
    for point in {point for link in links for point in link}:
        cells[point[0] // size, point[1] // size].add(point)

    joined = {}
    for (a, b), name in links.items():
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        (left, right), (top, bottom) = (sorted((a[axis], b[axis])) for axis in (0, 1))
        on_the_way = []
        for x in range((left - slack) // size, (right + slack) // size + 1):
            for y in range((top - slack) // size, (bottom + slack) // size + 1):
                for point in cells.get((x, y), ()):
                    px, py = point[0] - a[0], point[1] - a[1]
                    along = (px * dx + py * dy) / length
                    if 0 < along < length and abs(px * dy - py * dx) / length <= slack:
                        on_the_way.append((along, point))
        stops = [a, *(point for _, point in sorted(on_the_way) if point not in (a, b)), b]
        for pair in zip(stops, stops[1:]):
            joined[pair] = name
    return joined


def largest_group(near: dict[tuple, set]) -> set:
    best, left = set(), set(near)
    while left:
        group, queue = set(), [left.pop()]
        while queue:
            point = queue.pop()
            group.add(point)
            found = near[point] & left
            left -= found
            queue.extend(found)
        best = max(best, group, key=len)
    return best


def main() -> None:
    parser = argparse.ArgumentParser(description="Baixa o mapa de São Paulo inteira.")
    parser.add_argument(
        "--save-center",
        action="store_true",
        help="só refaz o arquivo do repositório, com o mapa já baixado",
    )
    if parser.parse_args().save_center:
        save_center()
        return
    MAP_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        source = Source(client)
        wanted = [tile for zoom in range(MAX_ZOOM + 1) for tile in tiles_in(MAP_AREA, zoom)]
        print(f"Baixando {len(wanted)} partes do mapa de São Paulo…")
        tiles = {}
        with ThreadPoolExecutor(8) as pool:
            for tile, data in zip(wanted, pool.map(lambda tile: source.tile(*tile), wanted)):
                if data:
                    tiles[tile] = data
                if len(tiles) % 250 == 0:
                    print(f"  {len(tiles)} de {len(wanted)}", flush=True)
        save_map(MAP_FILE, MAP_AREA, source.header, source.metadata, tiles)
    save_streets(tiles)
    print(f"Mapa salvo em {MAP_FILE} ({MAP_FILE.stat().st_size / 1e6:.0f} MB).")


if __name__ == "__main__":
    main()
